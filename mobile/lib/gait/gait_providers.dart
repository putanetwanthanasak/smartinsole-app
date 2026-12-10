import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../ble/packets.dart';
import '../config/thresholds.dart';
import '../device/device_providers.dart';
import '../device/model_channels.dart';
import '../rules/alert_providers.dart';
import '../storage/baseline_repository.dart';
import '../storage/storage_providers.dart';
import '../ui/clock.dart';
import 'demo_model_runner.dart';
import 'fsr_validity.dart';
import 'gait_estimator.dart';
import 'model_classifier.dart';
import 'model_spec.dart';
import 'preprocess.dart';
import 'step_counter.dart';
import 'tflite_classifier.dart';

/// `--dart-define=GAIT_MODEL=dummy` (the untrained dummy in
/// `assets/models_dummy/`) or `demo-toe` ([DemoModelRunner]); both are
/// ignored in release builds, which read only `assets/models/`.
const _gaitModelDefine = String.fromEnvironment('GAIT_MODEL');

/// Which model the app loads: a debug choice from [_gaitModelDefine], or
/// the release slot. Tests override it.
final gaitModelChoiceProvider = Provider<GaitModelChoice>(
  (ref) => gaitModelChoiceFor(_gaitModelDefine, releaseBuild: kReleaseMode),
);

enum GaitModelChoice { slot, dummy, demoToe }

GaitModelChoice gaitModelChoiceFor(
  String define, {
  required bool releaseBuild,
}) {
  if (releaseBuild || define.isEmpty) return GaitModelChoice.slot;
  return switch (define) {
    'dummy' => GaitModelChoice.dummy,
    'demo-toe' => GaitModelChoice.demoToe,
    _ => throw ArgumentError('unknown GAIT_MODEL "$define"'),
  };
}

/// Starts the real runner; tests override it (no LiteRT on the host).
final modelRunnerFactoryProvider = Provider<ModelRunnerFactory>(
  (ref) => TfliteModelRunner.start,
);

/// The model slot, loaded once.
final modelSlotProvider = FutureProvider<ModelSlot>((ref) async {
  final spec = ref.watch(modelInputSpecProvider);
  final slot = switch (ref.watch(gaitModelChoiceProvider)) {
    GaitModelChoice.demoToe => ModelReady(
      'demo-toe',
      ModelClassifier(
        runner: const DemoModelRunner(),
        normalization: demoNormalization(spec),
      ),
    ),
    final choice => await loadModelSlot(
      bundle: rootBundle,
      dir: choice == GaitModelChoice.dummy ? dummyModelDir : releaseModelDir,
      spec: spec,
      startRunner: ref.watch(modelRunnerFactoryProvider),
    ),
  };
  ref.onDispose(() {
    if (slot is ModelReady) slot.classifier.close();
  });
  return slot;
});

/// `check.json` run through the loaded model once (BLE debug screen's
/// "Gait model"); null when there is no model or no check file.
final modelCheckProvider = FutureProvider<ModelCheck?>((ref) async {
  final slot = await ref.watch(modelSlotProvider.future);
  if (slot is! ModelReady) return null;
  return runModelCheck(
    bundle: rootBundle,
    dir: slot.dir,
    classifier: slot.classifier,
  );
});

/// Every stored quiet-standing baseline (S9) for the current model
/// channels, kept current. A baseline recorded by a v1.6 build (14 values,
/// 8 FSR) is left out: it counts as none, so Model A is not used and
/// Researcher asks for a new recording, which replaces it (same foot and
/// insole). Its row is never deleted (S11).
/// The FSR validity rules (S13, `model_input_v4.json` "validity") with
/// this app's `steps.contactKpa`.
final validitySpecProvider = Provider<ValiditySpec>(
  (ref) => ValiditySpec.parse(
    ref.watch(modelInputSpecProvider).validity!,
    contactKpa: ref.watch(thresholdsProvider).stepContactKpa,
  ),
);

final storedBaselinesProvider = StreamProvider<List<FootBaseline>>(
  (ref) =>
      ref.watch(baselineRepositoryProvider).watchAll().map(currentBaselines),
);

/// [all] without the baselines whose length is not [modelChannelsPerFoot].
List<FootBaseline> currentBaselines(List<FootBaseline> all) => [
  for (final b in all)
    if (b.values.length == modelChannelsPerFoot) b,
];

/// The one gait estimator, alive for the whole app (kept by
/// `StorageHost`).
final gaitEstimatorProvider = Provider<GaitEstimator>((ref) {
  final estimator = GaitEstimator(
    manager: ref.watch(deviceManagerProvider),
    engine: ref.watch(alertEngineProvider),
    thresholds: ref.watch(thresholdsProvider),
    spec: ref.watch(modelInputSpecProvider),
    validity: ref.watch(validitySpecProvider),
  )..start();
  ref.listen(
    modelSlotProvider,
    (_, next) => estimator.slot = next.value,
    fireImmediately: true,
  );
  // Preprocessing (S9): the connected insoles' baselines, looked up at
  // each stride, so a newly recorded baseline or a swapped insole counts
  // at once.
  var stored = const <FootBaseline>[];
  ref.listen(
    storedBaselinesProvider,
    (_, next) => stored = next.value ?? stored,
    fireImmediately: true,
  );
  String? insoleId(FootSide side) =>
      ref.read(insoleDataSourceProvider(side)).calibration?.deviceId;
  estimator.baselineNow = () => modelBaselineOf(
    stored,
    leftId: insoleId(FootSide.left),
    rightId: insoleId(FootSide.right),
  );
  // The alert engine's gait-note hook (contract §8.3.1).
  final hook = ref.watch(gaitEstimateHookProvider);
  final source = estimator.modelEstimateFor;
  hook.source = source;
  ref.onDispose(() {
    estimator.stop();
    if (hook.source == source) hook.source = null;
  });
  return estimator;
});

/// Today's steps, stored in `daily_summary.steps` (kept by `StorageHost`).
final stepCounterProvider = Provider<StepCounter>((ref) {
  final counter = StepCounter(
    steps: ref.watch(alertEngineProvider).steps,
    summaries: ref.watch(dailySummaryRepositoryProvider),
    dates: ref.watch(localDatesProvider),
    now: ref.watch(clockProvider),
  )..start();
  ref.onDispose(counter.stop);
  return counter;
});
