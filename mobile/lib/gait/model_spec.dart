import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Model A's input (DATA-CONTRACT §7.1), from `shared/model_input_v4.json`
/// (S13). The app bundles an identical copy
/// (`assets/config/model_input_v4.json`, a test checks it), so the window,
/// the stride, the channel order and the validity rules the app feeds the
/// model are the ones the training scripts read. Version 4 is version 3's
/// 24 channels followed by 12 FSR validity masks (`validityChannels`): the
/// tensor is `[1, windowSamples, inputWidth]`. `shared/model_input.json`
/// (version 3) stays as the frozen ML-2 v2 config hashed it.
class ModelInputSpec {
  const ModelInputSpec({
    required this.version,
    required this.channels,
    required this.sampleRateHz,
    required this.windowSamples,
    required this.strideSamples,
    this.validityChannels = const [],
    this.validity,
  });

  factory ModelInputSpec.parse(String json) {
    final m = jsonDecode(json) as Map<String, dynamic>;
    final validity = m['validity'] as Map<String, dynamic>?;
    final validityChannels = [
      for (final c in (m['validityChannels'] as List?) ?? const []) c as String,
    ];
    final version = (m['version'] as num).toInt();
    // The app feeds the masks (S13): a file without them (version 3, the
    // frozen ML-2 v2 contract) is not the app's.
    if (validity == null || validityChannels.isEmpty) {
      throw FormatException(
        'model_input.json version $version has no validityChannels and '
        'validity (the app needs version 4)',
      );
    }
    return ModelInputSpec(
      version: version,
      channels: [for (final c in m['channels'] as List) c as String],
      sampleRateHz: (m['sampleRateHz'] as num).toInt(),
      windowSamples: (m['windowSamples'] as num).toInt(),
      strideSamples: (m['strideSamples'] as num).toInt(),
      validityChannels: validityChannels,
      validity: validity,
    );
  }

  static const assetPath = 'assets/config/model_input_v4.json';

  /// Loads the bundled copy. Call before `runApp`.
  static Future<ModelInputSpec> load([AssetBundle? bundle]) async =>
      ModelInputSpec.parse(await (bundle ?? rootBundle).loadString(assetPath));

  /// The file's format version; a model's `normalization.json` must carry
  /// the same one.
  final int version;

  /// The 24 channel names, in model order (what `normalization.json`
  /// lists and what the baseline and Min-Max apply to).
  final List<String> channels;

  /// The 12 FSR validity mask names (1 valid, 0 masked) that follow
  /// [channels] in the tensor; empty before version 4.
  final List<String> validityChannels;

  /// The file's "validity" object (the rules that make the masks); parsed
  /// with the app's thresholds by `ValiditySpec.parse`.
  final Map<String, dynamic>? validity;

  /// The tensor's last dimension: [channels] then [validityChannels].
  int get inputWidth => channels.length + validityChannels.length;
  final int sampleRateHz;
  final int windowSamples;
  final int strideSamples;

  /// Milliseconds between samples (20 at 50 Hz).
  double get samplePeriodMs => Duration.millisecondsPerSecond / sampleRateHz;

  /// The window's length (2 s) and the time between estimates (1 s).
  double get windowMs => windowSamples * samplePeriodMs;
  double get strideMs => strideSamples * samplePeriodMs;
}

/// Loaded once in `runSmartInsole` and injected with an override, like
/// `thresholdsProvider`; tests override it with the file from disk.
final modelInputSpecProvider = Provider<ModelInputSpec>(
  (ref) => throw StateError('modelInputSpecProvider must be overridden'),
);

/// `normalization.json`, delivered with the model: the training subjects'
/// min and max per channel, after each subject's baseline was subtracted
/// (contract §7.1, preprocessing "ทางเอ", `shared/model_preprocess.json`).
/// Format: `{"version": 3, "method": "baseline-minmax", "channels": [24
/// names], "min": [24], "max": [24]}`. A z-score file (`mean` / `std`,
/// before S9) is refused.
class Normalization {
  const Normalization({
    required this.channels,
    required this.min,
    required this.max,
  });

  /// The only method the app computes (`model_preprocess.json`
  /// `normalizationMethod`).
  static const method = 'baseline-minmax';

  /// Parses and checks [json] against [spec]: the same `version` (user
  /// decision 2026-10-25), the method, the same channels in the same order
  /// (so a model trained on another order is refused, never run), and
  /// every max above its min. Throws [FormatException] with the reason.
  factory Normalization.parse(String json, ModelInputSpec spec) {
    final m = jsonDecode(json) as Map<String, dynamic>;
    final version = m['version'];
    if (version is! num || version != spec.version) {
      throw FormatException(
        'normalization.json version is $version, '
        'model_input.json ${spec.version}',
      );
    }
    if (m['method'] != method) {
      throw FormatException(
        'normalization.json method is ${m['method']}, the app does $method'
        '${m.containsKey('mean') ? ' (a z-score file from before S9)' : ''}',
      );
    }
    final channels = [for (final c in m['channels'] as List) c as String];
    final min = [for (final v in m['min'] as List) (v as num).toDouble()];
    final max = [for (final v in m['max'] as List) (v as num).toDouble()];
    if (channels.length != spec.channels.length) {
      throw FormatException(
        'normalization.json has ${channels.length} channels, '
        'model_input.json ${spec.channels.length}',
      );
    }
    for (var i = 0; i < channels.length; i++) {
      if (channels[i] != spec.channels[i]) {
        throw FormatException(
          'normalization.json channel $i is ${channels[i]}, '
          'model_input.json says ${spec.channels[i]}',
        );
      }
    }
    if (min.length != channels.length || max.length != channels.length) {
      throw const FormatException(
        'normalization.json min/max length differs from its channels',
      );
    }
    for (var i = 0; i < channels.length; i++) {
      if (!(max[i] > min[i])) {
        throw FormatException(
          'normalization.json max of ${channels[i]} is ${max[i]}; '
          'it must be above its min ${min[i]}',
        );
      }
    }
    return Normalization(channels: channels, min: min, max: max);
  }

  final List<String> channels;
  final List<double> min;
  final List<double> max;
}
