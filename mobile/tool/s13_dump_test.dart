// S13: the app's own preprocessing on every dev window, for
// `tools/model/verify_ml2_real.py --masked-export --app-inputs`.
//
// Not part of `flutter test` (it lives in tool/ and needs study data). Run
// from mobile/ after `verify_ml2_real.py --dump-windows DIR`:
//
//   flutter test tool/s13_dump_test.dart \
//     --dart-define=S13_DIR=DIR \
//     --dart-define=S13_RAW=<raw capture root holding the session folders> \
//     --dart-define=S13_EXPORT=<the mask-aware export folder>
//
// Reads DIR/windows.json (training's windows) and the RAW trial CSVs, and
// runs them through the app's classes: trialBaselineOf (the S13 baseline
// rule on trial 00), fsrFlags / footWindowMask (the validity rules),
// pairFeet + modelRow (the rows) and normalizeWindow (the 36-wide input).
// Writes DIR/app_inputs.f32 (little-endian float32, windows × 100 × 36),
// DIR/app_windows.json and DIR/app_baselines.json. Study data and numbers
// stay in DIR, outside the repo.

import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/capture/trial_baseline.dart';
import 'package:smartinsole/config/thresholds.dart';
import 'package:smartinsole/device/foot_sample.dart';
import 'package:smartinsole/device/model_channels.dart';
import 'package:smartinsole/gait/fsr_validity.dart';
import 'package:smartinsole/gait/model_spec.dart';
import 'package:smartinsole/gait/preprocess.dart';

const _dir = String.fromEnvironment('S13_DIR');
const _raw = String.fromEnvironment('S13_RAW');
const _export = String.fromEnvironment('S13_EXPORT');

/// Measurement only (never the app): the run without the dead-channel rule.
const _noDead = bool.fromEnvironment('S13_NO_DEAD');

class _Foot {
  final samples = <FootSample>[];
  final saturated = <bool>[];
  final session = <int>[];
  final missing = <int>[];
  final valid = <bool>[];
}

/// One raw trial CSV's rows per side, in file order.
Map<FootSide, _Foot> _readTrial(File csv) {
  final lines = csv.readAsLinesSync();
  final col = {for (final (i, c) in lines.first.split(',').indexed) c: i};
  int at(String n) => col[n] ?? (throw FormatException('${csv.path}: no $n'));
  final feet = {for (final s in FootSide.values) s: _Foot()};
  for (final line in lines.skip(1)) {
    if (line.isEmpty) continue;
    final v = line.split(',');
    double d(String n) => double.parse(v[at(n)]);
    final f = feet[v[at('side')] == 'L' ? FootSide.left : FootSide.right]!;
    f.samples.add(
      FootSample(
        unixMs: d('unix_ms'),
        deviceMs: int.parse(v[at('device_ms')]),
        fsrAdc: [for (var k = 0; k < 6; k++) int.parse(v[at('fsr${k}_adc')])],
        fsrKpa: [for (var k = 0; k < 6; k++) d('fsr${k}_kpa')],
        accelG: [
          for (final a in const ['x', 'y', 'z']) d('accel_${a}_g'),
        ],
        gyroDps: [
          for (final a in const ['x', 'y', 'z']) d('gyro_${a}_dps'),
        ],
      ),
    );
    f.saturated.add(v[at('saturated')] == '1');
    f.session.add(int.parse(v[at('conn_session')]));
    f.missing.add(int.parse(v[at('missing_before')]));
    f.valid.add(v[at('valid')] == '1');
  }
  return feet;
}

void main() {
  test('S13 dump', () async {
    if (_dir.isEmpty || _raw.isEmpty || _export.isEmpty) {
      markTestSkipped('needs S13_DIR, S13_RAW and S13_EXPORT');
      return;
    }
    final thresholds = Thresholds.parse(
      File(Thresholds.assetPath).readAsStringSync(),
    );
    final spec = ModelInputSpec.parse(
      File(ModelInputSpec.assetPath).readAsStringSync(),
    );
    final pre = PreprocessSpec.parse(
      File(PreprocessSpec.assetPath).readAsStringSync(),
    );
    final p = ValiditySpec.parse({
      ...spec.validity!,
      // An ADC never reads -1: the dead-channel rule never fires.
      if (_noDead) 'deadChannelAdc': -1,
    }, contactKpa: thresholds.stepContactKpa);
    final norm = Normalization.parse(
      File('$_export/normalization.json').readAsStringSync(),
      spec,
    );
    final wl = jsonDecode(
      File('$_dir/windows.json').readAsStringSync(),
    ) as Map<String, dynamic>;
    final w = (wl['windowSamples'] as num).toInt();
    expect(w, spec.windowSamples);
    final subjects = (wl['subjects'] as List).cast<Map<String, dynamic>>();
    final trials = (wl['trials'] as List).cast<Map<String, dynamic>>();
    final windows = (wl['windows'] as List).cast<Map<String, dynamic>>();

    // Each subject's app baseline: trial 00 through the S13 rule.
    final baselines = <List<double?>?>[];
    final baseOut = <Map<String, Object?>>[];
    for (final s in subjects) {
      final dir = Directory('$_raw/${s['session']}');
      final cal =
          dir
              .listSync()
              .whereType<File>()
              .where(
                (f) => RegExp(r'_00_calibration_a\d+\.csv$').hasMatch(f.path),
              )
              .toList()
            ..sort((a, b) => a.path.compareTo(b.path));
      final tb = await checkTrialBaseline(
        cal.last,
        spec: pre,
        thresholds: thresholds,
        validity: p,
      );
      final l = tb.feet[FootSide.left]!, r = tb.feet[FootSide.right]!;
      final ok = l.failure == null && r.failure == null;
      baselines.add(ok ? modelBaseline(l.values!, r.values!) : null);
      baseOut.add({
        'failure': ok ? null : '${l.failure?.name} ${r.failure?.name}',
        'values': ok ? modelBaseline(l.values!, r.values!) : null,
        'rows_kept': [l.sampleCount, r.sampleCount],
      });
    }

    final out = BytesBuilder(copy: false);
    final appWindows = List<Map<String, Object?>?>.filled(windows.length, null);
    final byTrial = <int, List<int>>{};
    for (var i = 0; i < windows.length; i++) {
      byTrial
          .putIfAbsent((windows[i]['trial'] as num).toInt(), () => [])
          .add(i);
    }
    // Addition 3: left fsr3 (the stuck MTH5) samples at or above its ADC
    // ceiling, and how many the rules flag as ceiling, per subject.
    final ceilingL3 = [
      for (final _ in subjects) {'at_or_above': 0, 'flagged_ceiling': 0},
    ];
    final ceilL3 = p.ceilingAdc[FootSide.left]![3]!;
    final chunks = <int, Float32List>{};
    for (var ti = 0; ti < trials.length; ti++) {
      final t = trials[ti];
      final si = (t['subject'] as num).toInt();
      final s = subjects[si];
      final feet = _readTrial(File('$_raw/${s['session']}/${t['name']}.csv'));
      final flags = <FootSide, List<List<FsrInvalid?>>>{};
      for (final side in FootSide.values) {
        final f = feet[side]!;
        flags[side] = fsrFlags(
          side,
          adc: [for (final x in f.samples) x.fsrAdc],
          kpa: [for (final x in f.samples) x.fsrKpa],
          saturated: f.saturated,
          run: gapFreeRuns(f.session, f.missing),
          p: p,
        );
      }
      final lf = feet[FootSide.left]!;
      for (var i = 0; i < lf.samples.length; i++) {
        if (lf.samples[i].fsrAdc[3] >= ceilL3) {
          ceilingL3[si]['at_or_above'] = ceilingL3[si]['at_or_above']! + 1;
        }
        if (flags[FootSide.left]![i][3] == FsrInvalid.ceiling) {
          ceilingL3[si]['flagged_ceiling'] =
              ceilingL3[si]['flagged_ceiling']! + 1;
        }
      }
      // Training pairs the valid rows (dataset_v2.load_subject).
      final at = <FootSide, Map<FootSample, int>>{};
      final validSamples = <FootSide, List<FootSample>>{};
      for (final side in FootSide.values) {
        final f = feet[side]!;
        at[side] = Map.identity();
        validSamples[side] = [];
        for (var i = 0; i < f.samples.length; i++) {
          at[side]![f.samples[i]] = i;
          if (f.valid[i]) validSamples[side]!.add(f.samples[i]);
        }
      }
      final pairs = pairFeet(
        validSamples[FootSide.left]!,
        validSamples[FootSide.right]!,
      );
      expect(pairs.length, t['pairs'], reason: '${t['name']}: pairs');
      final base = baselines[si];
      final noBaseline = {
        for (final side in FootSide.values)
          side: {
            for (var k = 0; k < modelFsrCount; k++)
              if (base == null || base[modelChannelOffset(side) + k] == null) k,
          },
      };
      for (final wi in byTrial[ti] ?? const <int>[]) {
        final start = (windows[wi]['start'] as num).toInt();
        final win = pairs.sublist(start, start + w);
        final masks = <FootSide, FootWindowMask>{};
        for (final side in FootSide.values) {
          final f = feet[side]!;
          final idx = [
            for (final pr in win)
              at[side]![side == FootSide.left ? pr.$1 : pr.$2]!,
          ];
          final m = footWindowMask(
            adc: [for (final x in f.samples) x.fsrAdc],
            kpa: [for (final x in f.samples) x.fsrKpa],
            flags: flags[side]!,
            idx: idx,
            p: p,
            noBaseline: noBaseline[side]!,
          );
          masks[side] = m;
        }
        final valid = [
          for (final side in FootSide.values)
            for (final why in masks[side]!.why) why == null,
        ];
        final rows = [for (final (l, r) in win) modelRow(l, r)!];
        chunks[wi] = base == null
            ? Float32List(w * spec.inputWidth)
            : normalizeWindow(rows, base, norm, valid);
        appWindows[wi] = {
          'left_ms': win.first.$1.unixMs,
          'valid': valid,
          'why': [
            for (final side in FootSide.values)
              for (final why in masks[side]!.why) why?.name,
          ],
          'loaded': [for (final side in FootSide.values) masks[side]!.loaded],
          'loaded_any': [
            for (final side in FootSide.values) masks[side]!.touched,
          ],
          'too_masked': masks.values.any(
            (m) => m.count > p.maxMaskedFsrPerFoot,
          ),
        };
      }
    }
    expect(appWindows.every((x) => x != null), isTrue);
    for (var i = 0; i < windows.length; i++) {
      out.add(chunks[i]!.buffer.asUint8List());
    }
    File('$_dir/app_inputs.f32').writeAsBytesSync(out.takeBytes());
    File('$_dir/app_windows.json').writeAsStringSync(
      '${jsonEncode({'windows': appWindows, 'ceiling_l_fsr3': ceilingL3})}\n',
    );
    File('$_dir/app_baselines.json')
        .writeAsStringSync('${jsonEncode({'subjects': baseOut})}\n');
  }, timeout: const Timeout(Duration(minutes: 30)));
}
