import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/capture/capture_files.dart';
import 'package:smartinsole/capture/trial_baseline.dart';
import 'package:smartinsole/device/foot_sample.dart';
import 'package:smartinsole/gait/baseline_recorder.dart';
import 'package:smartinsole/gait/baseline_window.dart';

import '../helpers/pump_app.dart';

/// BACKLOG 74: capture trial 00 and the Researcher recording go through
/// one baseline function, the training fallback rule since S13. The S9
/// trial CSVs (`shared/test_vectors/baseline/*.csv`, unchanged) are run
/// through `tools/model/app_s13.py`, which writes what the S13 rule gives
/// into `shared/test_vectors/fsr_validity/vectors.json` ("trialCsvs"); the
/// app must give the same failure, kept rows and float64 medians.
void main() {
  final dir = Directory('../shared/test_vectors/baseline');
  final doc = jsonDecode(
    File('../shared/test_vectors/fsr_validity/vectors.json').readAsStringSync(),
  ) as Map<String, dynamic>;
  final cases = (doc['trialCsvs'] as List).cast<Map<String, dynamic>>();

  test('every trial CSV has an expected result', () {
    final csvs = dir
        .listSync()
        .map((f) => f.uri.pathSegments.last)
        .where((n) => n.endsWith('.csv'))
        .toSet();
    expect(cases.map((c) => c['csv']).toSet(), csvs);
  });

  for (final c in cases) {
    test('trial path: ${c['csv']}', () async {
      final got = await checkTrialBaseline(
        File('${dir.path}/${c['csv']}'),
        spec: testPreprocess,
        thresholds: testThresholds,
        validity: testValidity,
      );
      final exp = c['expected'] as Map<String, dynamic>;
      for (final side in FootSide.values) {
        final e = exp[sideCode(side)] as Map<String, dynamic>;
        final f = got.feet[side]!;
        expect(f.failure?.name, e['failure'], reason: '$side failure');
        expect(f.sampleCount, e['rows_kept'], reason: '$side rows');
        final want = (e['values'] as List?)
            ?.map((v) => (v as num?)?.toDouble())
            .toList();
        // Exact: the same float64 bits as Python.
        expect(f.values, want, reason: '$side values');
      }
    });
  }

  test('live path: the ok trial fed as 50 Hz batches gives the rule over '
      'its first baselineSeconds of samples', () {
    final lines = File('${dir.path}/ok.csv').readAsLinesSync();
    final cols = lines.first.split(',');
    int at(String n) => cols.indexOf(n);
    final rec = BaselineRecorder(
      spec: testPreprocess,
      thresholds: testThresholds,
      validity: testValidity,
      insoleIds: const {FootSide.left: 'L-1', FootSide.right: 'R-1'},
    );
    // Rows grouped back into their packets (side, seq), in file order.
    final packets = <(String, int), List<List<String>>>{};
    for (final line in lines.skip(1)) {
      final v = line.split(',');
      packets
          .putIfAbsent((v[at('side')], int.parse(v[at('seq')])), () => [])
          .add(v);
    }
    for (final MapEntry(key: (side, seq), value: rows) in packets.entries) {
      final first = rows.first;
      double d(List<String> v, String n) => double.parse(v[at(n)]);
      rec.add(
        FootBatch(
          side: side == 'L' ? FootSide.left : FootSide.right,
          session: int.parse(first[at('conn_session')]),
          seq: seq,
          missingBefore: int.parse(first[at('missing_before')]),
          receivedAt: DateTime(2026, 11, 2),
          saturated: first[at('saturated')] == '1',
          calibrating: first[at('calibrating')] == '1',
          samples: [
            for (final v in rows)
              FootSample(
                unixMs: d(v, 'unix_ms'),
                deviceMs: int.parse(v[at('device_ms')]),
                fsrAdc: [
                  for (var i = 0; i < 6; i++) int.parse(v[at('fsr${i}_adc')]),
                ],
                fsrKpa: [for (var i = 0; i < 6; i++) d(v, 'fsr${i}_kpa')],
                accelG: [for (final a in 'xyz'.split('')) d(v, 'accel_${a}_g')],
                gyroDps: [
                  for (final a in 'xyz'.split('')) d(v, 'gyro_${a}_dps'),
                ],
              ),
          ],
        ),
      );
    }
    expect(rec.failure, isNull);
    expect(rec.done, isTrue);
    // The same rule over each foot's first window of rows from the file.
    final n = FootBaselineWindow.windowSamples(testPreprocess);
    for (final b in rec.result(0)!) {
      final rows = lines
          .skip(1)
          .map((l) => l.split(','))
          .where((v) => v[at('side')] == sideCode(b.side))
          .take(n)
          .toList();
      final head = trialBaselineOf(
        [lines.first, for (final v in rows) v.join(',')],
        spec: testPreprocess,
        thresholds: testThresholds,
        validity: testValidity,
      ).feet[b.side]!;
      expect(b.sampleCount, head.sampleCount);
      expect(b.values, head.values);
    }
  });

  test('a schema-2 trial (8 FSR, v1.6) is wrongInsole', () {
    final header = [
      'unix_ms',
      'side',
      'conn_session',
      'missing_before',
      'calibrating',
      'valid',
      'saturated',
      for (var i = 0; i < 8; i++) 'fsr${i}_kpa',
      for (var i = 0; i < 8; i++) 'fsr${i}_adc',
      'accel_x_g',
      'accel_y_g',
      'accel_z_g',
      'gyro_x_dps',
      'gyro_y_dps',
      'gyro_z_dps',
    ].join(',');
    final r = trialBaselineOf(
      [
        header,
        '1000,L,1,0,0,1,0,${List.filled(8, '30').join(',')},'
            '${List.filled(8, '300').join(',')},0,0,1,0,0,0',
      ],
      spec: testPreprocess,
      thresholds: testThresholds,
      validity: testValidity,
    );
    expect(r.feet[FootSide.left]!.failure, BaselineFailure.wrongInsole);
    expect(r.feet[FootSide.right]!.failure, BaselineFailure.tooFewRows);
  });
}
