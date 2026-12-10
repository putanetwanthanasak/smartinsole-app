import 'dart:io';

import '../ble/packets.dart';
import '../config/thresholds.dart';
import '../gait/baseline_window.dart';
import '../gait/fsr_validity.dart';
import '../gait/preprocess.dart';
import 'capture_files.dart';

/// One foot's baseline from a capture trial: its values, or why there is
/// none.
class FootTrialBaseline {
  const FootTrialBaseline({
    required this.failure,
    required this.sampleCount,
    required this.values,
  });

  /// Null when the foot passed.
  final BaselineFailure? failure;

  /// Rows the rule kept.
  final int sampleCount;

  /// The 12 per-channel medians in model order (null for a channel with
  /// no valid value), when it passed.
  final List<double?>? values;
}

/// Capture trial 00's baseline per foot (BACKLOG 74): the trial's CSV rows
/// through the same [FootBaselineWindow] as the Researcher recording, the
/// training fallback rule (S13, `tools/model/baseline_v2.py`). Read only
/// after the trial's file is closed; it never touches the recording, and
/// it is shown to the researcher only (training computes its own).
class TrialBaseline {
  const TrialBaseline(this.feet);

  final Map<FootSide, FootTrialBaseline> feet;

  /// Both feet passed: training gets a baseline from this attempt.
  bool get ok => feet.values.every((f) => f.failure == null);
}

/// [lines] of a capture trial CSV (header first) through the baseline
/// window, per foot in file order.
TrialBaseline trialBaselineOf(
  Iterable<String> lines, {
  required PreprocessSpec spec,
  required Thresholds thresholds,
  required ValiditySpec validity,
}) {
  final it = lines.iterator;
  if (!it.moveNext()) throw const FormatException('empty trial CSV');
  final col = {for (final (i, c) in it.current.split(',').indexed) c: i};
  int at(String name) =>
      col[name] ?? (throw FormatException('trial CSV has no $name'));
  final unix = at('unix_ms'), side = at('side'), session = at('conn_session');
  final missing = at('missing_before'), calibrating = at('calibrating');
  final valid = at('valid'), saturated = at('saturated');
  // Not 6 FSR (a schema-2 trial of v1.6): wrongInsole.
  final kpa = [
    for (var i = 0; col.containsKey('fsr${i}_kpa'); i++) col['fsr${i}_kpa']!,
  ];
  final adc = [
    for (var i = 0; col.containsKey('fsr${i}_adc'); i++) col['fsr${i}_adc']!,
  ];
  final accel = [
    for (final a in const ['x', 'y', 'z']) at('accel_${a}_g'),
  ];
  final gyro = [
    for (final a in const ['x', 'y', 'z']) at('gyro_${a}_dps'),
  ];

  final windows = {
    for (final s in FootSide.values)
      s: FootBaselineWindow.of(s, spec, thresholds, validity),
  };
  while (it.moveNext()) {
    final line = it.current;
    if (line.isEmpty) continue;
    final v = line.split(',');
    double d(int i) => double.parse(v[i]);
    final fsr = [for (final i in kpa) d(i)];
    windows[v[side] == sideCode(FootSide.left)
            ? FootSide.left
            : FootSide.right]!
        .add(
          BaselineRow(
            unixMs: d(unix),
            session: int.parse(v[session]),
            missingBefore: int.parse(v[missing]),
            calibrating: v[calibrating] == '1',
            valid: v[valid] == '1',
            saturated: v[saturated] == '1',
            fsrAdc: [for (final i in adc) int.parse(v[i])],
            fsrKpa: fsr,
            accelG: [for (final i in accel) d(i)],
            gyroDps: [for (final i in gyro) d(i)],
          ),
        );
  }
  return TrialBaseline({
    for (final MapEntry(key: s, value: w) in windows.entries)
      s: FootTrialBaseline(
        failure: w.end(),
        sampleCount: w.keptRows,
        values: w.values,
      ),
  });
}

/// [csv] (a closed capture trial file) through [trialBaselineOf].
Future<TrialBaseline> checkTrialBaseline(
  File csv, {
  required PreprocessSpec spec,
  required Thresholds thresholds,
  required ValiditySpec validity,
}) async => trialBaselineOf(
  await csv.readAsLines(),
  spec: spec,
  thresholds: thresholds,
  validity: validity,
);
