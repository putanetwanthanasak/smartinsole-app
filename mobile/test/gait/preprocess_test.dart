import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/gait/model_spec.dart';
import 'package:smartinsole/gait/preprocess.dart';
import 'package:smartinsole/storage/baseline_repository.dart';

import '../helpers/pump_app.dart';

/// Model A preprocessing "ทางเอ" (S9; v2 S13): the app's numbers must be
/// the training script's, bit for bit (tools/model/preprocess.py).
/// Which samples the baseline takes (v2) is checked in
/// fsr_validity_test.dart and trial_baseline_test.dart.
void main() {
  final spec = testModelInput;

  group('model_preprocess_v2.json', () {
    test('the bundled copy is byte-identical to shared/', () {
      // Fix: cp ../shared/model_preprocess_v2.json assets/config/
      expect(
        File(PreprocessSpec.assetPath).readAsBytesSync(),
        File('../shared/model_preprocess_v2.json').readAsBytesSync(),
      );
    });

    test('version 1 keeps the same two steps (the frozen ML-2 v2 files)', () {
      final v1 = jsonDecode(
        File('../shared/model_preprocess.json').readAsStringSync(),
      ) as Map<String, dynamic>;
      final v2 = jsonDecode(
        File(PreprocessSpec.assetPath).readAsStringSync(),
      ) as Map<String, dynamic>;
      for (final k in const [
        'baselineSeconds',
        'baselineStatistic',
        'baselineChannels',
        'scale',
        'clip',
        'normalizationMethod',
      ]) {
        expect(v2[k], v1[k], reason: k);
      }
    });

    test('pubspec.yaml bundles it (the app loads it at start)', () {
      expect(
        File('pubspec.yaml').readAsLinesSync().map((l) => l.trim()),
        contains('- ${PreprocessSpec.assetPath}'),
      );
    });

    test('30 s, median, all channels, Min-Max, no clipping', () {
      expect(testPreprocess.baselineSeconds, 30);
      expect(testPreprocess.baselineMinRows, 500);
      expect(testPreprocess.baselineDuration, const Duration(seconds: 30));
    });

    test('any other choice is refused, never computed', () {
      final good = jsonDecode(
        File(PreprocessSpec.assetPath).readAsStringSync(),
      ) as Map<String, dynamic>;
      for (final (key, value) in [
        ('baselineStatistic', 'mean'),
        ('baselineChannels', 'fsr'),
        ('scale', 'zscore'),
        ('clip', true),
        ('normalizationMethod', 'minmax'),
        ('version', 1),
        ('baselineRule', 'window'),
        ('baselineSeconds', 0),
        ('baselineSeconds', 2.5),
        ('baselineMinRows', 0),
        ('baselineMinRows', 1501),
        ('baselineMinRows', null),
      ]) {
        final m = {...good, key: value};
        expect(
          () => PreprocessSpec.parse(jsonEncode(m)),
          throwsA(
            isA<FormatException>().having(
              (e) => e.message,
              'message',
              startsWith('model_preprocess.json $key is $value'),
            ),
          ),
          reason: key,
        );
      }
    });
  });

  group('median', () {
    test('odd count: the middle value; even: the mean of the two', () {
      expect(medianOf([3, 1, 2]), 2);
      expect(medianOf([4, 1, 3, 2]), 2.5);
      expect(medianOf([-1]), -1);
      expect(() => medianOf([]), throwsArgumentError);
    });

    test('the input list is left unsorted', () {
      final v = [3.0, 1.0, 2.0];
      medianOf(v);
      expect(v, [3.0, 1.0, 2.0]);
    });
  });

  group('shared/test_vectors/model_preprocess (Python)', () {
    final doc = jsonDecode(
      File('../shared/test_vectors/model_preprocess/vectors.json')
          .readAsStringSync(),
    ) as Map<String, dynamic>;
    List<double> floats(Object? v) => [
      for (final x in v! as List) (x as num).toDouble(),
    ];
    List<List<double>> table(Object? v) => [
      for (final r in v! as List) floats(r),
    ];
    String bits(double v) {
      final b = ByteData(4)..setFloat32(0, v);
      return [
        for (var i = 0; i < 4; i++)
          b.getUint8(i).toRadixString(16).padLeft(2, '0'),
      ].join();
    }

    test('made by the frozen preprocessing (model_input 3, preprocess 1), '
        'whose two steps v4/v2 keep', () {
      expect(doc['modelInputVersion'], 3);
      expect(doc['preprocessVersion'], 1);
    });

    for (final c in doc['cases'] as List) {
      final kase = c as Map<String, dynamic>;
      final exp = kase['expected'] as Map<String, dynamic>;
      test('${kase['name']}: same baseline and float32 bits', () {
        final cal = kase['calibration'] as Map<String, dynamic>;
        List<double> median(List<List<double>> rows) => [
          for (var c = 0; c < rows.first.length; c++)
            medianOf([for (final r in rows) r[c]]),
        ];
        final left = median(table(cal['L']));
        final right = median(table(cal['R']));
        final foot = exp['footBaseline'] as Map<String, dynamic>;
        expect(left, floats(foot['L']));
        expect(right, floats(foot['R']));
        final baseline = modelBaseline(left, right);
        expect(baseline, floats(exp['baseline']));

        final norm = Normalization(
          channels: spec.channels,
          min: floats(kase['min']),
          max: floats(kase['max']),
        );
        final rows = table(kase['rows']);
        final window = normalizeWindow(
          rows,
          baseline,
          norm,
          List.filled(12, true),
        );
        final want = [
          for (final r in exp['windowF32Bits'] as List)
            [for (final b in r as List) b as String],
        ];
        final width = spec.inputWidth;
        expect(window, hasLength(want.length * width));
        var outside = 0;
        for (var t = 0; t < want.length; t++) {
          for (var c = 0; c < 24; c++) {
            final v = window[t * width + c];
            expect(bits(v), want[t][c], reason: 'row $t channel $c');
            if (v < 0 || v > 1) outside++;
          }
          // All valid: the 12 masks are 1.
          expect(window.sublist(t * width + 24, (t + 1) * width), [
            for (var k = 0; k < 12; k++) 1.0,
          ]);
        }
        // No clipping: the vectors put values outside 0–1 on purpose.
        expect(outside, greaterThan(0));
      });
    }
  });

  group('modelBaselineOf', () {
    FootBaseline b(FootSide side, String id, double v) => FootBaseline(
      side: side,
      insoleId: id,
      recordedAtMs: 0,
      sampleCount: 1500,
      values: List.filled(12, v),
    );
    final stored = [
      b(FootSide.left, 'L-1', 1),
      b(FootSide.right, 'R-1', 2),
      b(FootSide.left, 'L-2', 3),
    ];

    test('both connected insoles known: left 12, then right 12', () {
      final m = modelBaselineOf(stored, leftId: 'L-2', rightId: 'R-1')!;
      expect(m, [...List.filled(12, 3.0), ...List.filled(12, 2.0)]);
    });

    test('either foot without a baseline, or not connected: none', () {
      expect(modelBaselineOf(stored, leftId: 'L-1', rightId: 'R-9'), isNull);
      expect(modelBaselineOf(stored, leftId: null, rightId: 'R-1'), isNull);
      // A baseline belongs to its foot: a right insole's id on the left
      // finds nothing.
      expect(modelBaselineOf(stored, leftId: 'R-1', rightId: 'R-1'), isNull);
    });
  });

  test('normalizeWindow refuses a baseline or masks of the wrong length', () {
    final norm = demoNorm(spec);
    final valid = List.filled(12, true);
    expect(
      () => normalizeWindow(
        [List.filled(24, 0)],
        List.filled(12, 0),
        norm,
        valid,
      ),
      throwsArgumentError,
    );
    expect(
      () => normalizeWindow(
        [List.filled(24, 0)],
        List.filled(24, 0),
        norm,
        List.filled(6, true),
      ),
      throwsArgumentError,
    );
  });

  test('a masked FSR and a channel with no baseline are written as 0; the '
      'masks follow the 24 channels', () {
    final norm = Normalization(
      channels: spec.channels,
      min: List.filled(24, -10),
      max: List.filled(24, 10),
    );
    final valid = [for (var k = 0; k < 12; k++) k != 2 && k != 9];
    final baseline = <double?>[
      for (var c = 0; c < 24; c++) c == 4 || c == 20 ? null : 1,
    ];
    final w = normalizeWindow([List.filled(24, 5)], baseline, norm, valid);
    expect(w, hasLength(36));
    // L fsr2 (masked), L fsr4 (no baseline), R fsr3 (mask 9 = channel 15),
    // R gyro (channel 20, no baseline): 0. Others: ((5 - 1) + 10) / 20.
    for (var c = 0; c < 24; c++) {
      expect(
        w[c],
        [2, 4, 15, 20].contains(c) ? 0 : closeTo(0.7, 1e-6),
        reason: '$c',
      );
    }
    expect(w.sublist(24), [for (final v in valid) v ? 1.0 : 0.0]);
  });
}

Normalization demoNorm(ModelInputSpec spec) => Normalization(
  channels: spec.channels,
  min: List.filled(spec.channels.length, 0),
  max: List.filled(spec.channels.length, 1),
);
