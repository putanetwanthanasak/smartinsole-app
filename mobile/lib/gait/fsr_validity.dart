import '../ble/packets.dart';
import '../device/model_channels.dart' show modelFsrCount;
import 'preprocess.dart' show medianOf;

/// Why one FSR sample is not used (S13, `shared/model_input_v4.json`
/// "validity"). The first four reproduce the clean_v1 QC blanking that
/// ML-2 trained on (matched cell for cell on the dev data, report 051);
/// [deadChannel] is per window and stands in for clean_v2's whole-trial
/// masks, which cannot be reproduced live. The names are the shared ids of
/// `tools/model/app_s13.py` and `shared/test_vectors/fsr_validity/`.
enum FsrInvalid {
  ceiling,
  saturatedKpa,
  nearFault,
  excursion,
  deadChannel,

  /// The channel has no baseline value (every trial-00 or recording sample
  /// was invalid): masked in every window, as training's empty baseline.
  noBaseline,
}

/// The validity rules' parameters, from `model_input_v4.json` "validity";
/// `loadThreshold` names `steps.contactKpa`, resolved here.
class ValiditySpec {
  const ValiditySpec({
    required this.ceilingAdc,
    required this.ceilingRestored,
    required this.extremeKpa,
    required this.extremeChannels,
    required this.nearFaultSamples,
    required this.excursionKpa,
    required this.excursionRatio,
    required this.excursionNeighbours,
    required this.excursionMaxSamples,
    required this.deadChannelAdc,
    required this.lookaheadSamples,
    required this.maxMaskedFsrPerFoot,
    required this.loadKpa,
  });

  factory ValiditySpec.parse(
    Map<String, dynamic> m, {
    required double contactKpa,
  }) {
    if (m['loadThreshold'] != 'steps.contactKpa') {
      throw FormatException(
        'model_input_v4.json validity.loadThreshold is ${m['loadThreshold']}, '
        'the app reads steps.contactKpa',
      );
    }
    List<int?> ceil(Object? l) => [
      for (final v in l! as List) v == null ? null : (v as num).toInt(),
    ];
    Set<int> ints(Object? l) => {
      for (final v in l! as List) (v as num).toInt(),
    };
    final c = m['ceilingAdc'] as Map<String, dynamic>;
    final e = m['extremeChannels'] as Map<String, dynamic>;
    int i(String k) => (m[k] as num).toInt();
    double d(String k) => (m[k] as num).toDouble();
    final spec = ValiditySpec(
      ceilingAdc: {FootSide.left: ceil(c['L']), FootSide.right: ceil(c['R'])},
      ceilingRestored: ints(m['ceilingRestored']),
      extremeKpa: d('extremeKpa'),
      extremeChannels: {
        FootSide.left: ints(e['L']),
        FootSide.right: ints(e['R']),
      },
      nearFaultSamples: i('nearFaultSamples'),
      excursionKpa: d('excursionKpa'),
      excursionRatio: d('excursionRatio'),
      excursionNeighbours: i('excursionNeighbours'),
      excursionMaxSamples: i('excursionMaxSamples'),
      deadChannelAdc: i('deadChannelAdc'),
      lookaheadSamples: i('lookaheadSamples'),
      maxMaskedFsrPerFoot: i('maxMaskedFsrPerFoot'),
      loadKpa: contactKpa,
    );
    for (final side in FootSide.values) {
      if (spec.ceilingAdc[side]!.length != modelFsrCount) {
        throw FormatException(
          'model_input_v4.json validity.ceilingAdc has '
          '${spec.ceilingAdc[side]!.length} channels, not $modelFsrCount',
        );
      }
    }
    // Every look-around a rule needs must fit in the look-ahead the window
    // builder keeps on each side of the window.
    if (spec.lookaheadSamples < spec.nearFaultSamples ||
        spec.lookaheadSamples <
            spec.excursionNeighbours + spec.excursionMaxSamples - 1) {
      throw const FormatException(
        'model_input_v4.json validity.lookaheadSamples is shorter than the '
        'rules look',
      );
    }
    return spec;
  }

  /// Per channel, the ADC at or above which a sample is at the ceiling
  /// (null: no ceiling rule on that channel).
  final Map<FootSide, List<int?>> ceilingAdc;

  /// Channels whose ceiling samples are data (clean_v2 restored them), but
  /// never part of an excursion.
  final Set<int> ceilingRestored;
  final double extremeKpa;
  final Map<FootSide, Set<int>> extremeChannels;
  final int nearFaultSamples;
  final double excursionKpa;
  final double excursionRatio;
  final int excursionNeighbours;
  final int excursionMaxSamples;
  final int deadChannelAdc;

  /// Samples kept before and after a model window, so every rule sees what
  /// it would see over a whole trial.
  final int lookaheadSamples;
  final int maxMaskedFsrPerFoot;

  /// `steps.contactKpa`: a foot is loaded while the median of its summed
  /// valid kPa over the window is above this (the dead-channel rule), and
  /// touched while any sample's is (the run trigger, user decision
  /// 2026-12-10).
  final double loadKpa;
}

/// Gap-free run id per sample: a new run at a new streaming session or
/// after lost packets (the QC's "continuous signal").
List<int> gapFreeRuns(List<int> sessions, List<int> missingBefore) {
  final out = <int>[];
  var run = 0;
  for (var i = 0; i < sessions.length; i++) {
    if (i > 0 && (sessions[i] != sessions[i - 1] || missingBefore[i] > 0)) {
      run++;
    }
    out.add(run);
  }
  return out;
}

/// Per sample and FSR channel: why it is invalid, or null. One foot's
/// samples in time order (one trial, or the window builder's buffer).
/// `tools/model/app_s13.py qc_flags`, rule for rule.
List<List<FsrInvalid?>> fsrFlags(
  FootSide side, {
  required List<List<int>> adc,
  required List<List<double>> kpa,
  required List<bool> saturated,
  required List<int> run,
  required ValiditySpec p,
}) {
  final n = kpa.length;
  final out = [
    for (var i = 0; i < n; i++) List<FsrInvalid?>.filled(modelFsrCount, null),
  ];
  final restored = [
    for (var i = 0; i < n; i++) List<bool>.filled(modelFsrCount, false),
  ];
  final ceil = p.ceilingAdc[side]!;
  final ext = p.extremeChannels[side]!;
  for (var i = 0; i < n; i++) {
    for (var k = 0; k < modelFsrCount; k++) {
      final c = ceil[k];
      if (c != null && adc[i][k] >= c) {
        if (p.ceilingRestored.contains(k)) {
          restored[i][k] = true;
        } else {
          out[i][k] = FsrInvalid.ceiling;
          continue;
        }
      }
      if (ext.contains(k) && saturated[i] && kpa[i][k] >= p.extremeKpa) {
        out[i][k] = FsrInvalid.saturatedKpa;
      }
    }
  }
  final w = p.nearFaultSamples;
  for (var k = 0; k < modelFsrCount; k++) {
    final seeds = [
      for (var i = 0; i < n; i++)
        if (out[i][k] == FsrInvalid.ceiling ||
            out[i][k] == FsrInvalid.saturatedKpa)
          i,
    ];
    for (final i in seeds) {
      final from = i - w < 0 ? 0 : i - w;
      final to = i + w + 1 > n ? n : i + w + 1;
      for (var j = from; j < to; j++) {
        if (out[j][k] == null &&
            run[j] == run[i] &&
            kpa[j][k] >= p.extremeKpa) {
          out[j][k] = FsrInvalid.nearFault;
        }
      }
    }
  }
  final nb = p.excursionNeighbours;
  for (var k = 0; k < modelFsrCount; k++) {
    for (var i = 0; i < n; i++) {
      for (var width = 1; width <= p.excursionMaxSamples; width++) {
        final j = i + width - 1;
        final lo = i - nb, hi = j + nb;
        if (lo < 0 || hi >= n) continue;
        var sameRun = true;
        for (var t = lo; t <= hi; t++) {
          if (run[t] != run[i]) sameRun = false;
        }
        if (!sameRun) continue;
        var flagged = false, anyRestored = false;
        for (var t = i; t <= j; t++) {
          if (saturated[t]) flagged = true;
          if (restored[t][k]) anyRestored = true;
        }
        if (!flagged || anyRestored) continue;
        var ref = double.negativeInfinity;
        for (var t = lo; t <= hi; t++) {
          if (t >= i && t <= j) continue;
          if (kpa[t][k] > ref) ref = kpa[t][k];
        }
        var spike = true;
        for (var t = i; t <= j; t++) {
          final v = kpa[t][k];
          if (!(v >= ref + p.excursionKpa && v >= p.excursionRatio * ref)) {
            spike = false;
          }
        }
        if (!spike) continue;
        for (var t = i; t <= j; t++) {
          out[t][k] ??= FsrInvalid.excursion;
        }
      }
    }
  }
  return out;
}

/// The summed kPa of a sample's valid FSR channels.
double validLoad(List<double> kpa, List<FsrInvalid?> flags) {
  var sum = 0.0;
  for (var k = 0; k < kpa.length; k++) {
    if (flags[k] == null) sum += kpa[k];
  }
  return sum;
}

/// One foot's masks for one model window.
class FootWindowMask {
  const FootWindowMask({
    required this.why,
    required this.loaded,
    required this.touched,
  });

  /// Per FSR channel: why it is masked for the window, or null (valid).
  final List<FsrInvalid?> why;

  /// The median over the window of the foot's summed valid kPa is above
  /// [ValiditySpec.loadKpa] (the dead-channel rule's condition).
  final bool loaded;

  /// At least one sample's summed valid kPa is above
  /// [ValiditySpec.loadKpa]: the foot is on the insole in this window (the
  /// run trigger; the median skipped 5 % of the dev walking windows).
  final bool touched;

  List<bool> get masked => [for (final w in why) w != null];

  int get count => why.where((w) => w != null).length;
}

/// The masks of the window made of this foot's samples at [idx] (its
/// paired rows), with [flags] computed over samples reaching
/// [ValiditySpec.lookaheadSamples] beyond the window: a channel is masked
/// if any of its samples is invalid, or if its ADC reads
/// [ValiditySpec.deadChannelAdc] in every row while the foot is loaded.
/// [noBaseline] channels (no baseline value: every trial-00 sample was
/// invalid) are masked in every window, as training's NaN baseline did.
/// `tools/model/app_s13.py window_mask`.
FootWindowMask footWindowMask({
  required List<List<int>> adc,
  required List<List<double>> kpa,
  required List<List<FsrInvalid?>> flags,
  required List<int> idx,
  required ValiditySpec p,
  Set<int> noBaseline = const {},
}) {
  final loads = [for (final t in idx) validLoad(kpa[t], flags[t])];
  final loaded = medianOf(loads) > p.loadKpa;
  final touched = loads.any((l) => l > p.loadKpa);
  final why = List<FsrInvalid?>.filled(modelFsrCount, null);
  for (var k = 0; k < modelFsrCount; k++) {
    if (noBaseline.contains(k)) {
      why[k] = FsrInvalid.noBaseline;
      continue;
    }
    for (final t in idx) {
      final f = flags[t][k];
      if (f != null) {
        why[k] = f;
        break;
      }
    }
    if (why[k] == null &&
        loaded &&
        idx.every((t) => adc[t][k] == p.deadChannelAdc)) {
      why[k] = FsrInvalid.deadChannel;
    }
  }
  return FootWindowMask(why: why, loaded: loaded, touched: touched);
}
