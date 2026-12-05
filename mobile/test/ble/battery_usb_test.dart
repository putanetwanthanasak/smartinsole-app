import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/ble_protocol.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/device/display_snapshot.dart';
import 'package:smartinsole/ui/screens/connection/connection_model.dart';
import 'package:smartinsole/ui/screens/researcher/researcher_model.dart';

/// S10b: `battery_pct` 255 is a board with no battery on USB power
/// (DATA-CONTRACT §3.3). It reads "USB", never "255%".
void main() {
  test('batteryText', () {
    expect(batteryText(92), '92%');
    expect(batteryText(0), '0%');
    expect(batteryText(255), 'USB');
    expect(isExternalPower(255), isTrue);
    expect(isExternalPower(100), isFalse);
    expect(isExternalPower(null), isFalse);
  });

  test('Connection card line', () {
    String? line(int pct) => ConnectionCopy.connectedLine(
      FootCardState(
        side: FootSide.left,
        kind: CardKind.connected,
        batteryPct: pct,
        firmware: '1.2',
      ),
    );
    expect(line(92), 'แบต 92% · เฟิร์มแวร์ 1.2');
    expect(line(255), 'USB · เฟิร์มแวร์ 1.2');
  });

  test('Researcher readiness shows USB and lets TEST- rehearsals start', () {
    FootView foot(FootSide s, int pct) => FootView(
      side: s,
      connection: FootConnection.streaming,
      batteryPct: pct,
      firmware: '1.2',
      kpa: List.filled(6, 0),
    );
    final snap = DisplaySnapshot(
      at: DateTime(2026, 12, 3),
      left: foot(FootSide.left, 255),
      right: foot(FootSide.right, 90),
      deltaC: const [],
    );
    final battery = readinessChecks(
      snap,
      (_) => 50,
    ).firstWhere((c) => c.text.startsWith('แบตเตอรี่'));
    expect(battery.text, contains('ซ้าย USB'));
    expect(battery.text, isNot(contains('255')));
    expect(battery.ok, isTrue);
  });
}
