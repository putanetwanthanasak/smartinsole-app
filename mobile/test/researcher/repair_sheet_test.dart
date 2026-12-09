import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/ble_central.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/ble/ble_providers.dart';
import 'package:smartinsole/settings/settings_store.dart';
import 'package:smartinsole/ui/screens/researcher/researcher_sheets.dart';

import '../connection/connection_rig.dart';

/// S10b spec review (report 046 §7): the re-pair sheet never shows the
/// previously bound board as found before a fresh search has seen it, and
/// Bluetooth off gives a clear message, not an endless spinner.
void main() {
  Future<void> openSheet(WidgetTester tester) async {
    final context = tester.element(
      find.byKey(const ValueKey('connect-action-left')),
    );
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (_) => const RepairSheet(side: FootSide.left),
    );
    await pumpFor(tester, const Duration(milliseconds: 500));
  }

  late ProviderContainer container;

  List<String> logLines() => [
    for (final e in container.read(bleHubProvider).log.entries) e.message,
  ];

  testWidgets('the old board is never shown as found before the re-pair has '
      'cleared it and a fresh search found a board', (tester) async {
    final store = MemorySettingsStore();
    // The STOP write takes a while, as on a phone: the window in
    // which the store still holds the old address.
    final board = leftBoard()
      ..controlWriteDelay = const Duration(milliseconds: 300);
    await pumpConnection(tester, insoles: [board], settings: store);
    await tapAndRun(tester, 'connect-action-left', const Duration(seconds: 2));
    expect(store.boundInsole(FootSide.left), 'L1');

    container = ProviderScope.containerOf(
      tester.element(find.byKey(const ValueKey('connect-action-left'))),
    );
    await openSheet(tester);
    await tester.tap(find.byKey(const ValueKey('sheet-confirm')));
    var sawSearching = false;
    for (var i = 0; i < 200; i++) {
      await tester.pump(
        i == 0 ? Duration.zero : const Duration(milliseconds: 10),
      );
      if (find
          .byKey(const ValueKey('repair-searching'))
          .evaluate()
          .isNotEmpty) {
        sawSearching = true;
      }
      if (find.byKey(const ValueKey('repair-found')).evaluate().isNotEmpty) {
        final log = logLines();
        final cleared = log.lastIndexWhere(
          (l) => l.contains('re-pair: binding cleared'),
        );
        final found = log.lastIndexWhere(
          (l) => l.contains("found this foot's insole"),
        );
        expect(cleared, isNonNegative, reason: 'found shown before the clear');
        expect(
          found,
          greaterThan(cleared),
          reason: 'found shown before a fresh search found a board',
        );
      }
    }
    expect(sawSearching, isTrue);
    await pumpFor(tester, const Duration(seconds: 3));
    expect(find.byKey(const ValueKey('repair-found')), findsOneWidget);
    expect(store.boundInsole(FootSide.left), 'L1');
    await unmount(tester);
  });

  testWidgets('Bluetooth off: a clear message, the binding kept, no spinner; '
      'retry once on', (tester) async {
    final store = MemorySettingsStore();
    final central = await pumpConnection(
      tester,
      insoles: [leftBoard()],
      settings: store,
    );
    await tapAndRun(tester, 'connect-action-left', const Duration(seconds: 2));
    await openSheet(tester);
    central.setAdapter(AdapterState.off);
    await pumpFor(tester, const Duration(milliseconds: 500));
    await tester.tap(find.byKey(const ValueKey('sheet-confirm')));
    await pumpFor(tester, const Duration(seconds: 10));
    expect(find.byKey(const ValueKey('repair-bluetooth-off')), findsOneWidget);
    expect(find.text('บลูทูธยังไม่พร้อม'), findsOneWidget);
    expect(find.byType(CircularProgressIndicator), findsNothing);
    expect(store.boundInsole(FootSide.left), 'L1');

    central.setAdapter(AdapterState.on);
    await pumpFor(tester, const Duration(milliseconds: 500));
    await tester.tap(find.byKey(const ValueKey('sheet-confirm')));
    await pumpFor(tester, const Duration(seconds: 4));
    expect(find.byKey(const ValueKey('repair-found')), findsOneWidget);
    await unmount(tester);
  });
}
