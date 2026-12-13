import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/ui/pressure_share.dart';
import 'package:smartinsole/ui/widgets/foot_map.dart';

Future<void> pumpMap(
  WidgetTester tester,
  List<ShareLevel>? levels, {
  bool reduced = false,
  int? ring,
}) => tester.pumpWidget(
  MediaQuery(
    data: MediaQueryData(disableAnimations: reduced),
    child: Directionality(
      textDirection: TextDirection.ltr,
      child: Center(
        child: FootMap(
          side: FootSide.left,
          levels: levels,
          ringChannel: ring,
          semanticLabel: 'เท้าซ้าย',
          width: 84,
          height: 188,
        ),
      ),
    ),
  ),
);

void main() {
  const low = ShareLevel.low;
  final allLow = List.filled(6, low);
  final oneHigh = [ShareLevel.high, ...List.filled(5, low)];

  testWidgets('the dot of an active alert pulses, at any level', (
    tester,
  ) async {
    await pumpMap(tester, allLow, ring: 1);
    await tester.pump(const Duration(milliseconds: 500));
    expect(tester.hasRunningAnimations, isTrue);
  });

  testWidgets('reduce motion: no pulse, the ring stays still', (tester) async {
    await pumpMap(tester, oneHigh, reduced: true, ring: 0);
    await tester.pump();
    expect(tester.hasRunningAnimations, isFalse);
  });

  testWidgets('a high share alone is no alert: no pulse (S14)', (tester) async {
    await pumpMap(tester, oneHigh);
    await tester.pump(const Duration(milliseconds: 500));
    expect(tester.hasRunningAnimations, isFalse);
  });

  testWidgets('a level change tweens, and a retarget mid-tween continues '
      'from where it is', (tester) async {
    await pumpMap(tester, allLow);
    await pumpMap(tester, [ShareLevel.medium, ...List.filled(5, low)]);
    await tester.pump(const Duration(milliseconds: 100));
    expect(tester.hasRunningAnimations, isTrue);
    // A 10 Hz update with the same levels does not restart anything.
    await pumpMap(tester, [ShareLevel.medium, ...List.filled(5, low)]);
    await tester.pump(const Duration(milliseconds: 250));
    expect(tester.hasRunningAnimations, isFalse);
  });

  testWidgets('reduce motion: a level change is immediate', (tester) async {
    await pumpMap(tester, allLow, reduced: true);
    await pumpMap(tester, [
      ShareLevel.medium,
      ...List.filled(5, low),
    ], reduced: true);
    await tester.pump();
    expect(tester.hasRunningAnimations, isFalse);
  });
}
