import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/device/foot_sample.dart';
import 'package:smartinsole/gait/baseline_window.dart';
import 'package:smartinsole/gait/fsr_validity.dart';
import 'package:smartinsole/gait/model_window.dart';

import '../helpers/pump_app.dart';

/// S13: the FSR validity rules, the window masks and the baseline rule
/// against `shared/test_vectors/fsr_validity/vectors.json`, made by
/// `tools/model/app_s13.py --make-vectors` (TEST- synthetic). Every
/// expected value must be reproduced exactly.
void main() {
  final doc = jsonDecode(
    File('../shared/test_vectors/fsr_validity/vectors.json').readAsStringSync(),
  ) as Map<String, dynamic>;
  final cases = [for (final c in doc['cases'] as List) c as Map];
  final p = testValidity;
  final windowSamples = (doc['windowSamples'] as num).toInt();

  FootSide sideOf(Map c) => c['side'] == 'L' ? FootSide.left : FootSide.right;
  List<double> doubles(Object? l) => [
    for (final v in l! as List) (v as num).toDouble(),
  ];
  List<int> ints(Object? l) => [for (final v in l! as List) (v as num).toInt()];
  List<Map> rowsOf(Map c) => [for (final r in c['rows'] as List) r as Map];

  List<List<FsrInvalid?>> flagsOf(Map c) {
    final rows = rowsOf(c);
    return fsrFlags(
      sideOf(c),
      adc: [for (final r in rows) ints(r['fsr_adc'])],
      kpa: [for (final r in rows) doubles(r['fsr_kpa'])],
      saturated: [for (final r in rows) r['saturated'] as bool],
      run: gapFreeRuns(
        [for (final r in rows) (r['conn_session'] as num).toInt()],
        [for (final r in rows) (r['missing_before'] as num).toInt()],
      ),
      p: p,
    );
  }

  test('the vectors are made with this app\'s window', () {
    expect(windowSamples, testModelInput.windowSamples);
    expect(cases, isNotEmpty);
  });

  test('the validity parameters are read, and the look-ahead covers the '
      'rules', () {
    expect(p.loadKpa, testThresholds.stepContactKpa);
    expect(p.lookaheadSamples, greaterThanOrEqualTo(p.nearFaultSamples));
    expect(
      () => ValiditySpec.parse({
        ...testModelInput.validity!,
        'lookaheadSamples': p.nearFaultSamples - 1,
      }, contactKpa: 20),
      throwsFormatException,
    );
    expect(
      () => ValiditySpec.parse({
        ...testModelInput.validity!,
        'loadThreshold': 'something.else',
      }, contactKpa: 20),
      throwsFormatException,
    );
  });

  for (final c in cases) {
    group(c['name'] as String, () {
      final expected = c['expected'] as Map;
      final rows = rowsOf(c);

      test('per-sample flags', () {
        final got = flagsOf(c);
        final want = expected['flags'] as List;
        expect(got, hasLength(want.length));
        for (var i = 0; i < want.length; i++) {
          expect(
            [for (final f in got[i]) f?.name],
            want[i],
            reason: 'sample $i',
          );
        }
      });

      test('window masks and load', () {
        final flags = flagsOf(c);
        for (final w in expected['windows'] as List) {
          final start = (w['start'] as num).toInt();
          final m = footWindowMask(
            adc: [for (final r in rows) ints(r['fsr_adc'])],
            kpa: [for (final r in rows) doubles(r['fsr_kpa'])],
            flags: flags,
            idx: [for (var t = start; t < start + windowSamples; t++) t],
            p: p,
          );
          expect([for (final f in m.why) f?.name], w['why'], reason: '$start');
          expect(m.loaded, w['loaded'], reason: '$start');
          expect(m.touched, w['touched'], reason: '$start');
        }
      });

      test('baseline', () {
        final want = expected['baseline'] as Map;
        final w = FootBaselineWindow.of(
          sideOf(c),
          testPreprocess,
          testThresholds,
          p,
        );
        for (final r in rows) {
          expect(
            w.add(
              BaselineRow(
                unixMs: (r['unix_ms'] as num).toDouble(),
                session: (r['conn_session'] as num).toInt(),
                missingBefore: (r['missing_before'] as num).toInt(),
                calibrating: r['calibrating'] as bool,
                valid: r['valid'] == 1,
                saturated: r['saturated'] as bool,
                fsrAdc: ints(r['fsr_adc']),
                fsrKpa: doubles(r['fsr_kpa']),
                accelG: doubles(r['accel']),
                gyroDps: doubles(r['gyro']),
              ),
            ),
            isNull,
          );
        }
        expect(w.end()?.name, want['failure']);
        expect(w.keptRows, want['rows_kept']);
        expect(w.imuWorking, want['imu_working']);
        final values = want['values'] as List?;
        expect(
          w.values,
          values == null
              ? isNull
              : [for (final v in values) (v as num?)?.toDouble()],
        );
      });
    });
  }

  test('the live window builder gives the whole-recording masks', () {
    // One case's samples for both feet (the right foot under its own
    // rules), fed one sample per packet; each window must equal the masks
    // computed over the whole recording.
    final c = cases.firstWhere(
      (c) => c['name'] == 'ceiling_saturated_near_excursion',
    );
    final rows = rowsOf(c);
    FootSample sample(Map r) => FootSample(
      unixMs: (r['unix_ms'] as num).toDouble(),
      deviceMs: 0,
      fsrAdc: ints(r['fsr_adc']),
      fsrKpa: doubles(r['fsr_kpa']),
      accelG: doubles(r['accel']),
      gyroDps: doubles(r['gyro']),
    );
    final whole = {
      for (final side in FootSide.values)
        side: fsrFlags(
          side,
          adc: [for (final r in rows) ints(r['fsr_adc'])],
          kpa: [for (final r in rows) doubles(r['fsr_kpa'])],
          saturated: [for (final r in rows) r['saturated'] as bool],
          run: List.filled(rows.length, 0),
          p: p,
        ),
    };
    final ahead = p.lookaheadSamples;
    var checked = 0;
    for (var end = windowSamples; end + ahead <= rows.length; end++) {
      final b = ModelWindowBuilder(testModelInput, p);
      for (var i = 0; i < end + ahead; i++) {
        for (final side in FootSide.values) {
          b.add(
            FootBatch(
              side: side,
              session: 1,
              seq: i,
              missingBefore: 0,
              receivedAt: DateTime(2026, 12, 10),
              saturated: rows[i]['saturated'] as bool,
              calibrating: false,
              samples: [sample(rows[i])],
            ),
          );
        }
      }
      final w = b.latestWindow()!;
      expect(w.rows, hasLength(windowSamples));
      for (final side in FootSide.values) {
        final want = footWindowMask(
          adc: [for (final r in rows) ints(r['fsr_adc'])],
          kpa: [for (final r in rows) doubles(r['fsr_kpa'])],
          flags: whole[side]!,
          idx: [for (var t = end - windowSamples; t < end; t++) t],
          p: p,
        );
        expect(w.feet[side]!.why, want.why, reason: '$side end $end');
        expect(w.feet[side]!.loaded, want.loaded);
        expect(w.feet[side]!.touched, want.touched);
      }
      checked++;
    }
    expect(checked, greaterThan(0));
  });

  test('more masked FSR on a foot than training allowed is too many', () {
    FootWindowMask foot(int masked) => FootWindowMask(
      why: [for (var k = 0; k < 6; k++) k < masked ? FsrInvalid.ceiling : null],
      loaded: true,
      touched: true,
    );
    ModelWindow of(int l, int r) => ModelWindow(
      rows: const [],
      feet: {FootSide.left: foot(l), FootSide.right: foot(r)},
      maxMaskedPerFoot: p.maxMaskedFsrPerFoot,
    );
    final max = p.maxMaskedFsrPerFoot;
    expect(of(max, max).tooManyMasked, isFalse);
    expect(of(max + 1, 0).tooManyMasked, isTrue);
    expect(of(0, max + 1).tooManyMasked, isTrue);
    expect(of(1, 0).valid, [
      false,
      ...List.filled(5, true),
      ...List.filled(6, true),
    ]);
  });
}
