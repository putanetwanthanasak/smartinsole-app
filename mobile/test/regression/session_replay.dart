import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart' show pumpEventQueue;
import 'package:smartinsole/ble/ble_protocol.dart';
import 'package:smartinsole/ble/calibration.dart';
import 'package:smartinsole/ble/insole_data_source.dart';
import 'package:smartinsole/ble/link_state.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/capture/trial_baseline.dart';
import 'package:smartinsole/device/device_manager.dart';
import 'package:smartinsole/gait/gait_estimator.dart';
import 'package:smartinsole/gait/model_classifier.dart';
import 'package:smartinsole/gait/model_spec.dart';
import 'package:smartinsole/gait/preprocess.dart';
import 'package:smartinsole/rules/alert_engine.dart';
import 'package:smartinsole/storage/alert_repository.dart';
import 'package:smartinsole/storage/database.dart';

import '../gait/gait_rig.dart';
import '../helpers/pump_app.dart';
import '../storage/storage_rig.dart' show bangkok;

/// What one replayed session gave: the exact bytes of every Model A input
/// and every alert the engine stored.
class ReplayResult {
  ReplayResult(this.windows, this.alerts);

  final List<Float32List> windows;

  /// One JSON object per stored alert, oldest first, without the row id.
  final List<Map<String, Object?>> alerts;

  String get windowsSha256 {
    final b = BytesBuilder(copy: false);
    for (final w in windows) {
      b.add(w.buffer.asUint8List(w.offsetInBytes, w.lengthInBytes));
    }
    return '${sha256.convert(b.takeBytes())}';
  }

  String get alertsSha256 =>
      '${sha256.convert(utf8.encode(jsonEncode(alerts)))}';
}

class _Packet {
  _Packet(
    this.side,
    this.session,
    this.seq, {
    required this.missing,
    required this.saturated,
    required this.calibrating,
  });

  final FootSide side;
  final int session;
  final int seq;
  final int missing;
  final bool saturated;
  final bool calibrating;
  final samples = <SensorSample>[];
  double unixMs = 0;
}

List<_Packet> _packetsOf(List<String> csv) {
  final col = {for (final (i, c) in csv.first.split(',').indexed) c: i};
  final out = <_Packet>[];
  final open = <FootSide, _Packet>{};
  for (final line in csv.skip(1)) {
    if (line.isEmpty) continue;
    final v = line.split(',');
    String at(String n) => v[col[n]!];
    double d(String n) => double.parse(at(n));
    final side = at('side') == 'L' ? FootSide.left : FootSide.right;
    final session = int.parse(at('conn_session'));
    final seq = int.parse(at('seq'));
    var p = open[side];
    if (p == null || p.session != session || p.seq != seq) {
      p = open[side] = _Packet(
        side,
        session,
        seq,
        missing: int.parse(at('missing_before')),
        saturated: at('saturated') == '1',
        calibrating: at('calibrating') == '1',
      );
      out.add(p);
    }
    p.samples.add(
      SensorSample(
        deviceMs: int.parse(at('device_ms')),
        fsrAdc: [for (var k = 0; k < 6; k++) int.parse(at('fsr${k}_adc'))],
        fsrKpa: [for (var k = 0; k < 6; k++) d('fsr${k}_kpa')],
        accelG: [
          for (final a in const ['x', 'y', 'z']) d('accel_${a}_g'),
        ],
        gyroDps: [
          for (final a in const ['x', 'y', 'z']) d('gyro_${a}_dps'),
        ],
      ),
    );
    p.unixMs = d('unix_ms');
  }
  // A packet arrives when its last sample has been taken.
  return out..sort((a, b) => a.unixMs.compareTo(b.unixMs));
}

/// One recorded insole: a scripted [InsoleDataSource].
class _ReplaySource implements InsoleDataSource {
  _ReplaySource(this.side);

  @override
  final FootSide side;
  final _states = StreamController<LinkState>.broadcast(sync: true);
  final _frames = StreamController<SensorFrame>.broadcast(sync: true);
  LinkState _state = const LinkIdle();
  int _session = 0;

  @override
  LinkState get state => _state;
  @override
  Stream<LinkState> get states => _states.stream;
  @override
  Stream<SensorFrame> get frames => _frames.stream;
  @override
  Stream<TempFrame> get temps => const Stream.empty();
  @override
  Stream<StatusFrame> get statuses => const Stream.empty();
  @override
  Calibration? get calibration => null;
  @override
  Future<void> connect() async {}
  @override
  Future<void> disconnect() async {}

  void stream(DateTime now) {
    _session++;
    _states.add(
      _state = LinkStreaming(
        deviceId: 'REPLAY-${side.name}',
        mtu: 247,
        samplesPerPacket: 8,
        fsrCount: SensorLayout.fsrCount,
        since: now,
      ),
    );
  }

  void send(_Packet p, DateTime now) => _frames.add(
    SensorFrame(
      side: side,
      session: _session,
      seq: p.seq,
      missingBefore: p.missing,
      receivedAt: now,
      saturated: p.saturated,
      calibrating: p.calibrating,
      samples: p.samples,
    ),
  );
}

DateTime _at(double unixMs) =>
    DateTime.fromMicrosecondsSinceEpoch((unixMs * 1000).round(), isUtc: true);

/// Replays a recorded session through the app's own data path
/// (`DeviceManager`, `AlertEngine`, `GaitEstimator`) on the recording's own
/// clock: [standing] (trial 00) gives the baseline by the app's rule, then
/// [trials] stream one after the other. A foot starts a new connection at
/// each trial and wherever the recording has one.
Future<ReplayResult> replaySession(
  List<String> standing,
  List<List<String>> trials,
) async {
  final packets = [for (final t in trials) _packetsOf(t)];
  var clock = _at(packets.first.first.unixMs);
  DateTime now() => clock;
  final sources = {for (final s in FootSide.values) s: _ReplaySource(s)};
  final db = AppDatabase.memory();
  final manager = DeviceManager(
    left: sources[FootSide.left]!,
    right: sources[FootSide.right]!,
    now: now,
  );
  final alerts = DriftAlertRepository(db, bangkok);
  late final GaitEstimator estimator;
  final engine = AlertEngine(
    manager: manager,
    thresholds: testThresholds,
    alerts: alerts,
    gait: (side) => estimator.modelEstimateFor(side),
    // The 50 Hz path checks on every packet.
    checkEvery: const Duration(days: 1),
  );
  estimator = GaitEstimator(
    manager: manager,
    engine: engine,
    thresholds: testThresholds,
    spec: testModelInput,
    validity: testValidity,
  );
  engine.start();
  estimator.start();

  final base = trialBaselineOf(
    standing,
    spec: testPreprocess,
    thresholds: testThresholds,
    validity: testValidity,
  );
  final l = base.feet[FootSide.left]!.values;
  final r = base.feet[FootSide.right]!.values;
  final baseline = l == null || r == null ? null : modelBaseline(l, r);
  estimator.baselineNow = () => baseline;
  final runner = FakeRunner([0.05, 0.05, 0.8, 0.05, 0.05]);
  estimator.slot = ModelReady(
    'test',
    ModelClassifier(
      runner: runner,
      normalization: Normalization.parse(
        utf8.decode(dummyFile(normalizationFileName)),
        testModelInput,
      ),
    ),
  );

  for (final trial in packets) {
    final session = <FootSide, int>{};
    for (final p in trial) {
      clock = _at(p.unixMs);
      final src = sources[p.side]!;
      if (session[p.side] != p.session) {
        session[p.side] = p.session;
        src.stream(clock);
      }
      src.send(p, clock);
      // Lets the model run finish: a run still going skips the next one.
      await pumpEventQueue(times: 2);
    }
  }
  engine.check();
  await engine.flush();
  final stored = await alerts.since(0);
  estimator.stop();
  engine.stop();
  manager.dispose();
  await db.close();
  return ReplayResult(runner.windows, [
    for (final a in stored)
      {
        'kind': a.kind.name,
        'level': a.level,
        'patientLevel': a.patientLevel.name,
        'atMs': a.atMs,
        'side': a.side?.name,
        'zone': a.zone,
        'value': a.measuredValue,
        'threshold': a.threshold,
        'gaitClass': a.gaitClass,
        'gaitConfidence': a.gaitConfidence,
        'details': a.details,
      },
  ]);
}

/// A made-up recording in the capture CSV format: [seconds] of both feet
/// at 50 Hz, integers and fixed steps only, so it is the same on every
/// machine. Walking has loads above both pressure boundaries, a dead
/// channel (left 2), an insole with no motion sensor (right, all zero, as
/// in the study) and one lost link.
List<String> syntheticTrial({required bool walking, required int seconds}) {
  final fsr = [for (var k = 0; k < 6; k++) 'fsr${k}_adc'];
  final out = [
    [
      'unix_ms', 'device_ms', 'side', 'conn_session', 'seq', 'i', //
      'missing_before', 'saturated', 'calibrating', 'valid',
      ...fsr,
      for (var k = 0; k < 6; k++) 'fsr${k}_kpa',
      'accel_x_g', 'accel_y_g', 'accel_z_g',
      'gyro_x_dps', 'gyro_y_dps', 'gyro_z_dps',
    ].join(','),
  ];
  var seed = 20261214;
  int rand(int n) => (seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF) % n;
  final start = walking ? 1797200100000 : 1797200000000;
  const quiet = [40, 22, 12, 16, 60, 8];
  const loaded = [230, 60, 90, 45, 150, 120];
  for (var n = 0; n < seconds * 50; n++) {
    for (final side in const ['L', 'R']) {
      final left = side == 'L';
      // The left insole loses its link for 1 s, 40 s into the walk.
      final lost = walking && left && n >= 2000;
      if (walking && left && n >= 2000 && n < 2050) continue;
      final phase = (n + (left ? 0 : 27)) % 55;
      final stance = !walking || phase < 34;
      final adc = <int>[];
      final kpa = <String>[];
      for (var k = 0; k < 6; k++) {
        final dead = walking && left && k == 2;
        final base = !walking ? quiet[k] : (stance ? loaded[k] : 3);
        final tenths = dead ? 0 : base * 10 + rand(base < 10 ? 9 : 90);
        adc.add(dead ? 0 : 200 + tenths);
        kpa.add((tenths / 10).toStringAsFixed(3));
      }
      final swing = walking ? 120 + rand(400) : rand(12);
      final row = [
        start + n * 20 + (left ? 0 : 4),
        50000 + n * 20,
        side,
        lost ? 2 : 1,
        (lost ? n - 2050 : n) ~/ 8,
        (lost ? n - 2050 : n) % 8,
        0, 0, 0, 1, //
        ...adc,
        ...kpa,
        ...left
            ? ['0.010', '0.020', ((1000 + swing) / 1000).toStringAsFixed(4)]
            : ['0', '0', '0'],
        ...left ? ['${swing / 10}', '-1.5', '0.3'] : ['0', '0', '0'],
      ];
      out.add(row.join(','));
    }
  }
  return out;
}
