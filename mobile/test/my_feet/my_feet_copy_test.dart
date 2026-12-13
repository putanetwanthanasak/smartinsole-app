import 'package:flutter_test/flutter_test.dart' hide expect;
import 'package:smartinsole/ble/ble_protocol.dart';
import 'package:smartinsole/ble/packets.dart';
import 'package:smartinsole/config/foot_layout.dart';
import 'package:smartinsole/rules/alert_code.dart';
import 'package:smartinsole/rules/alert_copy.dart';
import 'package:smartinsole/rules/patient_status.dart';
import 'package:smartinsole/ui/pressure_share.dart';
import 'package:smartinsole/ui/screens/home/home_model.dart';
import 'package:smartinsole/ui/screens/my_feet/my_feet_copy.dart';
import 'package:smartinsole/ui/widgets/temp_site_map.dart' show TempSiteMark;
import 'package:smartinsole/ui/screens/my_feet/my_feet_model.dart';

import '../helpers/pump_app.dart' show testThresholds;
import '../helpers/plain_text.dart';

const _low = ShareLevel.low;
const _mid = ShareLevel.medium;
const _high = ShareLevel.high;

PressureFootView _foot(
  FootSide side,
  List<int> kpa,
  List<ShareLevel> levels, {
  int? peak,
  int? pti,
  int? conc,
  int? alert,
}) => PressureFootView(
  map: FootMapView(side: side, levels: levels, alertChannel: alert),
  kpa: kpa,
  sharePct: [
    for (final s in loadShares([for (final k in kpa) k.toDouble()])) s.round(),
  ],
  walkingPeakKpa: peak,
  ptiKpaS: pti,
  concentrationPct: conc,
);

PressureFootView _none(FootSide side) =>
    PressureFootView(map: FootMapView(side: side));

final _lows = List.filled(footLayout.zones.length, _low);
final _flat = [40, 45, 50, 30, 25, 60];

/// MTH1 and the heel centre.
const _fore = 1;
const _heel = 5;

/// Both feet's readings: [fore] ΔT at MTH1, [heel] at the heel centre,
/// [other] elsewhere (31.0 / 30.7 at MTH1, 30.6 / 30.6 at the heel).
TempTabView _temp({
  bool left = true,
  bool right = true,
  double? fore = 0.3,
  double? heel = 0.0,
  double? other = 0.1,
  Map<int, TempAlertView> alerts = const {},
  Map<int, TempQuality> leftQualityAt = const {},
}) {
  List<double?> c(double atFore, double atHeel, double other) => [
    for (var i = 0; i < TempLayout.siteCount; i++)
      i == _fore
          ? atFore
          : i == _heel
          ? atHeel
          : other,
  ];
  List<TempQuality> q([Map<int, TempQuality> at = const {}]) => [
    for (var i = 0; i < TempLayout.siteCount; i++) at[i] ?? TempQuality.normal,
  ];
  final List<double?> d = left && right
      ? [
          for (var i = 0; i < TempLayout.siteCount; i++)
            i == _fore
                ? fore
                : i == _heel
                ? heel
                : other,
        ]
      : const [];
  return TempTabView(
    left: TempFootView(
      side: FootSide.left,
      usable: left,
      celsius: left ? c(31.0, 30.6, 30.9) : const [],
      quality: left ? q(leftQualityAt) : const [],
    ),
    right: TempFootView(
      side: FootSide.right,
      usable: right,
      celsius: right ? c(30.7, 30.6, 30.8) : const [],
      quality: right ? q() : const [],
    ),
    minute: DateTime(2026, 10, 25, 13),
    deltaC: d,
    warmerAbove: warmerOf(d, testThresholds.deltaC),
    alerts: alerts,
  );
}

/// Both feet streaming with per-site ΔT [d] (left minus right).
TempTabView _deltas(
  List<double?> d, {
  Map<int, TempAlertView> alerts = const {},
}) => TempTabView(
  left: _temp().left,
  right: _temp().right,
  minute: DateTime(2026),
  deltaC: d,
  warmerAbove: warmerOf(d, testThresholds.deltaC),
  alerts: alerts,
);

TempAlertView _alert(int site, double d, {int? consecutive = 2}) =>
    TempAlertView(
      site: site,
      warmerSide: FootSide.right,
      deltaC: d,
      consecutive: consecutive,
    );

void main() {
  final t = testThresholds;

  group('pressure banner', () {
    test('safe, and level 2 stays safe', () {
      final v = PressureTabView(
        left: _foot(FootSide.left, _flat, [_mid, ..._lows.skip(1)]),
        right: _foot(FootSide.right, _flat, _lows),
      );
      final b = pressureBanner(v);
      expect(b.level, PatientLevel.safe);
      expect(b.title, 'ยังไม่มีการเตือนเรื่องแรงกด');
      expect(b.line, isNull, reason: 'title only (S14)');
      expect(b.linkCode, isNull);
      expect(b.connect, isFalse);
    });

    test('no data: connect button, never safe', () {
      final b = pressureBanner(
        PressureTabView(
          left: _none(FootSide.left),
          right: _none(FootSide.right),
        ),
      );
      expect(b.level, PatientLevel.noData);
      expect(b.title, 'ยังไม่ได้รับข้อมูล');
      expect(b.connect, isTrue);
    });

    test('one foot missing names it', () {
      final b = pressureBanner(
        PressureTabView(
          left: _foot(FootSide.left, _flat, _lows),
          right: _none(FootSide.right),
        ),
      );
      expect(b.level, PatientLevel.noData);
      expect(b.title, 'ยังไม่ได้รับข้อมูลเท้าขวา');
      expect(b.line, 'ต้องเชื่อมต่อแผ่นรองเท้าขวาก่อน');
      expect(b.connect, isTrue);
    });

    test("a level-3 rule wins, with the alert's own copy", () {
      const cause = StatusCause(
        code: AlertCode.pressurePeak,
        side: FootSide.left,
        channel: 1,
      );
      final b = pressureBanner(
        PressureTabView(
          left: _foot(FootSide.left, _flat, _lows),
          right: _none(FootSide.right),
          cause: cause,
        ),
      );
      final copy = alertCopyFor(
        AlertCode.pressurePeak,
        side: FootSide.left,
        channel: 1,
      );
      expect(b.level, PatientLevel.careful);
      expect(b.title, copy.title);
      expect(b.line, copy.detail);
      expect(b.linkCode, AlertCode.pressurePeak);
      expect(b.linkSide, FootSide.left);
      expect(b.linkChannel, 1);
      expect(b.connect, isFalse);
    });
  });

  group('top zones', () {
    test('ranked by the higher share; both sides when the level matches', () {
      final v = PressureTabView(
        left: _foot(
          FootSide.left,
          [40, 210, 50, 30, 25, 60],
          [_low, _high, _low, _low, _low, _low],
        ),
        right: _foot(FootSide.right, _flat, _lows),
      );
      final rows = topZones(v);
      expect(rows, hasLength(topZoneCount));
      expect(rows[0].channel, 1);
      expect(rows[0].side, FootSide.left);
      expect(rows[0].level, _high);
      expect(rows[1].channel, 5);
      expect(rows[1].sideText, 'ทั้งสองข้าง');
      expect(rows[2].channel, 2);
    });

    test("ranked by the share of the zone's own foot, not by kPa", () {
      final rows = topZones(
        PressureTabView(
          // 100 of 400 kPa: 25 %.
          left: _foot(
            FootSide.left,
            [60, 60, 60, 60, 60, 100],
            [_low, _low, _low, _low, _low, _mid],
          ),
          // 50 of 100 kPa: half of this foot.
          right: _foot(
            FootSide.right,
            [50, 10, 10, 10, 10, 10],
            [_high, _low, _low, _low, _low, _low],
          ),
        ),
      );
      expect(rows.first.channel, 0);
      expect(rows.first.side, FootSide.right);
      expect(rows.first.word, 'มากกว่าจุดอื่น');
      expect(rows[1].channel, 5);
    });

    test('the alerting zone comes first, on its foot, once', () {
      final rows = topZones(
        PressureTabView(
          left: _foot(FootSide.left, _flat, _lows),
          right: _foot(FootSide.right, _flat, _lows, alert: 4),
        ),
      );
      expect(rows, hasLength(topZoneCount));
      expect(rows.first.channel, 4);
      expect(rows.first.side, FootSide.right);
      expect(rows.first.word, 'กำลังเตือน');
      expect(rows.skip(1).any((r) => r.alerting || r.channel == 4), isFalse);
    });

    test('one foot: its side is named; none: empty', () {
      final rows = topZones(
        PressureTabView(
          left: _none(FootSide.left),
          right: _foot(FootSide.right, _flat, _lows),
        ),
      );
      expect(rows.every((r) => r.side == FootSide.right), isTrue);
      expect(topZones(PressureTabView.initial), isEmpty);
    });
  });

  test('pressure detail rows: figures, "—", and thresholds from the file', () {
    final rows = pressureDetailRows(
      PressureTabView(
        left: _foot(FootSide.left, _flat, _lows, peak: 132, pti: 9, conc: 31),
        right: _none(FootSide.right),
      ),
      t,
    );
    expect(rows[0].value, 'ซ้าย 132 · ขวา — kPa');
    expect(rows[1].value, 'ซ้าย 9 · ขวา — kPa·s');
    expect(rows[2].value, 'ซ้าย 31% · ขวา —');
    expect(rows[3].value, contains('${t.alertKpa.round()} kPa'));
    expect(rows[3].value, contains('${t.ptiKpaS.round()} kPa·s'));
  });

  group('temperature banner', () {
    final at = DateTime(2026, 10, 25, 12, 57);
    const noSince = {FootSide.left: null, FootSide.right: null};

    test('safe with the latest time, or waiting', () {
      final b = tempBanner(_temp(), latestAt: at, since: noSince);
      expect(b.level, PatientLevel.safe);
      expect(b.line, 'วัดล่าสุด 12:57');
      expect(
        tempBanner(_temp(), latestAt: null, since: noSince).line,
        'รอผลการวัด',
      );
    });

    test('rest only while TEMP_DELTA holds, the larger site named', () {
      final b = tempBanner(
        _temp(
          fore: -2.6,
          heel: -2.4,
          alerts: {
            _fore: _alert(_fore, 2.6, consecutive: 3),
            _heel: _alert(_heel, 2.4, consecutive: null),
          },
        ),
        latestAt: at,
        since: noSince,
      );
      expect(b.level, PatientLevel.rest);
      expect(b.title, 'โคนนิ้วหัวแม่เท้าขวาอุ่นกว่าซ้าย 2.6 องศา');
      expect(b.linkCode, AlertCode.tempDelta);
      expect(b.linkSide, FootSide.right);
      expect(b.linkChannel, isNull, reason: 'TEMP_DELTA is one per foot');
      // Above once, not yet twice: still safe.
      expect(
        tempBanner(_temp(fore: -2.6), latestAt: at, since: noSince).level,
        PatientLevel.safe,
      );
    });

    test('one foot missing: since when, or not connected today', () {
      final b = tempBanner(
        _temp(right: false),
        latestAt: at,
        since: {FootSide.left: null, FootSide.right: at},
      );
      expect(b.level, PatientLevel.noData);
      expect(b.title, 'เทียบความอุ่นไม่ได้');
      expect(b.line, 'เท้าขวาหลุดการเชื่อมต่อตั้งแต่ 12:57');
      expect(
        tempBanner(_temp(right: false), latestAt: at, since: noSince).line,
        'เท้าขวายังไม่ได้เชื่อมต่อ',
      );
    });

    test('both streaming but no site compares: never safe', () {
      final b = tempBanner(
        _temp(fore: null, heel: null, other: null),
        latestAt: at,
        since: noSince,
      );
      expect(b.level, PatientLevel.noData);
      expect(b.connect, isFalse);
    });

    test('both missing: the no-data banner', () {
      final b = tempBanner(
        _temp(left: false, right: false),
        latestAt: null,
        since: noSince,
      );
      expect(b.title, 'ยังไม่ได้รับข้อมูล');
      expect(b.connect, isTrue);
    });
  });

  group('temperature sites (layout A)', () {
    test('close, warmer above the threshold, alerting', () {
      final close = tempSites(_temp())[_heel];
      expect(close.note, 'ใกล้เคียงกัน');
      expect(close.markOn(FootSide.left), TempSiteMark.plain);
      expect(close.markOn(FootSide.right), TempSiteMark.plain);
      final over = tempSites(_temp(fore: -2.6))[_fore];
      expect(over.note, 'เท้าขวาอุ่นกว่า');
      expect(over.deltaC, 2.6);
      expect(over.alerting, isFalse);
      expect(over.siteTh, 'โคนนิ้วหัวแม่เท้า');
      expect(over.markOn(FootSide.right), TempSiteMark.warm);
      expect(over.markOn(FootSide.left), TempSiteMark.plain);
      final alerting = tempSites(
        _temp(fore: -2.6, alerts: {_fore: _alert(_fore, 2.6)}),
      )[_fore];
      expect(alerting.alerting, isTrue);
      expect(alerting.markOn(FootSide.right), TempSiteMark.warmRinged);
      expect(alerting.rowMark, TempSiteMark.warmRinged);
    });

    test('warmer is decided on the unrounded ΔT (Home and the engine)', () {
      // 2.21 is above 2.2 but shows as 2.2.
      expect(warmerOf([2.21, -2.21, 2.2, null], t.deltaC), [
        FootSide.left,
        FootSide.right,
        null,
        null,
      ]);
      final v = TempTabView(
        left: _temp().left,
        right: _temp().right,
        minute: DateTime(2026),
        deltaC: const [0.1, 2.2, 0.1, 0.1, 0.1, 0.1],
        warmerAbove: warmerOf(const [0.1, 2.21, 0.1, 0.1, 0.1, 0.1], t.deltaC),
      );
      final s = tempSites(v)[_fore];
      expect(s.deltaC, 2.2);
      expect(s.warmer, FootSide.left);
      expect(s.markOn(FootSide.left), TempSiteMark.warm);
    });

    test('exactly deltaC is close (above means more than)', () {
      expect(tempSites(_temp(fore: t.deltaC))[_fore].warmer, isNull);
    });

    test('while TEMP_DELTA holds the alert\'s foot is warmer, even after a '
        'reading back under the threshold', () {
      final s = tempSites(
        _temp(fore: -0.4, alerts: {_fore: _alert(_fore, 2.6)}),
      )[_fore];
      expect(s.warmer, FootSide.right);
      expect(s.markOn(FootSide.right), TempSiteMark.warmRinged);
    });

    test('rule 4/5: one foot missing, every site unreadable, never close', () {
      for (final s in tempSites(_temp(right: false))) {
        expect(s.unreadable, isTrue);
        expect(s.note, 'ยังวัดไม่ได้');
        expect(s.markOn(FootSide.left), TempSiteMark.unreadable);
        expect(s.markOn(FootSide.right), TempSiteMark.unreadable);
      }
      expect(topSites(_temp(right: false)), isEmpty);
      expect(
        topSitesEmptyLine(_temp(right: false)),
        'ต้องเชื่อมต่อทั้งสองข้าง',
      );
    });

    test('a site with no two-foot reading is unreadable; the others count', () {
      final sites = tempSites(_temp(fore: null));
      expect(sites[_fore].unreadable, isTrue);
      expect(sites[_fore].markOn(FootSide.left), TempSiteMark.unreadable);
      expect(sites[_heel].unreadable, isFalse);
      expect(
        topSites(_temp(fore: null)).map((s) => s.site),
        isNot(contains(_fore)),
      );
      expect(topSitesEmptyLine(_temp(fore: null)), isNull);
    });

    test('no site compares: no rows, "ยังวัดไม่ได้"', () {
      final v = _temp(fore: null, heel: null, other: null);
      expect(topSites(v), isEmpty);
      expect(topSitesEmptyLine(v), 'ยังวัดไม่ได้');
    });

    test('top 3: alerting first, then the largest |ΔT|, ties in zone '
        'order', () {
      List<int> top(TempTabView v) => [for (final s in topSites(v)) s.site];
      expect(top(_temp()), [_fore, 0, 2], reason: '0.3, then 0.1s in order');
      final big = _deltas([0.1, 0.2, 1.4, 0.1, 0.1, -1.9]);
      expect(top(big), [5, 2, 1]);
      final alerting = _deltas(
        [0.1, 0.2, 2.9, 0.1, -2.5, -2.3],
        alerts: {5: _alert(5, 2.3), 4: _alert(4, 2.5, consecutive: null)},
      );
      expect(top(alerting), [4, 5, 2]);
    });

    test('map labels name the warmer sites', () {
      final v = _deltas([0.1, 0.2, 0.1, 0.1, -2.5, -2.3]);
      final sites = tempSites(v);
      expect(
        tempMapLabel(FootSide.right, sites),
        'เท้าขวา ขอบเท้าด้านนอก และกลางส้นเท้าอุ่นกว่าเท้าซ้าย',
      );
      expect(
        tempMapLabel(FootSide.left, sites),
        'เท้าซ้าย ไม่มีจุดที่อุ่นกว่าเท้าขวา',
        reason: 'not "close at every site": the right foot is warmer at two',
      );
      expect(
        tempMapLabel(FootSide.left, tempSites(_temp())),
        'เท้าซ้าย ใกล้เคียงกับเท้าขวาทุกจุดที่วัดได้',
      );
      expect(
        tempMapLabel(FootSide.left, tempSites(_temp(right: false))),
        'เท้าซ้าย ยังวัดความอุ่นไม่ได้',
      );
    });
  });

  test('citation', () {
    expect(citation('Lavery et al. (2004)'), 'Lavery et al., 2004');
    expect(citation('เกณฑ์ของโครงงาน'), 'เกณฑ์ของโครงงาน');
  });

  group('temperature detail rows', () {
    test('both feet: values, quality, threshold with the source', () {
      final rows = tempDetailRows(
        _temp(leftQualityAt: {_fore: TempQuality.poorContact}),
        t,
        latestAt: DateTime(2026, 10, 25, 12, 57, 31),
        since: const {},
      );
      String row(String label) =>
          rows.firstWhere((r) => r.label == label).value;
      expect(
        row('วัดทุก'),
        '${TempLayout.notifyPeriod.inSeconds} วินาที · ล่าสุด 12:57:31',
      );
      expect(row('คุณภาพสัญญาณ'), 'เท้าซ้าย โคนนิ้วหัวแม่เท้า สัมผัสไม่ดี');
      expect(row('เกณฑ์'), contains('(Lavery et al., 2004)'));
      expect(row('เกณฑ์'), contains('ติดกัน ${t.consecutiveReadings} ครั้ง'));
    });

    test('all good: "ดีทั้ง 12 จุด"', () {
      final rows = tempDetailRows(_temp(), t, latestAt: null, since: const {});
      expect(rows.last.value, 'ดีทั้ง 12 จุด');
    });

    test('no reading yet or a site not read: never "ดี" (rule 5)', () {
      const left = TempFootView(side: FootSide.left, usable: true);
      final right = TempFootView(
        side: FootSide.right,
        usable: true,
        celsius: [30.7, null, 30.6, 30.6, 30.6, 30.6],
        quality: List.filled(TempLayout.siteCount, TempQuality.normal),
      );
      final rows = tempDetailRows(
        TempTabView(left: left, right: right, minute: DateTime(2026)),
        t,
        latestAt: null,
        since: const {},
      );
      expect(
        rows.last.value,
        'เท้าซ้าย ยังวัดไม่ได้\u00A0· เท้าขวา โคนนิ้วหัวแม่เท้า ยังวัดไม่ได้',
      );
    });

    test('alerting sites: the consecutive count where the engine has it', () {
      final rows = tempDetailRows(
        _temp(
          fore: -2.6,
          heel: -2.4,
          alerts: {
            _fore: _alert(_fore, 2.6, consecutive: 3),
            _heel: _alert(_heel, 2.4, consecutive: null),
          },
        ),
        t,
        latestAt: null,
        since: const {},
      );
      expect(
        rows.firstWhere((r) => r.label == 'วัดเกินเกณฑ์ติดกัน').value,
        'โคนนิ้วหัวแม่เท้า 3 ครั้ง (เกณฑ์ ${t.consecutiveReadings} ครั้ง)',
      );
    });

    test('one foot missing: no two-foot values', () {
      final rows = tempDetailRows(
        _temp(right: false),
        t,
        latestAt: null,
        since: const {},
      );
      expect(rows.first.label, 'เท้าขวา');
      expect(rows.first.value, 'ยังไม่ได้เชื่อมต่อ');
      // The table keeps the streaming foot's values; "ต่าง" needs both.
      final table = tempTable(_temp(right: false));
      expect(
        table[_fore],
        const TempTableRow('โคนนิ้วหัวแม่เท้า', '31.0', '—', '—'),
      );
    });

    test('the table: จุด / ซ้าย / ขวา / ต่าง for the 6 sites', () {
      final table = tempTable(_temp(fore: -0.3));
      expect(table, hasLength(TempLayout.siteCount));
      expect(
        table[_fore],
        const TempTableRow('โคนนิ้วหัวแม่เท้า', '31.0', '30.7', '0.3'),
      );
      expect(
        table[_heel],
        const TempTableRow('กลางส้นเท้า', '30.6', '30.6', '0.0'),
      );
      expect(tempTable(_temp(left: false, right: false)), isEmpty);
    });
  });
}
