import '../../../config/foot_layout.dart';
import '../../../rules/alert_copy.dart';
import '../../../rules/patient_status.dart';
import '../../../text/thai_break.dart';
import 'home_model.dart';

export '../../../rules/alert_copy.dart' show formatDelta, nbsp, sideTh;

// Home copy (DESIGN-SPEC §6). The detail and advice strings are DRAFT
// health copy until the medical expert reviews them (DESIGN-SPEC
// Appendix A, decision 5); a rule's detail and advice come from
// `alertCopyFor`. Never use the terms or units kPa, ΔT or PAI on Home; the
// temperature difference appears only as "{x.x}°".

class StatusCopy {
  const StatusCopy({required this.title, this.detail, this.advice});

  final String title;

  /// Null: the title says it all (Safe; user, 1.0.1+15). A line about the
  /// values would be untrue for level 2, which keeps the card green.
  final String? detail;

  /// "สิ่งที่ควรทำตอนนี้" box; Be careful and Rest your feet only.
  final String? advice;
}

StatusCopy statusCopy(PatientStatus status) {
  switch (status.level) {
    case PatientLevel.noData:
      final missing = status.missingSide;
      return StatusCopy(
        title: 'ยังไม่ได้รับข้อมูล',
        // One foot missing names it (BACKLOG 38; S7 draft).
        detail: missing == null
            ? 'ยังไม่ได้เชื่อมต่อแผ่นรองเท้า จึงยังบอกไม่ได้ว่าเท้าปลอดภัยหรือไม่'
            : 'ยังไม่ได้เชื่อมต่อแผ่นรองเท้า${sideTh(missing)} '
                  'จึงยังบอกไม่ได้ว่าเท้า${sideTh(missing)}ปลอดภัยหรือไม่',
      );
    case PatientLevel.safe:
      return const StatusCopy(title: 'ไม่มีการเตือนเรื่องเท้าตอนนี้');
    case PatientLevel.careful:
    case PatientLevel.rest:
      final title = status.level == PatientLevel.rest
          ? 'ควรพักเท้าตอนนี้'
          : 'ควรระวัง';
      final c = status.cause!;
      final copy = alertCopyFor(
        c.code,
        side: c.side,
        channel: c.channel,
        value: c.deltaC,
      );
      final detail = copy.homeDetail;
      final advice = copy.homeAdvice;
      if (detail == null || advice == null) {
        throw ArgumentError('${c.code} does not set a Be-careful/Rest status');
      }
      return StatusCopy(title: title, detail: detail, advice: advice);
  }
}

/// No pressure alert holds now: My feet's banner title and Home's caption
/// (S14, user wording). It claims only what the rules check.
final noPressureAlert = 'ยังไม่มีการเตือนเรื่อง${keepTogether('แรงกด')}';

/// Pressure card caption and whether it is a warning. The warning follows
/// the active pressure alert, as My feet's banner does, never the dots.
(String, bool) mapCaption(FootMapView left, FootMapView right) {
  for (final m in [left, right]) {
    final c = m.alertChannel;
    if (c == null) continue;
    final zone = footLayout.zones[c];
    return (
      '${zone.region.displayTh}${sideTh(m.side)}รับ${keepTogether('น้ำหนัก')}มาก',
      true,
    );
  }
  final withData = [left, right].where((m) => m.hasData).toList();
  if (withData.isEmpty) {
    return ('ยังไม่มีข้อมูล ต้องเชื่อมต่อแผ่นรองเท้าก่อน', false);
  }
  if (withData.length == 1) {
    return ('$noPressureAlertเท้า${sideTh(withData.single.side)}', false);
  }
  return (noPressureAlert, false);
}

/// Screen-reader label of one foot map, e.g. "เท้าซ้าย
/// ปลายเท้ารับน้ำหนักมากกว่าจุดอื่น".
String mapLabel(FootMapView m) {
  final foot = 'เท้า${sideTh(m.side)}';
  if (!m.hasData) return '$foot ยังไม่มีข้อมูล';
  final alert = m.alertChannel;
  if (alert != null) {
    return '$foot มีการเตือนที่${footLayout.zones[alert].nameTh}';
  }
  final level = m.topLevel;
  if (level == null) return '$foot ทุกจุดรับน้ำหนักน้อย';
  final zone = footLayout.zones[m.topChannel!];
  return '$foot ${zone.region.th}รับน้ำหนัก${level.th}';
}

/// Temperature card note.
String tempNote(HomeView v) {
  final warm = v.warmerSide;
  if (v.deltaOver && warm != null) return 'เท้า${sideTh(warm)}อุ่นกว่าปกติ';
  return 'สองข้างอุ่นใกล้เคียงกัน';
}

/// Balance card note. While `ASYMMETRY_PEAK` holds it names the rule's
/// foot (and Home draws it in the Be-careful colour, BACKLOG 37).
String balanceNote(HomeView v) {
  final asym = v.asymmetrySide;
  if (asym != null) return 'ลงน้ำหนักเท้า${sideTh(asym)}มากกว่า';
  final heavy = v.heavierSide;
  if (v.uneven && heavy != null) {
    return 'ลงน้ำหนักเท้า${sideTh(heavy)}มากกว่า';
  }
  return 'ซ้ายและขวาพอ ๆ กัน';
}

const needBothFeet = 'ต้องเชื่อมต่อทั้งสองข้าง';
