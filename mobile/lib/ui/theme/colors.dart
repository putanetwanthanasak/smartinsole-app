import 'package:flutter/painting.dart';

/// Style D colour tokens from docs/design/DESIGN-SPEC.md section 1.
///
/// Only colours live here. Pressure kPa boundaries that pick between the
/// foot-dot levels come from shared/thresholds.json (rule 12), never from
/// this file.
abstract final class AppColors {
  /// Page background; foot-map fill; inner boxes on white cards.
  static const bg = Color(0xFFECFEFF);

  /// Cards, foot chips, settings button, bottom bar, sheets.
  static const surface = Color(0xFFFFFFFF);

  /// Primary text, headings, big numbers.
  static const ink = Color(0xFF164E63);

  /// Secondary text, inactive tabs, dot outlines.
  static const inkMuted = Color(0xFF475569);

  /// Disconnected and no-data outlines.
  static const inkSubtle = Color(0xFF64748B);

  /// Primary buttons, selected tab, links, left part of the balance bar.
  static const primary = Color(0xFF155E75);

  /// Selected-tab pill, icon circles, step-number circles.
  static const primarySoft = Color(0xFFCFFAFE);

  /// 1.5 px borders on chips, settings button, secondary buttons and
  /// emphasised cards; small card icons.
  static const outline = Color(0xFF0891B2);

  /// Card borders, nav top border, row dividers.
  static const divider = Color(0xFFA5F3FC);

  /// Empty bar tracks, chart grid lines.
  static const track = Color(0xFFE8F1F6);

  /// Right part of the balance bar.
  static const accentLight = Color(0xFF67E8F9);

  /// Foot-chip dot when connected; disconnected is a hollow [inkSubtle]
  /// ring.
  static const connected = Color(0xFF059669);

  /// Alerts count badge (white text, 2 px white ring).
  static const badge = Color(0xFF991B1B);
}

/// One patient-facing status colour set. Always shown as icon + text +
/// colour, never colour alone.
class StatusPalette {
  const StatusPalette({
    required this.background,
    required this.text,
    required this.icon,
  });

  final Color background;
  final Color text;
  final Color icon;
}

abstract final class StatusColors {
  static const safe = StatusPalette(
    background: Color(0xFFE2F2E8),
    text: Color(0xFF1B5536),
    icon: Color(0xFF2E7D4F),
  );
  static const careful = StatusPalette(
    background: Color(0xFFFFF0D2),
    text: Color(0xFF5E3E00),
    icon: Color(0xFFA86A00),
  );
  static const rest = StatusPalette(
    background: Color(0xFFFBE3DF),
    text: Color(0xFF7F1D12),
    icon: Color(0xFFB42318),
  );

  /// Must never look like [safe] (rule 5).
  static const noData = StatusPalette(
    background: Color(0xFFE9EEF0),
    text: Color(0xFF33444B),
    icon: Color(0xFF55666E),
  );
}

/// How one foot-map dot level is drawn (DESIGN-SPEC §1). Levels differ in
/// hue, lightness and size.
class FootDotStyle {
  const FootDotStyle({
    required this.fill,
    required this.radius,
    required this.legendRadius,
    this.dashed = false,
  });

  final Color fill;

  /// In foot view-box units (120-wide foot).
  final double radius;

  /// Legend dot radius, logical pixels.
  final double legendRadius;

  /// No-data dots have a dashed [AppColors.inkSubtle] outline instead of
  /// the solid [AppColors.inkMuted] one.
  final bool dashed;

  Color get outline => dashed ? AppColors.inkSubtle : AppColors.inkMuted;

  static FootDotStyle lerp(FootDotStyle a, FootDotStyle b, double t) =>
      FootDotStyle(
        fill: Color.lerp(a.fill, b.fill, t)!,
        radius: a.radius + (b.radius - a.radius) * t,
        legendRadius: b.legendRadius,
        dashed: t < 0.5 ? a.dashed : b.dashed,
      );

  @override
  bool operator ==(Object other) =>
      other is FootDotStyle &&
      other.fill == fill &&
      other.radius == radius &&
      other.dashed == dashed;

  @override
  int get hashCode => Object.hash(fill, radius, dashed);
}

/// Radii are view-box units (120-wide foot). 7 / 10 / 12, no data and
/// not recorded 9, trigger ring + 5 (DESIGN-SPEC decision 36, S10b),
/// replacing decision 34's 8 / 11 / 14 (no data 10, ring + 7). MTH1 and
/// MTH5 sit 25.1 and 24.3 units from MTH2–3, so a ring around a high
/// MTH1/MTH5 dot still reaches a low or medium MTH2–3 dot: rings are
/// painted beneath every dot (`foot_map.dart`), so the neighbour is
/// drawn over the ring, not covered by it. No data and not recorded
/// scale with the level dots (10 × 7/8 ≈ 9).
abstract final class FootDotColors {
  static const low = FootDotStyle(
    fill: Color(0xFFBFE2EB),
    radius: 7,
    legendRadius: 5,
  );
  static const medium = FootDotStyle(
    fill: Color(0xFF4FA3BC),
    radius: 10,
    legendRadius: 7,
  );
  static const high = FootDotStyle(
    fill: Color(0xFF155E75),
    radius: 12,
    legendRadius: 9,
  );
  static const noData = FootDotStyle(
    fill: Color(0xFFFFFFFF),
    radius: 9,
    legendRadius: 7,
    dashed: true,
  );

  /// Dot outline width, view-box units; legend outline, logical pixels.
  static const outlineWidth = 2.0;
  static const legendOutlineWidth = 1.5;

  /// The pulse ring of a site with an active pressure alert (DESIGN-SPEC
  /// §12.2; S14: no longer every "high" dot).
  static const pulseRing = Color(0xFFC2410C);
  static const pulseRingWidth = 2.5;

  /// A zone whose level was not recorded (an alert stored before S6B kept
  /// only the zone that triggered): a plain outline circle, no fill, no
  /// dashes. Not the no-data style, which means "disconnected".
  static const notRecorded = FootDotStyle(
    fill: Color(0x00FFFFFF),
    radius: 9,
    legendRadius: 7,
  );

  /// The ring around the zone of a pressure alert: the one that triggered
  /// (alert detail) or the one alerting now (Home, My feet; S14). Red is
  /// used for nothing else on a pressure map (DESIGN-SPEC §7.3: 3 px at radius + 5, view-box units, decision 36), painted
  /// beneath every dot.
  static const triggerRing = Color(0xFFC2410C);
  static const triggerRingWidth = 3.0;
  static const triggerRingExtra = 5.0;
}

/// Temperature sites (DESIGN-SPEC §7.3 alert detail, §8.2 Temperature
/// map), view-box units. Warmer sites use the Rest-your-feet colours.
/// Radius 8 and ring 12 (S8D-2), kept at 6 sites (S11): MTH2–3 is 24.2
/// units from MTH5 and 25.1 from MTH1, and a ring of 14 (outer edge 15.5)
/// next to a dot of 10 (outer edge 11) would overlap; 12 + 1.5 + 8 + 1 =
/// 22.5 keeps a gap.
abstract final class TempSiteColors {
  static const radius = 8.0;
  static const strokeWidth = 2.0;
  static const ringRadius = 12.0;
  static const ringWidth = 3.0;
  static final warmFill = StatusColors.rest.background;
  static final warmStroke = StatusColors.rest.icon;
  static const otherFill = AppColors.surface;
  static const otherStroke = AppColors.inkMuted;

  /// "ยังวัดไม่ได้" (no two-foot reading): the No-data dot's dashed
  /// `inkSubtle` stroke.
  static const unreadableStroke = AppColors.inkSubtle;

  /// Legend dot dashes, logical pixels.
  static const legendDash = [3.0, 2.0];
}

/// "ความต่างของความอุ่นวันนี้" chart (DESIGN-SPEC §1, §8.2). Widths and
/// dashes in logical pixels.
abstract final class TempChartColors {
  static final band = StatusColors.rest.background;
  static final bandLabel = StatusColors.rest.text;
  static final threshold = StatusColors.rest.icon;
  static const thresholdWidth = 1.5;
  static const thresholdDash = [5.0, 4.0];
  static const grid = AppColors.track;
  static const baseline = AppColors.divider;
  static const axisLabel = AppColors.inkMuted;

  /// The one line: the largest |ΔT| of the 6 sites (S8D-2).
  static const line = AppColors.primary;
  static const lineWidth = 3.5;

  /// Last-reading dot: radius 5.5 with a 2 px white ring; red while its
  /// ΔT is above the threshold.
  static const lastDot = AppColors.primary;
  static final lastDotAlert = StatusColors.rest.icon;
  static const lastDotRadius = 5.5;
  static const lastDotRing = 2.0;

  /// Connection gap: dashed vertical line and its label.
  static const gap = AppColors.inkMuted;
  static const gapWidth = 1.5;
  static const gapDash = [3.0, 4.0];
  static final gapLabel = StatusColors.noData.text;

  /// The end label (the last point's site name).
  static const endLabel = AppColors.inkMuted;

  /// Behind the gap and end labels, over any line they cross (85 %
  /// white).
  static const gapLabelBackdrop = Color(0xD9FFFFFF);
  static const gapLabelBackdropRadius = 4.0;
}

/// Daily foot check camera screen (DESIGN-SPEC §1).
abstract final class CameraColors {
  static const background = Color(0xFF0F1D22);
  static const viewfinder = Color(0xFF22353B);
  static const guide = Color(0xFF7FD3E3);
  static const text2 = Color(0xFFC9DCE1);
  static const chipText = Color(0xFFE3F1F4);
  static const slotDone = Color(0xFF33505A);
  static const slotTodo = Color(0xFF4A6670);
}
