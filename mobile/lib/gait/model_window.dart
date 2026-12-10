import '../ble/packets.dart';
import '../device/foot_sample.dart';
import '../device/model_channels.dart';
import 'fsr_validity.dart';
import 'model_spec.dart';

/// One model window (S13): the raw rows, each foot's masks, and what the
/// estimator needs to decide whether to run the model on it.
class ModelWindow {
  const ModelWindow({
    required this.rows,
    required this.feet,
    required this.maxMaskedPerFoot,
  });

  /// [ModelInputSpec.windowSamples] raw 24-channel rows (kPa, g, °/s).
  final List<List<double>> rows;

  /// Each foot's masks and load over the window.
  final Map<FootSide, FootWindowMask> feet;

  /// `validity.maxMaskedFsrPerFoot`.
  final int maxMaskedPerFoot;

  /// The 12 FSR validity masks, true valid: the left foot's 6, then the
  /// right's (`model_input_v4.json` `validityChannels`).
  List<bool> get valid => [
    for (final side in FootSide.values)
      for (final w in feet[side]!.why) w == null,
  ];

  /// Both feet on the insoles in the window (the run trigger: each foot's
  /// summed valid kPa above `steps.contactKpa` at least once).
  bool get bothLoaded => feet.values.every((f) => f.touched);

  /// Either foot has more masked FSR than training allowed: training
  /// dropped such windows, so the app shows "not enough sensors" instead
  /// of a guess.
  bool get tooManyMasked => feet.values.any((f) => f.count > maxMaskedPerFoot);
}

class _Sample {
  const _Sample(this.s, this.saturated);

  final FootSample s;
  final bool saturated;
}

/// Model A's input window (DATA-CONTRACT §7.1) from the 50 Hz path (rule
/// 10): each foot's newest samples, paired in time by the same rule as the
/// capture files and the training scripts ([pairFeet]), turned into
/// 24-channel rows ([modelRow]) in `model_input_v4.json` order, with the
/// window's FSR validity masks (S13, [fsrFlags], [footWindowMask]).
///
/// A window is exactly [ModelInputSpec.windowSamples] consecutive rows: a
/// gap between two rows (lost packets, a foot that dropped out, a pairing
/// miss) means no window until enough new rows have come, so the model is
/// never fed data stitched across a hole. The window ends
/// [ValiditySpec.lookaheadSamples] paired rows before the newest one, and
/// each foot keeps at least as many samples before it, so the validity
/// rules see every sample they would see over the whole recording (a
/// window is 0.34 s older than it was before S13).
class ModelWindowBuilder {
  ModelWindowBuilder(this.spec, this.validity);

  final ModelInputSpec spec;
  final ValiditySpec validity;

  final _samples = {for (final side in FootSide.values) side: <_Sample>[]};
  final _session = <FootSide, int>{};

  /// Sample time kept per foot: the window, a stride, and the look-ahead
  /// three times over (after the window, before it, and slack for the two
  /// feet's offset).
  double get _keepMs {
    final ahead = validity.lookaheadSamples * spec.samplePeriodMs;
    return spec.windowMs + spec.strideMs + ahead + ahead + ahead;
  }

  /// Adds one packet of one foot.
  void add(FootBatch b) {
    final buf = _samples[b.side]!;
    // A new connection, or packets lost before this one: the old samples
    // no longer join up with the new ones (a new gap-free run, as the
    // validity rules and training count them).
    if (_session[b.side] != b.session || b.missingBefore > 0) buf.clear();
    _session[b.side] = b.session;
    for (final s in b.samples) {
      buf.add(_Sample(s, b.saturated));
    }
    if (buf.isEmpty) return;
    final keepFrom = buf.last.s.unixMs - _keepMs;
    buf.removeWhere((s) => s.s.unixMs < keepFrom);
  }

  /// Unix ms up to which both feet have samples, or null.
  double? get newestPairedMs {
    final l = _samples[FootSide.left]!;
    final r = _samples[FootSide.right]!;
    if (l.isEmpty || r.isEmpty) return null;
    return l.last.s.unixMs < r.last.s.unixMs
        ? l.last.s.unixMs
        : r.last.s.unixMs;
  }

  /// The newest window with its look-ahead, or null when there are not
  /// that many consecutive rows. [noBaseline]: per foot, the FSR channels
  /// whose baseline is null (masked in every window).
  ModelWindow? latestWindow({Map<FootSide, Set<int>> noBaseline = const {}}) {
    final l = _samples[FootSide.left]!;
    final r = _samples[FootSide.right]!;
    final pairs = pairFeet([for (final x in l) x.s], [for (final x in r) x.s]);
    final n = spec.windowSamples;
    final ahead = validity.lookaheadSamples;
    if (pairs.length < n + ahead) return null;
    final window = pairs.sublist(
      pairs.length - ahead - n,
      pairs.length - ahead,
    );
    // Left is the time base: consecutive rows are one sample period apart,
    // give or take the pairing tolerance.
    final maxStep = spec.samplePeriodMs + pairToleranceMs;
    for (var i = 1; i < window.length; i++) {
      if (window[i].$1.unixMs - window[i - 1].$1.unixMs > maxStep) return null;
    }
    final rows = <List<double>>[];
    for (final (a, b) in window) {
      final row = modelRow(a, b);
      if (row == null) return null;
      rows.add(row);
    }
    final feet = <FootSide, FootWindowMask>{};
    for (final side in FootSide.values) {
      final buf = _samples[side]!;
      final at = Map<FootSample, int>.identity();
      for (var i = 0; i < buf.length; i++) {
        at[buf[i].s] = i;
      }
      final idx = [
        for (final p in window) at[side == FootSide.left ? p.$1 : p.$2]!,
      ];
      feet[side] = footWindowMaskOf(
        side,
        [for (final x in buf) x.s],
        [for (final x in buf) x.saturated],
        idx,
        validity,
        noBaseline: noBaseline[side] ?? const {},
      );
    }
    return ModelWindow(
      rows: rows,
      feet: feet,
      maxMaskedPerFoot: validity.maxMaskedFsrPerFoot,
    );
  }

  /// Drops everything (both feet).
  void clear() {
    for (final buf in _samples.values) {
      buf.clear();
    }
    _session.clear();
  }
}

/// One foot's masks for the window at [idx] of [samples] (one gap-free
/// run, time order, with their packets' [saturated] flags): the validity
/// flags over all of [samples], then [footWindowMask]. The window builder
/// and `tool/s13_dump.dart` (the dev-data check) share it.
FootWindowMask footWindowMaskOf(
  FootSide side,
  List<FootSample> samples,
  List<bool> saturated,
  List<int> idx,
  ValiditySpec p, {
  Set<int> noBaseline = const {},
}) {
  final adc = [for (final s in samples) s.fsrAdc];
  final kpa = [for (final s in samples) s.fsrKpa];
  final flags = fsrFlags(
    side,
    adc: adc,
    kpa: kpa,
    saturated: saturated,
    run: List.filled(samples.length, 0),
    p: p,
  );
  return footWindowMask(
    adc: adc,
    kpa: kpa,
    flags: flags,
    idx: idx,
    p: p,
    noBaseline: noBaseline,
  );
}
