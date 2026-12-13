/// Foot-map dot level of one site (DESIGN-SPEC §1, S14): how much of its
/// foot's load the site carries. Display only. It says where the load is,
/// never whether it is too much: the insoles' kPa is not calibrated, and
/// only the alert rules judge pressure (`PressureLevel` is theirs).
enum ShareLevel {
  low('น้อย'),
  medium('ปานกลาง'),
  high('มากกว่าจุดอื่น');

  const ShareLevel(this.th);
  final String th;
}

/// Each site's share of the summed site peaks, in percent: the formula of
/// `LOAD_CONCENTRATION` (contract §8.2). All 0 for a foot with no load.
List<double> loadShares(List<double> peaksKpa) {
  final sum = peaksKpa.fold<double>(0, (a, k) => a + k);
  // Multiplied first, so 40 of 100 is exactly 40 %.
  return [for (final k in peaksKpa) sum <= 0 ? 0 : k * 100 / sum];
}

/// The colour stops, in percent of the foot's load: medium from
/// [shareMediumPct], high above [shareHighPct]. Chosen from the study's
/// standing and walking recordings (report 052). Display constants, not
/// clinical thresholds and read by no rule, so they are not in
/// `thresholds.json`, which the frozen ML-2 config also hashes.
const shareMediumPct = 20.0;
const shareHighPct = 40.0;

ShareLevel shareLevel(double pct) {
  if (pct > shareHighPct) return ShareLevel.high;
  if (pct >= shareMediumPct) return ShareLevel.medium;
  return ShareLevel.low;
}
