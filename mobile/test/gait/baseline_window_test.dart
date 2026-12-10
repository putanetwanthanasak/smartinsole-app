import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/gait/baseline_window.dart';

import '../helpers/pump_app.dart';

/// The one baseline function (S13, `model_preprocess_v2.json`): the
/// training fallback rule over the whole recording, decided at `end()`.
/// The exact values are checked against the Python port in
/// fsr_validity_test.dart and trial_baseline_test.dart; these tests name
/// each rule.
void main() {
  final t = testThresholds;
  final min = testPreprocess.baselineMinRows;

  BaselineRow row(
    int i, {
    int session = 1,
    int missingBefore = 0,
    bool calibrating = false,
    bool valid = true,
    double kpa = 25,
    List<double> accel = const [0, 0, 1],
    List<double> gyro = const [0, 0, 0],
    int fsr = 6,
    int adc = 1000,
  }) => BaselineRow(
    unixMs: 1000.0 + i * 20,
    session: session,
    missingBefore: missingBefore,
    calibrating: calibrating,
    valid: valid,
    saturated: false,
    fsrAdc: List.filled(fsr, adc),
    fsrKpa: List.filled(fsr, kpa + i % 3),
    accelG: accel,
    gyroDps: gyro,
  );

  FootBaselineWindow make([FootSide side = FootSide.left]) =>
      FootBaselineWindow.of(side, testPreprocess, t, testValidity);

  FootBaselineWindow fed(Iterable<BaselineRow> rows) {
    final w = make();
    for (final r in rows) {
      expect(w.add(r), isNull);
    }
    w.end();
    return w;
  }

  test('the live recording is baselineSeconds at 50 Hz', () {
    expect(
      FootBaselineWindow.windowSamples(testPreprocess),
      testPreprocess.baselineSeconds * 50,
    );
    expect(min, lessThan(FootBaselineWindow.windowSamples(testPreprocess)));
  });

  test('decided at end: the per-channel median of the kept rows', () {
    final w = make();
    for (var i = 0; i < min; i++) {
      w.add(row(i));
    }
    expect(w.values, isNull);
    expect(w.end(), isNull);
    expect(w.keptRows, min);
    expect(w.values!.sublist(0, 6), List.filled(6, 26.0));
    expect(w.values!.sublist(6, 9), [0.0, 0.0, 1.0]);
  });

  test('fewer than baselineMinRows kept is tooFewRows', () {
    final w = fed([for (var i = 0; i < min - 1; i++) row(i)]);
    expect(w.failure, BaselineFailure.tooFewRows);
    expect(w.values, isNull);
  });

  test('lost packets, a reconnect and marked or calibrating rows do not end '
      'it: the marked and calibrating rows are left out', () {
    final w = fed([
      for (var i = 0; i < min; i++)
        row(i, session: i < 100 ? 1 : 2, missingBefore: i == 300 ? 4 : 0),
      for (var i = min; i < min + 50; i++) row(i, calibrating: true),
      for (var i = min + 50; i < min + 100; i++) row(i, valid: false),
    ]);
    expect(w.failure, isNull);
    expect(w.keptRows, min);
  });

  test('rows at or below steps.contactKpa are left out, not a failure', () {
    // At most contactKpa summed, with the rows' +0..2 kPa cycle.
    final light = t.stepContactKpa / 6 - 2;
    final w = fed([
      for (var i = 0; i < 100; i++) row(i, kpa: light),
      for (var i = 100; i < 100 + min; i++) row(i),
    ]);
    expect(w.failure, isNull);
    expect(w.keptRows, min);
  });

  test('an IMU reading all zeros never moves (no IMU: the gate is off)', () {
    final w = fed([
      for (var i = 0; i < min; i++)
        row(i, accel: const [0, 0, 0], gyro: const [0, 0, 0]),
    ]);
    expect(w.failure, isNull);
    expect(w.imuWorking, isFalse);
    expect(w.keptRows, min);
    // No IMU value: those channels have no baseline.
    expect(w.values!.sublist(6), List.filled(6, null));
  });

  test('on a working IMU, moving rows and all-zero rows are left out', () {
    final shake = t.walkingAccelG * 4;
    final w = fed([
      for (var i = 0; i < min; i++) row(i),
      for (var i = min; i < min + 50; i++)
        row(i, accel: const [0, 0, 0], gyro: const [0, 0, 0]),
      for (var i = min + 50; i < min + 150; i++)
        row(i, accel: [0, 0, 1 + (i.isEven ? shake : -shake)]),
    ]);
    expect(w.imuWorking, isTrue);
    expect(w.failure, isNull);
    expect(w.keptRows, lessThan(min + 50));
    expect(w.keptRows, greaterThanOrEqualTo(min));
  });

  test('a channel at the ceiling in every row has no value; the foot still '
      'counts', () {
    final w = make();
    final ceiling = testValidity.ceilingAdc[FootSide.left]![3]!;
    for (var i = 0; i < min; i++) {
      final r = row(i);
      w.add(
        BaselineRow(
          unixMs: r.unixMs,
          session: 1,
          missingBefore: 0,
          calibrating: false,
          valid: true,
          saturated: false,
          fsrAdc: [for (var k = 0; k < 6; k++) k == 3 ? ceiling : 1000],
          fsrKpa: r.fsrKpa,
          accelG: r.accelG,
          gyroDps: r.gyroDps,
        ),
      );
    }
    expect(w.end(), isNull);
    expect(w.values![3], isNull);
    expect(w.values![2], 26.0);
  });

  test('not 6 FSR is wrongInsole at once', () {
    final w = make();
    expect(w.add(row(0, fsr: 8)), BaselineFailure.wrongInsole);
    expect(w.end(), BaselineFailure.wrongInsole);
  });

  test('progress fills over the live recording', () {
    final w = make();
    final n = FootBaselineWindow.windowSamples(testPreprocess);
    for (var i = 0; i < n ~/ 2; i++) {
      w.add(row(i));
    }
    expect(w.progress, closeTo(0.5, 1e-9));
    expect(w.full, isFalse);
    for (var i = n ~/ 2; i < n; i++) {
      w.add(row(i));
    }
    expect(w.full, isTrue);
    expect(w.progress, 1);
  });
}
