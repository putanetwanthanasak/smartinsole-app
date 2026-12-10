import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/device/foot_sample.dart';
import 'package:smartinsole/gait/baseline_recorder.dart';

import '../helpers/pump_app.dart';

/// The researcher's quiet-standing recording (S9; rule S13): 30 s of
/// sample time per foot from the 50 Hz path, then the training fallback
/// rule over it, and a named reason when it gives no baseline.
void main() {
  const period = 20.0;
  const perPacket = 8;
  final t = testThresholds;
  final duration = testPreprocess.baselineSeconds * 1000;
  // Standing: 25 kPa under each site (well above steps.contactKpa), still.
  final standKpa = List<double>.filled(6, 25);
  const still = [0.0, 0.0, 1.0];

  BaselineRecorder make() => BaselineRecorder(
    spec: testPreprocess,
    thresholds: t,
    validity: testValidity,
    insoleIds: const {FootSide.left: 'L-1', FootSide.right: 'R-1'},
  );

  /// Feeds both feet [ms] of packets from [fromMs]; [kpa] / [accel] per
  /// sample index, and per packet [missing] / [session].
  void feed(
    BaselineRecorder r, {
    double fromMs = 0,
    required double ms,
    List<double> Function(FootSide, int)? kpa,
    List<double> Function(int)? accel,
    int Function(int)? missing,
    int session = 1,
    bool calibrating = false,
    Set<FootSide> sides = const {FootSide.left, FootSide.right},
  }) {
    final n = (ms / period).round();
    for (var p = 0; p * perPacket < n; p++) {
      for (final side in sides) {
        r.add(
          FootBatch(
            side: side,
            session: session,
            seq: p,
            missingBefore: missing?.call(p) ?? 0,
            receivedAt: DateTime(2026, 11, 1),
            saturated: false,
            calibrating: calibrating,
            samples: [
              for (var k = 0; k < perPacket; k++)
                FootSample(
                  unixMs: fromMs + (p * perPacket + k) * period,
                  deviceMs: 0,
                  fsrAdc: List.filled(6, 0),
                  fsrKpa:
                      kpa?.call(side, p * perPacket + k) ??
                      [
                        for (var c = 0; c < 6; c++)
                          standKpa[c] + (p * perPacket + k) % 3,
                      ],
                  accelG: accel?.call(p * perPacket + k) ?? still,
                  gyroDps: [0, (p * perPacket + k) % 2 * 0.5, 0],
                ),
            ],
          ),
        );
      }
    }
  }

  test('30 s of sample time per foot, then the per-channel median', () {
    final r = make();
    feed(r, ms: duration - 1000);
    expect(r.done, isFalse);
    // Whole packets: the last of 182 ends at 29.1 s.
    expect(r.progress(FootSide.left), closeTo(0.97, 0.001));
    feed(r, fromMs: 182 * perPacket * period, ms: 2000);
    expect(r.done, isTrue);
    expect(r.failure, isNull);
    final out = r.result(1234)!;
    expect(out.map((b) => b.side), FootSide.values);
    expect(out.map((b) => b.insoleId), ['L-1', 'R-1']);
    final left = out.first;
    expect(left.sampleCount, duration ~/ period);
    expect(left.recordedAtMs, 1234);
    expect(left.values, hasLength(12));
    // kPa cycle 25, 26, 27: median 26; accel as given; gyro y 0/0.5 → the
    // mean of the two middle values of an even count.
    expect(left.values.sublist(0, 6), List.filled(6, 26.0));
    expect(left.values.sublist(6, 9), still);
    expect(left.values[10], 0.25);
  });

  test('lost packets and a reconnect no longer fail it', () {
    final r = make();
    feed(r, ms: 2000, missing: (p) => p == 5 ? 1 : 0);
    feed(r, fromMs: 2000, ms: duration.toDouble(), session: 2);
    expect(r.failure, isNull);
    expect(r.done, isTrue);
  });

  test('a TARE running all along gives too few rows, naming the foot', () {
    final r = make();
    feed(r, ms: duration.toDouble() + 1000, calibrating: true);
    expect(r.failure, BaselineFailure.tooFewRows);
    expect(r.failedSide, FootSide.left);
    expect(r.result(0), isNull);
  });

  test('moving all along gives too few rows', () {
    final r = make();
    final shake = t.walkingAccelG * 2;
    feed(
      r,
      ms: duration.toDouble() + 1000,
      accel: (i) => [0, 0, 1 + (i.isEven ? shake : -shake)],
    );
    expect(r.failure, BaselineFailure.tooFewRows);
  });

  test('a foot mostly not loaded above steps.contactKpa: too few rows on '
      'that foot', () {
    final r = make();
    final light = t.stepContactKpa / 6;
    feed(
      r,
      ms: duration.toDouble() + 1000,
      kpa: (side, i) =>
          side == FootSide.right && i > 20 ? List.filled(6, light) : standKpa,
    );
    expect(r.failure, BaselineFailure.tooFewRows);
    expect(r.failedSide, FootSide.right);
  });

  test('a short unloaded start is left out, not a failure', () {
    final r = make();
    final light = t.stepContactKpa / 6;
    feed(
      r,
      ms: duration.toDouble() + 1000,
      kpa: (side, i) => i < 100 ? List.filled(6, light) : standKpa,
    );
    expect(r.failure, isNull);
    expect(r.done, isTrue);
    expect(r.keptRows(FootSide.left), duration ~/ period - 100);
  });

  test('only one foot streaming: never done', () {
    final r = make();
    feed(r, ms: duration * 2.0, sides: {FootSide.left});
    expect(r.progress(FootSide.left), 1);
    expect(r.progress(FootSide.right), 0);
    expect(r.done, isFalse);
  });

  test('the first failure is kept', () {
    final r = make()
      ..fail(BaselineFailure.stopped)
      ..fail(BaselineFailure.tooFewRows, FootSide.left);
    expect(r.failure, BaselineFailure.stopped);
    expect(r.failedSide, isNull);
  });
}
