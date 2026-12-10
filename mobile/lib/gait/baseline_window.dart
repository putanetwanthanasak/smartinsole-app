import '../ble/ble_protocol.dart';
import '../ble/packets.dart';
import '../config/thresholds.dart';
import '../device/model_channels.dart';
import '../rules/walking_gate.dart';
import 'fsr_validity.dart';
import 'preprocess.dart';

/// Why a quiet-standing baseline was not made. The names are the shared
/// failure ids (`tools/model/app_s13.py`,
/// `shared/test_vectors/fsr_validity/`).
enum BaselineFailure {
  /// The insole does not give the 12 model channels (not 6 FSR).
  wrongInsole,

  /// Fewer than `baselineMinRows` samples were kept: the person was not
  /// standing on that insole, moved, or the recording was too short.
  tooFewRows,

  /// A foot stopped streaming (the Researcher screen's read-time check;
  /// never from [FootBaselineWindow]).
  stopped,
}

/// One sample as the baseline rule sees it, from the 50 Hz path
/// (`BaselineRecorder`) or from a capture trial's CSV row
/// (`lib/capture/trial_baseline.dart`).
class BaselineRow {
  const BaselineRow({
    required this.unixMs,
    required this.session,
    required this.missingBefore,
    required this.calibrating,
    required this.valid,
    required this.saturated,
    required this.fsrAdc,
    required this.fsrKpa,
    required this.accelG,
    required this.gyroDps,
  });

  final double unixMs;

  /// Streaming session (`conn_session`).
  final int session;

  /// Packets lost just before this sample's packet (on the packet's first
  /// sample only).
  final int missingBefore;
  final bool calibrating;

  /// False inside a segment the researcher marked invalid.
  final bool valid;

  /// The packet's saturated flag.
  final bool saturated;
  final List<int> fsrAdc;
  final List<double> fsrKpa;
  final List<double> accelG;
  final List<double> gyroDps;
}

/// The one baseline function (S13, `model_preprocess_v2.json`) for one
/// foot: the Researcher recording and capture trial 00 both feed it. It is
/// the rule ML-2 trained with (`tools/model/baseline_v2.py fallback_foot`;
/// port `tools/model/app_s13.py foot_baseline`, matched on
/// `shared/test_vectors/fsr_validity/` and on the dev sessions, report
/// 051).
///
/// Every row is taken; the decision is made at [end], over the whole
/// recording. FSR validity ([fsrFlags]) is computed over all rows. The IMU
/// works if any row has a non-zero accel; only then does the walking gate
/// run (on rows whose 6 axes are not all zero). A row is kept unless it is
/// marked invalid or calibrating; on a working IMU, unless its axes are all
/// zero or the gate is on; and unless its summed valid kPa is at or below
/// `steps.contactKpa`. With at least `baselineMinRows` kept rows each
/// channel's value is the median of its kept valid values (null if none).
class FootBaselineWindow {
  FootBaselineWindow({
    required this.side,
    required this.samples,
    required this.minRows,
    required this.walkingWindowMs,
    required this.walkingAccelG,
    required this.validity,
  });

  /// [PreprocessSpec.baselineSeconds] at 50 Hz, with this app's thresholds.
  FootBaselineWindow.of(
    FootSide side,
    PreprocessSpec spec,
    Thresholds thresholds,
    ValiditySpec validity,
  ) : this(
        side: side,
        samples: windowSamples(spec),
        minRows: spec.baselineMinRows,
        walkingWindowMs: thresholds.walkingWindowMs,
        walkingAccelG: thresholds.walkingAccelG,
        validity: validity,
      );

  /// Rows in the live recording: `baselineSeconds` of 20 ms samples.
  static int windowSamples(PreprocessSpec spec) =>
      spec.baselineSeconds *
      Duration.millisecondsPerSecond ~/
      SensorLayout.sampleSpacingMs;

  final FootSide side;

  /// How many rows the live recording takes ([full]).
  final int samples;
  final int minRows;
  final int walkingWindowMs;
  final double walkingAccelG;
  final ValiditySpec validity;

  final _rows = <BaselineRow>[];
  BaselineFailure? _failure;
  List<double?>? _values;
  int _kept = 0;
  bool _ended = false;
  bool _imuWorking = false;

  BaselineFailure? get failure => _failure;

  /// Rows taken so far.
  int get rowCount => _rows.length;

  /// Rows kept by the rule (after [end]).
  int get keptRows => _kept;

  /// Whether the foot's IMU worked (after [end]).
  bool get imuWorking => _imuWorking;

  /// The live recording has its [samples] rows.
  bool get full => _rows.length >= samples;

  /// 0–1 of the live recording filled.
  double get progress => full ? 1 : _rows.length / samples;

  /// Takes one row; returns the failure it caused, if any (only
  /// [BaselineFailure.wrongInsole]). Rows after [end] or a failure are
  /// ignored.
  BaselineFailure? add(BaselineRow r) {
    if (_failure != null || _ended) return null;
    if (r.fsrKpa.length != modelFsrCount || r.fsrAdc.length != modelFsrCount) {
      return _failure = BaselineFailure.wrongInsole;
    }
    _rows.add(r);
    return null;
  }

  /// No more rows will come: decide. Returns the failure, if any.
  BaselineFailure? end() {
    if (_ended) return _failure;
    _ended = true;
    if (_failure != null) return _failure;
    final rows = _rows;
    final flags = fsrFlags(
      side,
      adc: [for (final r in rows) r.fsrAdc],
      kpa: [for (final r in rows) r.fsrKpa],
      saturated: [for (final r in rows) r.saturated],
      run: gapFreeRuns(
        [for (final r in rows) r.session],
        [for (final r in rows) r.missingBefore],
      ),
      p: validity,
    );
    bool zero(BaselineRow r) =>
        r.accelG.every((v) => v == 0) && r.gyroDps.every((v) => v == 0);
    _imuWorking = rows.any((r) => !zero(r) && r.accelG.any((a) => a != 0));
    final gate = WalkingGate(windowMs: walkingWindowMs, accelG: walkingAccelG);
    final kept = <int>[];
    for (var i = 0; i < rows.length; i++) {
      final r = rows[i];
      bool? moving;
      if (_imuWorking && !zero(r)) moving = gate.add(r.unixMs, r.accelG);
      if (!r.valid || r.calibrating) continue;
      if (_imuWorking && (moving == null || moving)) continue;
      if (validLoad(r.fsrKpa, flags[i]) <= validity.loadKpa) continue;
      kept.add(i);
    }
    _kept = kept.length;
    if (kept.length < minRows) return _failure = BaselineFailure.tooFewRows;
    double? med(List<double> v) => v.isEmpty ? null : medianOf(v);
    final axes = rows[kept.first].accelG.length;
    _values = [
      for (var k = 0; k < modelFsrCount; k++)
        med([
          for (final i in kept)
            if (flags[i][k] == null) rows[i].fsrKpa[k],
        ]),
      for (var c = 0; c < axes; c++)
        med([
          for (final i in kept)
            if (!zero(rows[i])) rows[i].accelG[c],
        ]),
      for (var c = 0; c < axes; c++)
        med([
          for (final i in kept)
            if (!zero(rows[i])) rows[i].gyroDps[c],
        ]),
    ];
    return null;
  }

  /// The foot's 12 baseline values (null per channel with no valid value),
  /// once [end] accepted the recording.
  List<double?>? get values => _values;
}
