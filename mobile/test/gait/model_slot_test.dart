import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/device/model_channels.dart';
import 'package:smartinsole/gait/gait_class.dart';
import 'package:smartinsole/gait/fsr_validity.dart';
import 'package:smartinsole/gait/gait_estimator.dart';
import 'package:smartinsole/gait/model_classifier.dart';
import 'package:smartinsole/gait/model_spec.dart';
import 'package:smartinsole/gait/model_window.dart';
import 'package:smartinsole/gait/preprocess.dart';

import '../helpers/pump_app.dart';
import '../rules/rules_rig.dart';
import 'gait_rig.dart';

/// The Model A slot (DATA-CONTRACT §7): the files it reads, the checks it
/// makes, and the proof (with the dummy's check.json) that the app feeds
/// the model the same normalised window as the Python scripts.
void main() {
  final spec = testModelInput;
  final normJson = utf8.decode(dummyFile(normalizationFileName));
  final check =
      jsonDecode(utf8.decode(dummyFile(checkFileName))) as Map<String, dynamic>;

  group('model_input_v4.json', () {
    test('the bundled copy is byte-identical to shared/', () {
      // Fix: cp ../shared/model_input_v4.json assets/config/
      expect(
        File(ModelInputSpec.assetPath).readAsBytesSync(),
        File('../shared/model_input_v4.json').readAsBytesSync(),
      );
    });

    test('version 3 (the frozen ML-2 v2 file) has the same 24 channels, '
        'window and pairing', () {
      final v3 = jsonDecode(
        File('../shared/model_input.json').readAsStringSync(),
      ) as Map<String, dynamic>;
      final v4 = jsonDecode(
        File(ModelInputSpec.assetPath).readAsStringSync(),
      ) as Map<String, dynamic>;
      expect(v3['version'], 3);
      for (final k in const [
        'channels',
        'sampleRateHz',
        'windowSamples',
        'strideSamples',
        'pairing',
      ]) {
        expect(v4[k], v3[k], reason: k);
      }
    });

    test('pubspec.yaml bundles it (the app loads it at start)', () {
      expect(
        File('pubspec.yaml').readAsLinesSync().map((l) => l.trim()),
        contains('- ${ModelInputSpec.assetPath}'),
      );
    });

    test('window 2 s, stride 1 s, the app\'s 24 channels and 12 masks '
        '(version 4)', () {
      expect(spec.version, 4);
      expect(spec.channels, hasLength(24));
      expect(spec.validityChannels, [
        for (final side in const ['L', 'R'])
          for (var i = 0; i < modelFsrCount; i++) '${side}_fsr${i}_valid',
      ]);
      expect(spec.inputWidth, 36);
      expect(spec.windowMs, 2000);
      expect(spec.strideMs, 1000);
      expect(spec.samplePeriodMs, 20);
      expect(spec.channels, modelChannelNames);
    });
  });

  group('normalization.json', () {
    Map<String, dynamic> dummy() =>
        jsonDecode(normJson) as Map<String, dynamic>;

    test('the dummy parses', () {
      final n = Normalization.parse(normJson, spec);
      expect(n.channels, spec.channels);
      expect(n.min, hasLength(modelChannelCount));
      expect(n.max, hasLength(modelChannelCount));
    });

    test('a different channel order is refused, never run', () {
      final m = dummy();
      final ch = [...m['channels'] as List];
      final first = ch[0];
      ch[0] = ch[modelChannelsPerFoot];
      ch[modelChannelsPerFoot] = first;
      m['channels'] = ch;
      expect(
        () => Normalization.parse(jsonEncode(m), spec),
        throwsA(
          isA<FormatException>().having(
            (e) => e.message,
            'message',
            contains('channel 0 is R_fsr0_kpa'),
          ),
        ),
      );
    });

    test('a version other than model_input.json\'s is refused', () {
      for (final v in [spec.version + 1, null, '1']) {
        final m = dummy()..['version'] = v;
        expect(
          () => Normalization.parse(jsonEncode(m), spec),
          throwsA(
            isA<FormatException>().having(
              (e) => e.message,
              'message',
              'normalization.json version is $v, '
                  'model_input.json ${spec.version}',
            ),
          ),
          reason: 'version $v',
        );
      }
    });

    // Same 24 names as v3/v4, but recorded for another insole (v1) or
    // without masks (v3, the frozen export the app shipped in 1.0.0+10):
    // refused by version, never reused. A v2 (8-FSR, 28 channels) file the
    // same way.
    for (final (version, fsr) in const [(1, 6), (2, 8), (3, 6)]) {
      test('a version-$version file ($fsr FSR per foot) is refused, never '
          'cut or padded (S8D, S11)', () {
        final old = {
          'version': version,
          'channels': [
            for (final side in const ['L', 'R']) ...[
              for (var i = 0; i < fsr; i++) '${side}_fsr${i}_kpa',
              for (final a in const ['x', 'y', 'z']) '${side}_accel_${a}_g',
              for (final a in const ['x', 'y', 'z']) '${side}_gyro_${a}_dps',
            ],
          ],
          'method': Normalization.method,
          'min': List.filled(2 * (fsr + 6), 0.0),
          'max': List.filled(2 * (fsr + 6), 1.0),
        };
        expect(
          () => Normalization.parse(jsonEncode(old), spec),
          throwsA(
            isA<FormatException>().having(
              (e) => e.message,
              'message',
              'normalization.json version is $version, model_input.json 4',
            ),
          ),
        );
      });
    }

    test('a max not above its min is refused', () {
      for (final d in [0.0, -1.0]) {
        final m = dummy();
        (m['max'] as List)[5] = ((m['min'] as List)[5] as num) + d;
        expect(
          () => Normalization.parse(jsonEncode(m), spec),
          throwsA(
            isA<FormatException>().having(
              (e) => e.message,
              'message',
              contains('max of ${spec.channels[5]}'),
            ),
          ),
        );
      }
    });

    test('a z-score file (before S9) or another method is refused', () {
      final zscore = dummy()
        ..remove('method')
        ..remove('min')
        ..remove('max')
        ..['mean'] = List.filled(modelChannelCount, 0.0)
        ..['std'] = List.filled(modelChannelCount, 1.0);
      expect(
        () => Normalization.parse(jsonEncode(zscore), spec),
        throwsA(
          isA<FormatException>().having(
            (e) => e.message,
            'message',
            contains('a z-score file from before S9'),
          ),
        ),
      );
      final other = dummy()..['method'] = 'minmax';
      expect(
        () => Normalization.parse(jsonEncode(other), spec),
        throwsFormatException,
      );
    });

    test('a missing channel is refused', () {
      final m = dummy();
      (m['channels'] as List).removeLast();
      expect(
        () => Normalization.parse(jsonEncode(m), spec),
        throwsFormatException,
      );
    });
  });

  group('loadModelSlot', () {
    Future<ModelSlot> load(
      Map<String, String> files, {
      FakeRunner? runner,
      Object? fail,
    }) => loadModelSlot(
      bundle: FakeBundle({
        for (final e in files.entries)
          '$releaseModelDir/${e.key}': utf8Bytes(e.value),
      }),
      dir: releaseModelDir,
      spec: spec,
      startRunner: (_, _) async {
        if (fail != null) throw fail;
        return runner ?? FakeRunner([1, 0, 0, 0, 0]);
      },
    );

    test('empty slot: missing, the rules classify', () async {
      expect(await load({}), isA<ModelMissing>());
    });

    test(
      'model without normalization.json: invalid, with the reason',
      () async {
        final slot = await load({modelFileName: 'x'});
        expect(
          slot,
          isA<ModelInvalid>().having(
            (s) => s.reason,
            'reason',
            'normalization.json missing',
          ),
        );
      },
    );

    test('wrong channel order: invalid', () async {
      final m = jsonDecode(normJson) as Map<String, dynamic>;
      m['channels'] = (m['channels'] as List).reversed.toList();
      final slot = await load({
        modelFileName: 'x',
        normalizationFileName: jsonEncode(m),
      });
      expect(slot, isA<ModelInvalid>());
    });

    test('wrong version: not ready, the reason on BLE debug', () async {
      final m = jsonDecode(normJson) as Map<String, dynamic>;
      m['version'] = spec.version + 1;
      final slot = await load({
        modelFileName: 'x',
        normalizationFileName: jsonEncode(m),
      });
      final reason =
          'normalization.json version is ${spec.version + 1}, '
          'model_input.json ${spec.version}';
      expect(
        slot,
        isA<ModelInvalid>().having((s) => s.reason, 'reason', reason),
      );
      // What BLE debug › "Gait model" shows (`gait-model-slot`).
      final rig = RulesRig();
      final estimator = GaitEstimator(
        manager: rig.manager,
        engine: rig.engine,
        thresholds: testThresholds,
        spec: spec,
        validity: testValidity,
      )..slot = slot;
      expect(estimator.describeSlot(), 'invalid in $releaseModelDir: $reason');
    });

    test(
      'a model of the wrong shapes: invalid, with the runner\'s reason',
      () async {
        final slot = await load({
          modelFileName: 'x',
          normalizationFileName: normJson,
        }, fail: const FormatException('outputs are [[1, 4]]'));
        expect(
          slot,
          isA<ModelInvalid>().having(
            (s) => s.reason,
            'r',
            'outputs are [[1, 4]]',
          ),
        );
      },
    );

    test('both files: ready', () async {
      final slot = await load({
        modelFileName: 'x',
        normalizationFileName: normJson,
      });
      expect(slot, isA<ModelReady>());
    });
  });

  group('ModelClassifier', () {
    test('argmax is the class, max the confidence (§7.2)', () {
      final r = ModelClassifier.resultOf([0.1, 0.05, 0.7, 0.1, 0.05], 5);
      expect(r.gaitClass, GaitClass.toeWalking);
      expect(r.confidence, 0.7);
      expect(r.source, GaitSource.model);
      expect(r.probs, hasLength(5));
    });

    test('GaitClass index order is the contract\'s', () {
      expect(
        [for (final c in GaitClass.values) c.id],
        ['normal', 'antalgic', 'toe_walking', 'heel_walking', 'rotated_foot'],
      );
    });

    test('runs are queued, never overlapped', () async {
      final runner = FakeRunner([1, 0, 0, 0, 0]);
      final model = ModelClassifier(
        runner: runner,
        normalization: Normalization.parse(normJson, spec),
      );
      final rows = [
        for (final r in check['rows'] as List)
          [for (final v in r as List) (v as num).toDouble()],
      ];
      final baseline = [
        for (final v in check['baseline'] as List) (v as num).toDouble(),
      ];
      final valid = List.filled(12, true);
      await Future.wait([
        model.runRows(rows, baseline, valid),
        model.runRows(rows, baseline, valid),
      ]);
      expect(runner.windows, hasLength(2));
      expect(model.stats.count, 2);
      expect(model.busy, isFalse);
    });
  });

  group('check.json (the dummy, tools/model/make_dummy_model.py)', () {
    test('the app\'s window from the capture fixture equals Python\'s', () {
      // Through the app's own path: samples → ModelWindowBuilder (pairFeet,
      // modelRow) → normalizeWindow with the check's masks (one FSR
      // masked). A swapped channel or foot fails here.
      final (left, right) = fixtureSamples(
        spec.windowSamples + testValidity.lookaheadSamples,
      );
      final builder = ModelWindowBuilder(spec, testValidity)
        ..add(batch(FootSide.left, left))
        ..add(batch(FootSide.right, right));
      final rows = builder.latestWindow()!.rows;
      expect(rows, hasLength(spec.windowSamples));
      final window = normalizeWindow(
        rows,
        [for (final v in check['baseline'] as List) (v as num).toDouble()],
        Normalization.parse(normJson, spec),
        [for (final v in check['masks'] as List) (v as num) != 0],
      );
      final expected = [
        for (final r in check['window'] as List)
          for (final v in r as List) (v as num).toDouble(),
      ];
      expect(window, hasLength(expected.length));
      for (var i = 0; i < window.length; i++) {
        expect(window[i], expected[i], reason: 'value $i');
      }
    });

    test(
      'runModelCheck passes with the right outputs, fails otherwise',
      () async {
        final probs = [
          for (final v in check['gait_probs'] as List) (v as num).toDouble(),
        ];
        final emb = [
          for (final v in check['gait_embedding'] as List)
            (v as num).toDouble(),
        ];
        final runner = FakeRunner(probs, embedding: emb);
        final model = ModelClassifier(
          runner: runner,
          normalization: Normalization.parse(normJson, spec),
        );
        final bundle = FakeBundle({
          '$dummyModelDir/$checkFileName': dummyFile(checkFileName),
        });
        final ok = await runModelCheck(
          bundle: bundle,
          dir: dummyModelDir,
          classifier: model,
        );
        expect(ok!.passed, isTrue);
        expect(ok.windowMaxDiff, lessThan(1e-6));

        runner.probs = [...probs]..[0] += 0.01;
        final bad = await runModelCheck(
          bundle: bundle,
          dir: dummyModelDir,
          classifier: model,
        );
        expect(bad!.passed, isFalse);
      },
    );

    test('no check file (a real model): no check', () async {
      final model = ModelClassifier(
        runner: FakeRunner([1, 0, 0, 0, 0]),
        normalization: Normalization.parse(normJson, spec),
      );
      expect(
        await runModelCheck(
          bundle: FakeBundle({}),
          dir: releaseModelDir,
          classifier: model,
        ),
        isNull,
      );
    });
  });

  group('ModelWindowBuilder', () {
    test('a gap inside the window: no window', () {
      final (left, right) = fixtureSamples(spec.windowSamples + 5);
      final builder = ModelWindowBuilder(spec, testValidity)
        ..add(batch(FootSide.left, left.sublist(0, 50)))
        ..add(batch(FootSide.left, left.sublist(53)))
        ..add(batch(FootSide.right, right));
      expect(builder.latestWindow(), isNull);
    });

    test('lost packets clear that foot', () {
      final (left, right) = fixtureSamples(spec.windowSamples + 30);
      final builder = ModelWindowBuilder(spec, testValidity)
        ..add(batch(FootSide.left, left.sublist(0, 100)))
        ..add(batch(FootSide.right, right))
        ..add(batch(FootSide.left, left.sublist(100), missingBefore: 1));
      expect(builder.latestWindow(), isNull);
    });

    test('too few rows (the window and its look-ahead): no window', () {
      final n = spec.windowSamples + testValidity.lookaheadSamples;
      final (left, right) = fixtureSamples(n);
      ModelWindowBuilder fed(int k) => ModelWindowBuilder(spec, testValidity)
        ..add(batch(FootSide.left, left.sublist(0, k)))
        ..add(batch(FootSide.right, right.sublist(0, k)));
      expect(fed(n - 1).latestWindow(), isNull);
      expect(fed(n).latestWindow(), isNotNull);
    });

    test('the window ends lookaheadSamples before the newest row', () {
      final n = spec.windowSamples + testValidity.lookaheadSamples;
      final (left, right) = fixtureSamples(n + 7);
      final builder = ModelWindowBuilder(spec, testValidity)
        ..add(batch(FootSide.left, left))
        ..add(batch(FootSide.right, right));
      final rows = builder.latestWindow()!.rows;
      expect(rows.first.first, left[7].fsrKpa.first);
      expect(rows.last.first, left[7 + spec.windowSamples - 1].fsrKpa.first);
    });

    test('a baseline-less channel is masked in every window', () {
      final n = spec.windowSamples + testValidity.lookaheadSamples;
      final (left, right) = fixtureSamples(n);
      final w =
          (ModelWindowBuilder(spec, testValidity)
                ..add(batch(FootSide.left, left))
                ..add(batch(FootSide.right, right)))
              .latestWindow(
                noBaseline: {
                  FootSide.right: {4},
                },
              )!;
      expect(w.valid[6 + 4], isFalse);
      expect(w.feet[FootSide.right]!.why[4], FsrInvalid.noBaseline);
    });
  });
}
