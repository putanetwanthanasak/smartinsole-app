import '../ble/packets.dart';
import '../config/thresholds.dart';
import '../device/foot_sample.dart';
import '../storage/baseline_repository.dart';
import 'baseline_window.dart';
import 'fsr_validity.dart';
import 'preprocess.dart';

export 'baseline_window.dart' show BaselineFailure;

/// Records one quiet-standing baseline per foot (S9; rule S13,
/// `shared/model_preprocess_v2.json`): [PreprocessSpec.baselineSeconds] ×
/// 50 Hz samples per foot from the 50 Hz path (`DeviceManager.batches`),
/// then the training fallback rule over all of them.
///
/// The rule is [FootBaselineWindow]'s, the same function capture trial 00
/// goes through: samples that are calibrating, moving (walking gate, only
/// on a foot whose IMU works) or not loaded above `steps.contactKpa` are
/// left out, invalid FSR values are left out of their channel, and a foot
/// with fewer than `baselineMinRows` samples kept is `tooFewRows`. Nothing
/// is saved on a failure; the researcher records again.
class BaselineRecorder {
  BaselineRecorder({
    required this.spec,
    required this.thresholds,
    required this.validity,
    required this.insoleIds,
  }) : _feet = {
         for (final side in FootSide.values)
           side: FootBaselineWindow.of(side, spec, thresholds, validity),
       };

  final PreprocessSpec spec;
  final Thresholds thresholds;
  final ValiditySpec validity;

  /// Each foot's insole (calibration `device_id`), checked at start: the
  /// baseline is stored under it.
  final Map<FootSide, String> insoleIds;

  final Map<FootSide, FootBaselineWindow> _feet;
  BaselineFailure? _failure;
  FootSide? _failedSide;
  bool _ended = false;

  BaselineFailure? get failure => _failure;

  /// The foot that failed, or null when the failure is not one foot's.
  FootSide? get failedSide => _failedSide;

  double progress(FootSide side) => _feet[side]!.progress;

  /// Rows each foot kept (after the recording is decided).
  int keptRows(FootSide side) => _feet[side]!.keptRows;

  /// Both feet recorded and accepted.
  bool get done => _ended && _failure == null;

  void fail(BaselineFailure why, [FootSide? side]) {
    if (_failure != null || _ended) return;
    _failure = why;
    _failedSide = side;
  }

  void add(FootBatch b) {
    if (_failure != null || _ended) return;
    final f = _feet[b.side]!;
    for (var i = 0; i < b.samples.length && !f.full; i++) {
      final s = b.samples[i];
      final why = f.add(
        BaselineRow(
          unixMs: s.unixMs,
          session: b.session,
          missingBefore: i == 0 ? b.missingBefore : 0,
          calibrating: b.calibrating,
          valid: true,
          saturated: b.saturated,
          fsrAdc: s.fsrAdc,
          fsrKpa: s.fsrKpa,
          accelG: s.accelG,
          gyroDps: s.gyroDps,
        ),
      );
      if (why != null) return fail(why, b.side);
    }
    if (_feet.values.every((f) => f.full)) {
      for (final MapEntry(key: side, value: f) in _feet.entries) {
        final why = f.end();
        if (why != null) {
          fail(why, side);
          break;
        }
      }
      _ended = true;
    }
  }

  /// Both feet's baselines, once [done].
  List<FootBaseline>? result(int recordedAtMs) {
    if (!done) return null;
    return [
      for (final side in FootSide.values)
        FootBaseline(
          side: side,
          insoleId: insoleIds[side]!,
          recordedAtMs: recordedAtMs,
          sampleCount: _feet[side]!.keptRows,
          values: _feet[side]!.values!,
        ),
    ];
  }
}
