import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/capture/capture_providers.dart';
import 'package:smartinsole/ble/link_state.dart';
import 'package:smartinsole/capture/capture_files.dart';
import 'package:smartinsole/capture/capture_session.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/rules/patient_status.dart';
import 'package:smartinsole/storage/alert_repository.dart';
import 'package:smartinsole/storage/models.dart';
import 'package:smartinsole/ui/routes.dart';
import 'package:smartinsole/ui/screens/researcher_screen.dart';
import 'package:smartinsole/ui/screens/capture/capture_flow_screen.dart';

import '../helpers/pump_app.dart';
import 'widget_rig.dart';

void main() {
  late WidgetRig rig;
  setUp(() => rig = WidgetRig());
  tearDown(() => rig.dispose());

  group('home', () {
    testWidgets('Settings › ส่วนผู้วิจัย opens research capture only after '
        'a 2 s long press', (tester) async {
      await pumpApp(
        tester,
        initialRoute: Routes.settings,
        now: rig.now,
        overrides: rig.overrides,
        settle: false,
      );
      await tester.scrollUntilVisible(byKey('researcher-row'), 300);
      await tester.pump();
      // A tap and a normal long press do nothing.
      await tester.tap(byKey('researcher-row'));
      await tester.pump(const Duration(milliseconds: 500));
      await tester.longPress(byKey('researcher-row'));
      await tester.pump(const Duration(milliseconds: 500));
      expect(find.text('Research capture'), findsNothing);
      // Held for 2 s it opens.
      final g = await tester.startGesture(
        tester.getCenter(byKey('researcher-row')),
      );
      await tester.pump(const Duration(milliseconds: 1900));
      expect(find.text('Research capture'), findsNothing);
      await tester.pump(const Duration(milliseconds: 200));
      await g.up();
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      // S8B: it opens Researcher; its export row opens capture as before.
      expect(find.byType(ResearcherScreen), findsOneWidget);
      expect(find.text('Research capture'), findsNothing);
      await tester.scrollUntilVisible(byKey('researcher-export'), 300);
      await tester.pump();
      await tester.tap(byKey('researcher-export'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      expect(find.text('Research capture'), findsOneWidget);
    });

    testWidgets('a name is never accepted as a code', (tester) async {
      await pumpApp(
        tester,
        initialRoute: Routes.capture,
        now: rig.now,
        overrides: rig.overrides,
        settle: false,
      );
      await tester.pump(const Duration(milliseconds: 200));
      await tester.enterText(byKey('capture-code'), 'Somchai');
      await tester.pump();
      expect(find.text('Use SI-nnn or TEST-nnn'), findsOneWidget);
      final start = tester.widget<FilledButton>(byKey('capture-start'));
      expect(start.onPressed, isNull);
    });

    testWidgets('start: creates the session and opens calibration', (
      tester,
    ) async {
      await pumpApp(
        tester,
        initialRoute: Routes.capture,
        now: rig.now,
        overrides: rig.overrides,
        settle: false,
      );
      await tester.pump(const Duration(milliseconds: 200));
      await tester.enterText(byKey('capture-code'), 'si-003');
      await tester.pump();
      expect(find.textContaining('Antalgic pain side: left'), findsOneWidget);
      await fillStudyFields(tester);
      await tester.ensureVisible(byKey('capture-start'));
      await tester.pump();
      await tester.tap(byKey('capture-start'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      expect(find.text('Standing still'), findsOneWidget);
      expect(rig.wakelock, [true]);
      // Alerts raised while the session screen is open carry its stamp
      // (BACKLOG 40), never the subject code.
      String? active() =>
          ProviderScope.containerOf(tester.element(find.byType(Scaffold).last))
              .read(activeCaptureProvider);
      expect(active(), '20261110-090000');
      final j = readJson(
        File('${rig.research.path}/SI-003_20261110-090000/session.json'),
      );
      expect(j['subject'], {
        'code': 'SI-003',
        'sex': 'female',
        'ageRange': '26-30',
        'footLengthCm': {'L': 26.0, 'R': 26.0},
      });
      expect(j['roomTempC'], 27.0);
      // Leaving the flow lets the screen sleep again.
      await tester.tap(find.byTooltip('กลับ'));
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      expect(rig.wakelock, [true, false]);
      expect(active(), isNull);
      expect(
        find.byKey(const ValueKey('capture-session-SI-003_20261110-090000')),
        findsOneWidget,
      );
    });

    testWidgets('pre-check blocks a 79 % battery', (tester) async {
      rig = WidgetRig(rightBattery: 79);
      await pumpApp(
        tester,
        initialRoute: Routes.capture,
        now: rig.now,
        overrides: rig.overrides,
        settle: false,
      );
      await tester.pump(const Duration(milliseconds: 200));
      await tester.enterText(byKey('capture-code'), 'SI-001');
      await tester.pump();
      expect(find.textContaining('battery 79 % < 80 %'), findsOneWidget);
      expect(
        tester.widget<FilledButton>(byKey('capture-start')).onPressed,
        isNull,
      );
    });
  });

  // S12: a board without battery measurement (battery_pct 255).
  group('manual battery check (S12)', () {
    Future<void> pumpCaptureHome(WidgetTester tester) async {
      await pumpApp(
        tester,
        initialRoute: Routes.capture,
        now: rig.now,
        overrides: rig.overrides,
        settle: false,
      );
      await tester.pump(const Duration(milliseconds: 200));
    }

    /// The list builds lazily and the confirmation rows push the form
    /// down: back to the top, then down until [key] is on screen.
    Future<void> reveal(WidgetTester tester, String key) async {
      await tester.drag(find.byType(Scrollable).first, const Offset(0, 3000));
      await tester.pump();
      await tester.scrollUntilVisible(
        byKey(key),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.pump();
    }

    Future<void> typeCode(WidgetTester tester, String code) async {
      await reveal(tester, 'capture-code');
      await typeInto(tester, 'capture-code', code);
    }

    Future<VoidCallback?> start(WidgetTester tester) async {
      await reveal(tester, 'capture-start');
      return tester.widget<FilledButton>(byKey('capture-start')).onPressed;
    }

    Future<void> tick(WidgetTester tester, String side) async {
      await reveal(tester, 'capture-battery-check-$side');
      await tester.tap(byKey('capture-battery-check-$side'));
      await tester.pump();
    }

    Future<bool?> ticked(WidgetTester tester, String side) async {
      await reveal(tester, 'capture-battery-check-$side');
      return tester
          .widget<CheckboxListTile>(byKey('capture-battery-check-$side'))
          .value;
    }

    testWidgets('one foot 255: SI- needs its check; TEST- does not', (
      tester,
    ) async {
      rig.dispose();
      rig = WidgetRig(leftBattery: 255);
      await pumpCaptureHome(tester);
      expect(
        find.textContaining('battery not measured (USB/255)'),
        findsWidgets,
      );
      expect(byKey('capture-battery-check-L'), findsOneWidget);
      expect(byKey('capture-battery-check-R'), findsNothing);
      expect(
        find.textContaining(
          "I charged this insole's battery fully or measured it at ≥ 3.9 V "
          'just now.',
        ),
        findsOneWidget,
      );
      await typeCode(tester, 'SI-005');
      await fillStudyFields(tester);
      expect(await start(tester), isNull);
      await tick(tester, 'L');
      expect(await ticked(tester, 'L'), isTrue);
      expect(await start(tester), isNotNull);
      await tick(tester, 'L');
      expect(await start(tester), isNull);
      // TEST-: allowed without it.
      await typeCode(tester, 'TEST-005');
      expect(await start(tester), isNotNull);
      await reveal(tester, 'capture-battery-check-L');
      expect(find.textContaining('Optional for TEST- codes'), findsOneWidget);
    });

    testWidgets('both feet 255: each needs its own; recorded; the next '
        'session starts unticked', (tester) async {
      rig.dispose();
      rig = WidgetRig(leftBattery: 255, rightBattery: 255);
      await pumpCaptureHome(tester);
      await typeCode(tester, 'SI-003');
      await fillStudyFields(tester);
      await tick(tester, 'L');
      expect(await start(tester), isNull);
      // Short of the stale limit: both feet still streaming.
      rig.t = rig.t.add(const Duration(milliseconds: 500));
      await tick(tester, 'R');
      expect(await start(tester), isNotNull);
      await tester.ensureVisible(byKey('capture-start'));
      await tester.tap(byKey('capture-start'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      final j = readJson(
        File('${rig.research.path}/SI-003_20261110-090000/session.json'),
      );
      final t0 = DateTime(2026, 11, 10, 9).millisecondsSinceEpoch;
      expect(j['batteryManualCheck'], {
        'L': {'batteryManualCheck': true, 'batteryManualCheckUnixMs': t0},
        'R': {'batteryManualCheck': true, 'batteryManualCheckUnixMs': t0 + 500},
      });
      // Back on the start screen: nothing carried to the next session.
      await tester.tap(find.byTooltip('กลับ'));
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      expect(await ticked(tester, 'L'), isFalse);
      expect(await ticked(tester, 'R'), isFalse);
      await typeCode(tester, 'SI-007');
      await fillStudyFields(tester);
      expect(await start(tester), isNull);
    });

    testWidgets('opening an older session clears the ticks', (tester) async {
      rig.dispose();
      rig = WidgetRig(leftBattery: 255);
      rig.newSession(code: 'TEST-002').dispose();
      await pumpCaptureHome(tester);
      await tick(tester, 'L');
      expect(await ticked(tester, 'L'), isTrue);
      await reveal(tester, 'capture-session-TEST-002_20261110-090000');
      await tester.tap(
        find.descendant(
          of: byKey('capture-session-TEST-002_20261110-090000'),
          matching: find.byType(OutlinedButton),
        ),
      );
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      await tester.tap(find.byTooltip('กลับ'));
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      expect(await ticked(tester, 'L'), isFalse);
    });

    testWidgets('a foot that stops streaming loses its tick', (tester) async {
      rig.dispose();
      rig = WidgetRig(leftBattery: 255);
      await pumpCaptureHome(tester);
      await typeCode(tester, 'SI-005');
      await fillStudyFields(tester);
      await tick(tester, 'L');
      expect(await start(tester), isNotNull);
      // No packet for longer than the stale limit: both feet stop.
      rig.t = rig.t.add(const Duration(seconds: 4));
      await tester.pump(const Duration(milliseconds: 300));
      expect(byKey('capture-battery-check-L'), findsNothing);
      // The same board streams again: the box is back, unticked.
      rig.left.packet();
      rig.right.packet();
      await tester.pump(const Duration(milliseconds: 300));
      expect(await ticked(tester, 'L'), isFalse);
      expect(await start(tester), isNull);
    });

    testWidgets('a tick belongs to one subject code', (tester) async {
      rig.dispose();
      rig = WidgetRig(leftBattery: 255);
      await pumpCaptureHome(tester);
      // Ticked before any code: the first valid code claims it.
      await tick(tester, 'L');
      await typeCode(tester, 'SI-005');
      await fillStudyFields(tester);
      expect(await ticked(tester, 'L'), isTrue);
      expect(await start(tester), isNotNull);
      // Another code: the tick is gone.
      await typeCode(tester, 'SI-007');
      expect(await ticked(tester, 'L'), isFalse);
      expect(await start(tester), isNull);
      // Ticked for SI-007, then the code changes to a TEST- code.
      await tick(tester, 'L');
      await typeCode(tester, 'TEST-007');
      expect(await ticked(tester, 'L'), isFalse);
      // TEST- starts without it; back to SI-007 needs a new tick.
      expect(await start(tester), isNotNull);
      await typeCode(tester, 'SI-007');
      expect(await start(tester), isNull);
    });

    testWidgets('a real 79 % shows no confirmation', (tester) async {
      rig.dispose();
      rig = WidgetRig(rightBattery: 79);
      await pumpCaptureHome(tester);
      expect(byKey('capture-battery-check-L'), findsNothing);
      expect(byKey('capture-battery-check-R'), findsNothing);
    });
  });

  testWidgets('foot length outside 25.5–27.5 cm blocks an SI code, '
      'not a TEST code', (tester) async {
    await pumpApp(
      tester,
      initialRoute: Routes.capture,
      now: rig.now,
      overrides: rig.overrides,
      settle: false,
    );
    await tester.pump(const Duration(milliseconds: 200));
    VoidCallback? start() =>
        tester.widget<FilledButton>(byKey('capture-start')).onPressed;

    await typeInto(tester, 'capture-code', 'SI-001');
    await fillStudyFields(tester, footR: '25.0');
    expect(
      find.byKey(const ValueKey('capture-foot-ineligible')),
      findsOneWidget,
    );
    expect(
      find.text(
        'Does not meet the inclusion criteria (foot length 25.5–27.5 cm).',
      ),
      findsOneWidget,
    );
    expect(start(), isNull);
    await typeInto(tester, 'capture-foot-r', '27.5');
    expect(find.byKey(const ValueKey('capture-foot-ineligible')), findsNothing);
    expect(start(), isNotNull);
    await typeInto(tester, 'capture-foot-r', '25.0');
    await typeInto(tester, 'capture-code', 'TEST-001');
    expect(find.byKey(const ValueKey('capture-foot-ineligible')), findsNothing);
    expect(start(), isNotNull);
  });

  testWidgets('SI codes need every field (doc 03); TEST codes keep them '
      'optional', (tester) async {
    await pumpApp(
      tester,
      initialRoute: Routes.capture,
      now: rig.now,
      overrides: rig.overrides,
      settle: false,
    );
    await tester.pump(const Duration(milliseconds: 200));
    VoidCallback? start() =>
        tester.widget<FilledButton>(byKey('capture-start')).onPressed;
    Finder missing(String what) => find.text('Required for SI- codes: $what.');

    await typeInto(tester, 'capture-code', 'SI-001');
    expect(find.text('Sex'), findsOneWidget);
    expect(
      missing('sex, age range, foot L, foot R, room temperature'),
      findsOneWidget,
    );
    expect(start(), isNull);

    await fillStudyFields(tester);
    expect(byKey('capture-missing'), findsNothing);
    expect(start(), isNotNull);

    await typeInto(tester, 'capture-room', '');
    expect(missing('room temperature'), findsOneWidget);
    expect(start(), isNull);

    // Filled but not a number: not valid either.
    await typeInto(tester, 'capture-room', '2.5.5');
    expect(find.text('Not a number'), findsOneWidget);
    expect(start(), isNull);
    await typeInto(tester, 'capture-room', '27');
    expect(start(), isNotNull);

    // A rehearsal code starts with the fields blank.
    await typeInto(tester, 'capture-foot-l', '');
    await typeInto(tester, 'capture-room', '');
    await typeInto(tester, 'capture-code', 'TEST-001');
    expect(find.text('Sex (optional)'), findsOneWidget);
    expect(byKey('capture-missing'), findsNothing);
    expect(start(), isNotNull);
  });

  group('flow', () {
    testWidgets('recording: Back is blocked; a short touch does nothing; '
        'a 2 s hold stops', (tester) async {
      final s = rig.newSession();
      await pumpCapture(tester, rig, CaptureFlowScreen(session: s));
      await tapScrolled(tester, 'capture-record');
      expect(s.phase, CapturePhase.recording);

      await tester.binding.handlePopRoute();
      await tester.pump();
      expect(find.byType(CaptureFlowScreen), findsOneWidget);

      await tester.tap(byKey('capture-stop'));
      await hold(tester, 'capture-stop', const Duration(seconds: 1));
      expect(s.phase, CapturePhase.recording);
      await hold(
        tester,
        'capture-stop',
        const Duration(seconds: 2, milliseconds: 50),
      );
      expect(s.phase, CapturePhase.saving);
      await tester.pump(const Duration(seconds: 1));
      expect(s.phase, CapturePhase.saved);
      expect(s.attempt!.endReason, EndReason.stoppedEarly);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('reduce motion: no hold ring, the hold still acts (rule 16)', (
      tester,
    ) async {
      final s = rig.newSession();
      await pumpCapture(
        tester,
        rig,
        CaptureFlowScreen(session: s),
        reduceMotion: true,
      );
      await tapScrolled(tester, 'capture-record');
      expect(
        find.descendant(
          of: byKey('capture-stop'),
          matching: find.byType(CircularProgressIndicator),
        ),
        findsNothing,
      );
      final g = await tester.startGesture(
        tester.getCenter(byKey('capture-stop')),
      );
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Keep holding…'), findsOneWidget);
      await tester.pump(const Duration(seconds: 1, milliseconds: 50));
      await g.up();
      await tester.pump();
      expect(s.phase, CapturePhase.saving);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('redo asks first, then keeps a1 and records a2', (
      tester,
    ) async {
      final s = rig.newSession();
      await pumpCapture(tester, rig, CaptureFlowScreen(session: s));
      await tapScrolled(tester, 'capture-record');
      await rig.walk(tester, const Duration(seconds: 11));
      await tapScrolled(tester, 'capture-redo');
      await tester.tap(byKey('capture-redo-confirm'));
      await tester.pump();
      expect(s.phase, CapturePhase.ready);
      final a1 = readJson(
        File('${s.dir.path}/TEST-001_00_calibration_a1.json'),
      );
      expect(a1['invalidReason'], 'redo');
      expect(find.textContaining('attempt 2'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('a foot dropping mid-recording shows a banner and cues', (
      tester,
    ) async {
      final s = rig.newSession();
      await pumpCapture(tester, rig, CaptureFlowScreen(session: s));
      await tapScrolled(tester, 'capture-record');
      await rig.walk(tester, const Duration(seconds: 2));
      rig
        ..rightOn = false
        ..right.set(const LinkSearching(deviceId: 'X'));
      await rig.walk(tester, const Duration(seconds: 1));
      expect(byKey('capture-link-lost-right'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });
  });

  // User decision 5 (2026-11-01): an alert raised while the session
  // screen is open posts no notification, so the screen shows it.
  testWidgets('alerts of this session show on Ready and Saved, not while '
      'recording; another session\'s do not', (tester) async {
    final s = rig.newSession();
    NewAlert alert(String stamp, AlertKind kind, int minute) => NewAlert(
      kind: kind,
      patientLevel: PatientLevel.careful,
      atMs: DateTime(2026, 11, 10, 9, minute).millisecondsSinceEpoch,
      side: FootSide.left,
      zone: 'meta1',
      measuredValue: 2.5,
      threshold: 2.2,
      captureStamp: stamp,
    );
    final repo = DriftAlertRepository(rig.db);
    await tester.runAsync(
      () => repo.add(alert('20261109-090000', AlertKind.pressurePeak, 1)),
    );
    await pumpCapture(tester, rig, CaptureFlowScreen(session: s));
    expect(byKey('capture-session-alerts'), findsNothing);

    await tester.runAsync(
      () =>
          repo.add(alert(captureStampOf(s.sessionId), AlertKind.tempDelta, 2)),
    );
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pump();
    const line =
        'Alerts this session: 1 (no notification) · latest TEMP_DELTA L 09:02';
    expect(find.text(line), findsOneWidget);

    await tapScrolled(tester, 'capture-record');
    expect(s.phase, CapturePhase.recording);
    expect(byKey('capture-session-alerts'), findsNothing);
    await rig.walk(tester, const Duration(seconds: 11));
    expect(s.phase, CapturePhase.saved);
    expect(find.text(line), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  group('trial-00 baseline line (BACKLOG 74, user decision 4b)', () {
    const vectors = '../shared/test_vectors/baseline';

    /// Pumps until the line's file read (real I/O) has finished.
    Future<void> settle(WidgetTester tester) async {
      for (var k = 0; k < 20; k++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 20)),
        );
        await tester.pump();
        if (find.textContaining('Checking').evaluate().isEmpty) return;
      }
    }

    Future<void> pumpLine(WidgetTester tester, String csv, Duration planned) =>
        pumpCapture(
          tester,
          rig,
          Scaffold(
            body: TrialBaselineLine(
              csv: File('$vectors/$csv'),
              plannedCalibration: planned,
            ),
          ),
        );

    testWidgets('a good 30 s trial 00: OK with both feet\'s samples', (
      tester,
    ) async {
      await pumpLine(tester, 'ok.csv', const Duration(seconds: 30));
      await settle(tester);
      expect(
        find.text(
          'Baseline (30 s standing): OK · left 1504 · right 1504 samples',
        ),
        findsOneWidget,
      );
    });

    testWidgets('a failed trial 00: the foot, the reason and redo now', (
      tester,
    ) async {
      await pumpLine(tester, 'moved.csv', const Duration(seconds: 30));
      await settle(tester);
      expect(
        find.text(
          'Baseline failed (left: fewer than 500 samples standing on it; '
          'right: fewer than 500 samples standing on it). Redo trial 00 '
          'now, while the volunteer is here',
        ),
        findsOneWidget,
      );
    });

    testWidgets('a rehearsal (TEST-) calibration: information, not a failure, '
        'on the Saved screen', (tester) async {
      final s = rig.newSession();
      await pumpCapture(tester, rig, CaptureFlowScreen(session: s));
      await tapScrolled(tester, 'capture-record');
      await rig.walk(tester, const Duration(seconds: 11));
      expect(s.phase, CapturePhase.saved);
      expect(
        find.text(
          'Baseline not checked: it needs 30 s of standing; this rehearsal '
          'calibration is 10 s',
        ),
        findsOneWidget,
      );
      // Display only: the flow goes on as before.
      expect(byKey('capture-next'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });
  });
}
