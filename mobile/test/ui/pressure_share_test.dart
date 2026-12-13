import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ui/pressure_share.dart';

void main() {
  test('shares are percent of the foot, and 0 with no load', () {
    expect(loadShares([40, 10, 10, 20, 10, 10]), [40, 10, 10, 20, 10, 10]);
    expect(loadShares([80, 20, 20, 40, 20, 20]), [40, 10, 10, 20, 10, 10]);
    expect(loadShares(List.filled(6, 0)), List.filled(6, 0));
  });

  test('the colours do not depend on how high the kPa reads', () {
    List<ShareLevel> levels(double gain) => [
      for (final s in loadShares([
        for (final k in [50.0, 25, 10, 5, 5, 5]) k * gain,
      ]))
        shareLevel(s),
    ];
    expect(levels(40), levels(1));
    expect(levels(1), [
      ShareLevel.high,
      ShareLevel.medium,
      ...List.filled(4, ShareLevel.low),
    ]);
  });

  test('stops: medium from 20 %, high above 40 %', () {
    expect(shareLevel(19.9), ShareLevel.low);
    expect(shareLevel(20), ShareLevel.medium);
    expect(shareLevel(40), ShareLevel.medium);
    expect(shareLevel(40.1), ShareLevel.high);
  });

  test('an evenly loaded foot is all low', () {
    for (final s in loadShares(List.filled(6, 300))) {
      expect(shareLevel(s), ShareLevel.low);
    }
  });

  test('legend words', () {
    expect(ShareLevel.values.map((l) => l.th), [
      'น้อย',
      'ปานกลาง',
      'มากกว่าจุดอื่น',
    ]);
  });
}
