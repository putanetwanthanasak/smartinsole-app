import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

import 'session_replay.dart';

/// S14 (1.0.1+12) changes what the app draws and nothing it computes. A
/// recorded session through the app's data path must give, byte for byte,
/// the Model A inputs and the alerts that 1.0.1+11 (commit 8066527) gave.
///
/// The reference values below were written by this file on 8066527's
/// `lib/`. Never update them for a display change: a difference means the
/// change reached the model's inputs or the alert rules.
void main() {
  test('synthetic session: model inputs and alerts as in 1.0.1+11', () async {
    final r = await replaySession(syntheticTrial(walking: false, seconds: 32), [
      syntheticTrial(walking: true, seconds: 90),
    ]);
    // Not empty: the session reaches the model and raises pressure alerts.
    expect(r.windows.length, _windows);
    expect({for (final a in r.alerts) a['kind']}, contains('pressurePeak'));
    expect(r.alerts.length, _alerts);
    expect(r.windowsSha256, _windowsSha256);
    expect(r.alertsSha256, _alertsSha256);
  });

  // Study recordings stay outside the repo, so this part runs only on the
  // laptop that has them:
  //   flutter test test/regression/display_only_test.dart \
  //     --dart-define=REPLAY_RAW=<raw capture root> \
  //     --dart-define=REPLAY_REF=<reference JSON; written when missing>
  const raw = String.fromEnvironment('REPLAY_RAW');
  const ref = String.fromEnvironment('REPLAY_REF');
  test(
    'recorded sessions: model inputs and alerts as in the reference',
    () async {
      final now = <String, Object?>{};
      final dirs = Directory(raw).listSync().map((d) => d.path).toList()
        ..sort();
      for (final dir in dirs) {
        final csv = [
          for (final f in Directory(dir).listSync())
            if (RegExp(r'_\d\d_[a-z_]+_a\d+\.csv$').hasMatch(f.path)) f.path,
        ]..sort();
        // The last attempt of trial 00 is the session's baseline.
        final standing = csv.lastWhere((p) => p.contains('_00_'));
        final r = await replaySession(File(standing).readAsLinesSync(), [
          for (final p in csv)
            if (!p.contains('_00_')) File(p).readAsLinesSync(),
        ]);
        now[dir.split('/').last] = {
          'windows': r.windows.length,
          'windowsSha256': r.windowsSha256,
          'alerts': r.alerts.length,
          'alertsSha256': r.alertsSha256,
        };
      }
      final file = File(ref);
      if (!file.existsSync()) {
        file.writeAsStringSync(const JsonEncoder.withIndent('  ').convert(now));
        markTestSkipped('reference written: $ref');
        return;
      }
      expect(now, jsonDecode(file.readAsStringSync()));
    },
    skip: raw.isEmpty || ref.isEmpty
        ? 'needs REPLAY_RAW and REPLAY_REF (study data, laptop only)'
        : false,
    timeout: const Timeout(Duration(minutes: 30)),
  );
}

const _windows = 76;
const _alerts = 9;
const _windowsSha256 =
    '01aeb3cca05ea7724feeb5552cdee217b6d6788d472677a1196d9d65c0718b0f';
const _alertsSha256 =
    'dd021ff94ed6f750a0af89e502a020f15d869f5684b07ebd128f307f3054c3c8';
