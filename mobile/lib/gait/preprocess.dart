import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../ble/ble_protocol.dart';
import '../ble/packets.dart';
import '../storage/baseline_repository.dart';
import '../device/model_channels.dart';
import 'gait_timing.dart';
import 'model_spec.dart';

/// Model A preprocessing "ทางเอ" (DATA-CONTRACT §7.1,
/// `shared/model_preprocess_v2.json`, S13), the same two steps as
/// training (`tools/model/preprocess.py`):
///
/// 1. **Personal baseline:** per foot and channel, the median of that
///    foot's kept samples over the 30 s quiet-standing recording
///    ([FootBaselineWindow], the training fallback rule), subtracted from
///    every one of the 24 channels.
/// 2. **Min-Max:** `((x − baseline) − min) / (max − min)` with the
///    training subjects' min/max from `normalization.json`, no clipping
///    ([normalizeWindow]).
///
/// Float64 in that order, then float32: the same bits as Python
/// (`shared/test_vectors/model_preprocess/`, checked by a test).
/// Version 2 changes only which samples the baseline takes;
/// `shared/model_preprocess.json` (version 1) stays as the frozen ML-2 v2
/// config hashed it.
class PreprocessSpec {
  const PreprocessSpec({
    required this.version,
    required this.baselineSeconds,
    required this.baselineMinRows,
  });

  /// Parses `model_preprocess_v2.json`; refuses any method value other
  /// than the decided ones (median, all channels, Min-Max, no clipping,
  /// the training fallback rule) rather than compute something else than
  /// training did. `baselineSeconds` and `baselineMinRows` are read, like
  /// thresholds (rule 12).
  factory PreprocessSpec.parse(String json) {
    final m = jsonDecode(json) as Map<String, dynamic>;
    const decided = {
      'version': preprocessSpecVersion,
      'baselineStatistic': 'median',
      'baselineChannels': 'all',
      'scale': 'minmax',
      'clip': false,
      'normalizationMethod': Normalization.method,
      'baselineRule': 'training-fallback',
    };
    for (final MapEntry(:key, :value) in decided.entries) {
      if (m[key] != value) {
        throw FormatException(
          'model_preprocess.json $key is ${m[key]}, the app does $value',
        );
      }
    }
    final seconds = m['baselineSeconds'];
    if (seconds is! int || seconds <= 0) {
      throw FormatException(
        'model_preprocess.json baselineSeconds is $seconds, not a positive '
        'whole number',
      );
    }
    final minRows = m['baselineMinRows'];
    if (minRows is! int ||
        minRows <= 0 ||
        minRows >
            seconds *
                Duration.millisecondsPerSecond ~/
                SensorLayout.sampleSpacingMs) {
      throw FormatException(
        'model_preprocess.json baselineMinRows is $minRows, not a whole '
        'number from 1 to the recording\'s samples',
      );
    }
    return PreprocessSpec(
      version: (m['version'] as num).toInt(),
      baselineSeconds: seconds,
      baselineMinRows: minRows,
    );
  }

  static const assetPath = 'assets/config/model_preprocess_v2.json';

  /// Loads the bundled copy. Call before `runApp`.
  static Future<PreprocessSpec> load([AssetBundle? bundle]) async =>
      PreprocessSpec.parse(await (bundle ?? rootBundle).loadString(assetPath));

  final int version;

  /// How long the quiet-standing recording lasts (sample time).
  final int baselineSeconds;

  Duration get baselineDuration => Duration(seconds: baselineSeconds);

  /// The fewest kept samples per foot that give a baseline (training's
  /// minimum); fewer is `tooFewRows`.
  final int baselineMinRows;
}

/// Loaded once in `runSmartInsole` and injected with an override, like
/// `modelInputSpecProvider`; tests override it with the file from disk.
final preprocessSpecProvider = Provider<PreprocessSpec>(
  (ref) => throw StateError('preprocessSpecProvider must be overridden'),
);

/// The median of [values]: the middle one, or the mean of the two middle
/// ones (`(a + b) × 0.5`, as in Python) for an even count.
double medianOf(List<double> values) {
  if (values.isEmpty) throw ArgumentError('median of no values');
  final s = [...values]..sort();
  final mid = s.length >> 1;
  return s.length.isOdd ? s[mid] : (s[mid - 1] + s[mid]) * 0.5;
}

/// One foot's baseline values: per channel, the median, or null when
/// the channel had no valid value (its FSR invalid in every kept sample,
/// or an IMU that reads all zeros). A null FSR channel is masked in every
/// window, as training's empty baseline was.
typedef FootBaselineValues = List<double?>;

/// The two feet's baselines as the 24 model channels (§7.1: the left
/// foot's 12, then the right's).
List<double?> modelBaseline(List<double?> left, List<double?> right) => [
  ...left,
  ...right,
];

/// The 24-channel baseline for the insoles connected now ([leftId],
/// [rightId]: their calibration `device_id`s) from the [stored] ones, or
/// null when either insole is unknown or has none: then Model A is not
/// used (S9). A baseline belongs to its insole, so a swapped insole needs
/// a new recording.
List<double?>? modelBaselineOf(
  List<FootBaseline> stored, {
  required String? leftId,
  required String? rightId,
}) {
  List<double?>? of(FootSide side, String? id) {
    if (id == null) return null;
    for (final b in stored) {
      if (b.side == side && b.insoleId == id) return b.values;
    }
    return null;
  }

  final l = of(FootSide.left, leftId);
  final r = of(FootSide.right, rightId);
  return l == null || r == null ? null : modelBaseline(l, r);
}

/// [rows] (raw 24-channel rows) preprocessed into the model's float32
/// input, row-major `[1, rows, 24 + masks]` (`model_input_v4.json`): each
/// row's 24 channels with the [baseline] subtracted, then Min-Max with
/// [norm], then the 12 FSR validity masks of [valid] (1 valid, 0 masked;
/// the left foot's 6, then the right's). A masked FSR channel, and any
/// channel whose baseline is null, is written as 0: the model's wrapper
/// replaces a masked FSR with its neutral value and never reads the IMU
/// (S13, proven by `tools/model/export_ml2_masked.py`). No clipping.
Float32List normalizeWindow(
  List<List<double>> rows,
  List<double?> baseline,
  Normalization norm,
  List<bool> valid,
) {
  final channels = norm.min.length;
  if (baseline.length != channels) {
    throw ArgumentError(
      'baseline has ${baseline.length} channels, not $channels',
    );
  }
  if (valid.length != modelMaskCount) {
    throw ArgumentError('${valid.length} masks, not $modelMaskCount');
  }
  final width = channels + valid.length;
  final use = [
    for (var c = 0; c < channels; c++)
      baseline[c] != null && (_fsrIndex(c) == null || valid[_fsrIndex(c)!]),
  ];
  final out = Float32List(rows.length * width);
  for (var t = 0; t < rows.length; t++) {
    final row = rows[t];
    if (row.length != channels) {
      throw ArgumentError('row $t has ${row.length} channels, not $channels');
    }
    for (var c = 0; c < channels; c++) {
      if (!use[c]) continue;
      out[t * width + c] =
          ((row[c] - baseline[c]!) - norm.min[c]) / (norm.max[c] - norm.min[c]);
    }
    for (var k = 0; k < valid.length; k++) {
      out[t * width + channels + k] = valid[k] ? 1 : 0;
    }
  }
  return out;
}

/// The mask index (0–11) of model channel [c], or null for an IMU channel.
int? _fsrIndex(int c) {
  final foot = c ~/ modelChannelsPerFoot;
  final k = c % modelChannelsPerFoot;
  return k < modelFsrCount ? foot * modelFsrCount + k : null;
}
