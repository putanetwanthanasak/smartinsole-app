# Backlog

Deferred work, with enough context to act on each item without re-deriving it.
Ordered roughly by what blocks what. Items marked **(assistant-flagged)** were
raised by Claude during earlier passes rather than requested by the user —
worth knowing which is which when prioritizing.

**S10 sort (2026-11-02, report 041).** Before the study (12 Nov) only
what a volunteer sees or hears, or what affects capture, alerts or the
study day, is done. Every open item's header says where it goes:
"SR" (checked with the real boards 8–11 Nov; the list is in
`docs/SESSIONS.md` SR checklist), "user action", or "after study" (the
study phone's build is frozen 12–30 Nov; these wait until December).

---

## 1. Gait screen pass — IMPLEMENTED

**Done.** See `docs/reports/003-gait-pai.md` for the full pass report,
including where this entry's own reasoning turned out to be slightly
wrong once in the code (flagged inline below rather than silently fixed).
The rest of this entry is kept as the historical record of the decision.

The gait screen used to show nothing real: the classification card's
"87% confidence" and "status 2/5" are literal template text, the 8-stride bar
chart array has no data source, and the CoP trajectory is a fixed decorative
SVG path. There is no gait classifier and none is in scope for this pass.

**The decision (previously recorded here as open — it was not; the user had
simply not sent it yet):** rolling-window relabel, option (a), built as a
real metric, not a placeholder.

**Why this is the right call, not just the available one** — this is the
part that makes the choice non-obvious, so it's recorded rather than just the
conclusion: PAI (Peak Asymmetry Index) is a metric the Data Contract already
specifies, and it was designed specifically to avoid needing stride
segmentation. With six discrete sensors per foot rather than a full pressure
mat, absolute peak pressure under-reads badly (see item 4 below) — but the
left-vs-right *ratio* stays meaningful even when both sides under-read
together. PAI = `|L-R| / ((L+R)/2) × 100` needs only a peak per foot per
window. So this is not a stand-in awaiting IMU work — it is the metric. When
stride segmentation eventually lands, the window definition changes from "2 s
wall-clock" to "1 stride" and the metric formula survives unchanged.

**Correction found while implementing, then corrected again:** this
paragraph originally said the per-window peak was something "`DeviceManager`
already computes per side" — it wasn't, and the first implementation pass
(`docs/reports/003-gait-pai.md`) built the window accumulation in `gait.ts`
by folding `DeviceManager`'s throttled 10 Hz `onSnapshot` stream. That was
itself a bug, caught in review, not a stopping point: `onSnapshot` is
throttled to 10 Hz, so a 2 s window only ever saw 20 of the 100 samples the
source actually produced at 50 Hz — a peak taken from 20% of the data
under-reads exactly the kind of fast-rising-and-falling signal (plantar
pressure at heel strike) most likely to have its true peak in the discarded
80%. Fixed in `docs/reports/004-*.md`: `DeviceManager` now exposes a second,
**unthrottled** subscription, `onRawSample`, alongside the unchanged 10 Hz
`onSnapshot` — `gait.ts` accumulates its window from the raw stream and
still renders at 10 Hz off snapshots. Measurement rate and render rate are
now two different subscriptions, not one conflated stream.

**This raw path is not just for PAI.** Data Contract v1.1 §7.1 fixes Model
A's input shape at `[1, 100, 24]` — 100 timesteps, which at the contract's
50 Hz sample rate is exactly the full-rate stream, not the UI's 10 Hz. Once
that model (or a raw data-collection export) exists, both need
`DeviceManager.onRawSample`, not `onSnapshot` — feeding either from the
throttled path would silently produce wrong model input with no obvious
symptom until accuracy quietly under-performs training. Recorded here so
whoever builds either of those starts from `onRawSample`, not from copying
`gait.ts`'s or `home.ts`'s existing `onSnapshot` usage.

**Now recorded in Data Contract v1.1 §8.2–8.3** (`docs/DATA-CONTRACT.md`,
filled in after this entry was first written): PAI watch threshold is
**15%** (`"asymmetry": { "peakPct": 15, ... }`). That is the team's agreed
figure, not a value validated against measurement — same caveat as item 4
below applies here too; treat it as a starting point, not a settled number.
The contract's alert rule
for it, `ASYMMETRY_PEAK`, additionally requires PAI > 15% to hold for "≥ 20
ก้าว" (≥20 steps) before firing — the same rolling-window substitution this
whole item is built around applies there too: there is no step count yet,
so the alert-firing condition (not the on-screen metric label, which stays
under the hard constraint below) will need its own window-based stand-in
when `AlertStore` gains an `ASYMMETRY_PEAK` rule (currently unimplemented —
see item 9).

**Requirements (not suggestions):**
- Surface the computed PAI number on screen, not just the bars — it is a
  contract metric, not a decorative chart.
- The PAI watch threshold (15%, per above) goes in `constants.ts`, named,
  not inlined — follow the pattern of `PRESSURE_WATCH_KPA` /
  `PRESSURE_ALERT_KPA`. Same caveat as item 11: the contract wants this in
  `thresholds.json` eventually, not hardcoded — match whatever that item
  lands on, don't solve it independently here.
- PAI is computed only when both feet are usable (`isUsable(left) &&
  isUsable(right)`, same guard as `DeviceManager.deltaForefootC`). One-footed
  asymmetry is not a degraded reading, it's meaningless — same no-data state
  as everywhere else this rule applies (see "The safety rule" in
  `CLAUDE.md`).
- **HARD CONSTRAINT: the words "stride" / "ก้าว" must not appear anywhere in
  that section** — heading, axis label, legend, tooltip, or any other label.
  Grep both terms before reporting the pass done.
- Structure the window definition (currently "2 s wall-clock") as a single
  named constant/comment such that swapping it for "1 stride" once
  segmentation exists is a one-line change — comment it as such at the
  declaration site.
- The other three sections on the screen — the classification card, the CoP
  trajectory, and the 7-day sparkline — become explicit unavailable states,
  visually consistent with the unavailable-foot treatment already used on
  Home. Delete the "87%" and the "2/5" outright, don't replace them with a
  different fake number. Remove the decorative CoP path entirely — a fake
  trace next to an "unavailable" caption is worse than an empty box.

This is ready to implement — no further decision is pending.

---

## 2. Redundant encoding on the two bilateral charts — needs usability validation **(assistant-flagged)** — after study (S10 sort)

The gait symmetry bar chart and the 24h temperature chart both distinguish
left vs. right by colour alone (`--brand-primary` green vs. `--brand-accent`
purple). Analysis during the `--brand-accent` fix concluded **colour alone is
not sufficient for this app's audience** — this reasoning is non-obvious and
would be expensive to redo, so it's preserved here rather than just the
conclusion:

- The accent colour (`#7E22CE`) was chosen by simulating CIEDE2000 distance
  under protanopia, deuteranopia, *and* tritanopia against the left-foot
  green, not just picking "a different-looking colour." Tritanopia
  (blue-yellow deficiency) was weighted deliberately: it's commonly an
  **acquired** condition in diabetic patients specifically (this app's stated
  population), not just a rare congenital case to token-check.
- Even with a colour pair that survives all three deficiency simulations,
  colour-only encoding is fragile at the actual rendered size — the gait bars
  are ~9px wide with a 3px gap, well below the visual angle where hue
  discrimination is reliable, and diabetic retinopathy independently reduces
  contrast sensitivity in exactly this population.
- Proposed redundant encoding (not implemented, scoped out of every pass so
  far on explicit instruction): a pattern-fill or texture difference between
  the two bar/line series, or persistent inline "L"/"R" labels at the data
  rather than only in the legend.

This needs actual usability validation before implementation, not another
round of colour-theory analysis — tag it as such when picked up.

---

## 3. Font subsetting before Capacitor — after study (S10 sort)

`dist/` is currently ~1.6 MB; 98 of its 101 files are font files. The
`@fontsource/*` packages ship every Unicode subset (Latin, Latin-ext, Greek,
Cyrillic, Vietnamese, Thai) in multiple formats. The browser only fetches the
subsets it actually needs, so this is invisible in normal web use — but a
Capacitor build bundles the entire `dist/` into the APK regardless of what a
given device would fetch. Needs trimming to the subsets actually used
(Latin + Thai, essentially) before the Android phase.

---

## 4. `PRESSURE_WATCH_KPA = 75` / `PRESSURE_ALERT_KPA = 200` are provisional — still open — SR (S10 sort; `docs/SESSIONS.md` SR checklist)

Both values are documented in comments at their declarations in
`constants.ts`, repeating here so it isn't missed: published peak plantar
pressures for normal barefoot gait routinely exceed 75 kPa, so taken at face
value this threshold would flag healthy walking as a concern. Simultaneously,
this build's six discrete FSRs per foot (vs. a full pressure mat) will
systematically under-read the true peak, since a sensor rarely sits exactly
on it. Those two errors push in opposite directions and neither is
quantified. `PRESSURE_ALERT_KPA` (200 kPa) carries the same caveat — it's
sourced from Owings et al. (2009), measured with high-density pressure
mapping, so the same discrete-sensor under-reading problem applies to it as
much as to the watch tier. **Do not tune either value against the mock
`PRESETS`** — both need recalibration against real hardware data once the
ESP32 simulator or real insoles are feeding the pipeline.

**Now that Data Contract v1.1 is in the repo (`docs/DATA-CONTRACT.md` §8.3),
one distinction is worth stating precisely, because it's easy to blur:**
75/200 appear there as the team's agreed values
(`"pressure": { "watchKpa": 75, "alertKpa": 200 }`) — that means they're
*settled as a decision*, not that they're *validated against measurement*.
The contract is a document this project's team drafted; it records what was
agreed, not what's been checked against real device data. §8.3's own note —
that 200 kPa comes from a dense research pressure mat while this system has
six discrete FSRs per foot and will under-read true peaks — says the
validation gap explicitly, in the contract's own words. Nothing about that
gap has closed by the contract existing. Treat these two numbers exactly as
provisional as before; the contract changes where they're recorded, not
their evidentiary status.

The architectural question of *how* these get recalibrated without a
rebuild — the contract requires a runtime-loadable `thresholds.json`, which
doesn't exist yet — is its own item now: see item 11. That item is a
dependency of this one; recalibrating 75/200 against real hardware
repeatedly, as expected, is exactly the scenario `thresholds.json` exists
to avoid rebuilding for.

---

## 5. Settings sensitivity slider — inert, proposed mapping not implemented — after study (S10 sort)

`settings.ts`'s "Alert sensitivity" slider writes to in-memory `state` and
drives nothing. Proposed mapping, not implemented: it should scale
`PRESSURE_WATCH_KPA` and the ΔT alert margin within clinician-set bounds, so
a patient can make the app more or less talkative.

**Design constraint (already agreed, recorded here as a requirement, not a
suggestion): the slider must never be able to disable or move
`PRESSURE_ALERT_KPA` (200 kPa) or `TEMP_DELTA_THRESHOLD` (2.2 °C).** Both are
fixed floors, not user preferences — but for different reasons, worth
keeping straight: `TEMP_DELTA_THRESHOLD` is externally clinically validated
(Lavery et al. 2004, an RCT validated against patient outcomes) and a
patient-side slider has no business softening a threshold that's already
been tested against real outcomes. `PRESSURE_ALERT_KPA` is a
project-internal, contract-recorded value still pending its own real-hardware
validation (see item 4) — it stays fixed here not because it's proven, but
because it's the hard notification-worthy tier and loosening it is a
clinical decision, not a comfort setting.

**Blocked on item 11:** this mapping can't actually be implemented until
thresholds are runtime-adjustable rather than hardcoded `constants.ts`
exports — see item 11, which this item depends on.

---

## 6. Seed alerts anchored to "today" — will go stale, and can be future-dated — after study (S10 sort)

`mockData.ts`'s seed alerts (`MOCK_DATA.recentAlerts`) are timestamped
relative to the moment the app runs (`at(daysAgo, hh, mm)`) specifically so
their rendered strings match what the old hardcoded values said
(`'14:32'`, `'เมื่อวาน 18:05'`, etc.) regardless of what day it actually is.
One side effect: if the app is opened before the anchored time-of-day (e.g.
before 14:32), that seed alert is timestamped slightly in the future. This is
a mock-data artifact, not a real bug — **delete `MOCK_DATA.recentAlerts` and
its `at()` helper entirely once `AlertStore` is seeded from real generated
alerts** (i.e. once there's been enough real usage, or once this is no longer
being demoed from a cold start).

---

## 7. Dead CSS rule in `heatmap.css` **(assistant-flagged)** — after study (S10 sort)

`css/heatmap.css` line 95, `fill: url(#shade)`, targets an SVG gradient id
that doesn't exist — the actual per-foot gradients are `shade-left` /
`shade-right`, and each zone's `fill` is set as an inline SVG attribute
anyway, which wins over the CSS rule regardless. Harmless (the rule never
fires) but should be deleted or corrected next time that file is touched.

---

## 8. Other items flagged during earlier passes, not yet actioned **(assistant-flagged)** — after study (S10 sort)

- **`RiskAssessment` type does not exist yet.** Every pass so far has been
  explicitly told to keep Home's derived-status logic ad hoc rather than
  introduce it. It will eventually need: `statusLevel`, `gaitClass`,
  `confidence`, `deltaT*`, `peakKpa`, `ptiKpaS`, `peakAsymmetryPct`,
  `ptiAsymmetryPct`, `loadConcentrationPct`, `symmetryScore`,
  `highRiskZones`, `source`. Waiting on the gait/PAI work above and, likely,
  on-device or backend classifier output — not just a type definition
  exercise.
- **`RiskStatus` keeps a `0` state ("not worn") that the Data Contract's
  1–5 scale doesn't define.** This is intentional and documented at its
  declaration in `types.ts` — flagging here only so nobody "fixes" it to
  match the contract without reading that comment first.
- **Alert repeat-suppression is per-code, in-memory, 30 minutes,
  matching the Data Contract** — but there's no persistence across a page
  reload (the whole `AlertStore` is an in-memory singleton). Fine for a
  prototype; will matter once this needs to survive an app restart on
  Android.

---

## 9. `AlertStore` implements 2 of the contract's 9 alert codes **(found reconciling against Data Contract v1.1, §8.3)** — after study (S10 sort)

> Note (2026-10-24): v1.1 had 9 codes; v1.2 removed `GAIT_ABNORMAL`, so the current contract (v1.5) has **8**. The Flutter app follows the 8.

`AlertStore.evaluate()` currently raises two families of alert:
`pressure.watch`/`pressure.alert` (→ contract's `PRESSURE_WATCH` /
`PRESSURE_PEAK`) and `temp.delta` (→ `TEMP_DELTA`). The contract specifies
seven more, none implemented yet:

| Code | Condition | Level | Depends on |
| --- | --- | --- | --- |
| `PRESSURE_PTI` | PTI > 80 kPa·s cumulative, 1 hr window | 3 | a cumulative pressure-time integral, not currently computed anywhere |
| `ASYMMETRY_PEAK` | PAI > 15%, continuous ≥ 20 steps | 2 | the gait pass (item 1) — and step counting, which doesn't exist |
| `LOAD_CONCENTRATION` | one zone > 40% of the foot's total load | 3 | a new per-sample computation, not currently done |
| `GAIT_ABNORMAL` | Model A classifies class 3 or 4, confidence ≥ 0.60 | 4 | a gait classifier model — explicitly out of scope per item 1 |
| `DEVICE_LOST` | disconnected > 5 minutes | 1 | `DeviceManager`'s existing per-side state already has what this needs; just no rule raises it yet |
| `BATTERY_LOW` | battery < 15% | 1 | `DeviceStatus.batteryPct` already exists on the wire type; same situation |

`DEVICE_LOST` and `BATTERY_LOW` are the cheapest of these — both read off
data `DeviceManager`/`DeviceStatus` already carries, no new computation
needed, just a new rule in `evaluate()`. The other four all depend on
work scoped elsewhere in this file (PTI integral, item 1's PAI, load
concentration, and the explicitly-out-of-scope classifier) and shouldn't be
attempted ahead of that work landing.

---

## 10. DEFECT — `TEMP_DELTA` fires on one reading; contract requires two consecutive **(found reconciling against Data Contract v1.1, §8.3)** — after study (S10 sort)

**This is a defect, not an enhancement.** It changes what the app tells a
patient today, not just what it will eventually support.

**What the contract requires vs. what the code does:** the contract's
condition (§8.3) is "ΔT > 2.2°C ต่อเนื่อง ≥ 2 ครั้งวัด" — the threshold must
be exceeded on **at least 2 consecutive measurements** before the alert
fires. `AlertStore.evaluate()` (`src/ts/data/AlertStore.ts`) raises
`temp.delta` the instant a single `CombinedSnapshot` crosses
`TEMP_DELTA_THRESHOLD` — there is no consecutive-reading check at all; one
noisy sample is sufficient.

**Affected code path:** `AlertStore.evaluate()`, the `dT !== null && dT >
TEMP_DELTA_THRESHOLD` branch that calls `this.raise('temp.delta', …)`. This
runs on every `DeviceManager.onSnapshot()` tick (10 Hz), so a single noisy
sample is enough to fire.

**Why this matters more than it looks:** skin temperature fluctuates for
mundane reasons — poor sensor contact, airflow, shoes just removed. The
contract's 2-consecutive-reading condition exists specifically to filter
that noise out before it reaches the patient. Firing on one reading
produces false alerts, and false alerts in a diabetic foot monitor are not
a cosmetic annoyance: alert fatigue means the patient stops reading the
alert that matters. This is the same class of harm the safety rule in
`CLAUDE.md` (no fabricated bilateral readings) is written to prevent —
a technically-derived number reaching the patient as a false clinical
signal.

**What IS implemented correctly, so it isn't confused with this gap:** the
30-minute per-code repeat suppression (`REPEAT_SUPPRESSION_MS` in
`AlertStore`) is present and correct, and matches the contract's §8.5
requirement exactly. The gap here is specifically in the **firing
condition** — whether a single noisy reading is enough to raise the alert
in the first place — not in how often an already-raised alert can re-fire.
Suppression cannot compensate for this: it only prevents the *same* alert
firing twice within 30 minutes, it does nothing to stop the *first* false
firing.

**Checked every other rule in the contract's §8.3 table for a similar
gap** (an implemented alert missing part of its firing condition, as
opposed to not being implemented at all — that's item 9's scope):

| Code | Contract condition | Implemented as | Gap? |
| --- | --- | --- | --- |
| `TEMP_DELTA` | ΔT > 2.2°C, ≥2 consecutive readings | fires on 1 reading | **Yes — this item** |
| `PRESSURE_WATCH` | any point > 75 kPa (no persistence condition in the contract itself) | fires on 1 reading | No — matches; the contract's own condition is single-reading |
| `PRESSURE_PEAK` (→ `pressure.alert` in code) | Peak > 200 kPa **ขณะเดิน** ("while walking") | fires on 1 reading, with **no walking/gait-state check at all** | **Yes — found while checking this table.** The app has no walking-detection state anywhere (`walkingMinutes` on Home is a display-only mock summary stat, not a live signal `AlertStore` can read); a foot resting on something heavy while seated could raise a false `PRESSURE_PEAK`-equivalent alert exactly as easily as if the patient were actually walking. Not scoped further here — recording it so it doesn't get missed again. |
| `PRESSURE_PTI`, `ASYMMETRY_PEAK`, `LOAD_CONCENTRATION`, `GAIT_ABNORMAL`, `DEVICE_LOST`, `BATTERY_LOW` | — | not implemented at all | Out of scope for this item — already tracked as missing rules in item 9, not a partial-condition gap on an existing rule |

**The `PRESSURE_PEAK` walking gate is cheaper than it looks — not blocked on
IMU work.** `SensorSample` already carries `accelG` and `gyroDps` per
sample; a walking/not-walking signal can be derived from acceleration
magnitude sustained over a short window, which needs none of stride
segmentation or any IMU processing this codebase hasn't built. This is the
same shape of reasoning as item 1's PAI: the useful signal is available
without the hard part. Whoever picks this up should not assume it's
blocked on the gait/IMU pipeline landing first.

**Why the gate matters clinically — worth restating, since "fires early"
understates it:** static loading while seated can exceed 200 kPa with no
tissue risk at all — sitting with a foot propped under load is not the
hazard this alert exists to catch. Diabetic foot ulceration is driven by
*repetitive* loading during ambulation, not by transient static pressure.
An ungated `PRESSURE_PEAK` doesn't just fire a little early or a little
often — it fires on a condition that isn't the hazard the code is supposed
to represent, which is a different and worse kind of wrong than a timing
gap.

**Not fixed in this pass**, as instructed — recorded and scoped only. A
comment at `TEMP_DELTA_THRESHOLD`'s declaration in `constants.ts` already
points here. Implementing the 2-reading requirement means `AlertStore`
needs to start tracking a small amount of state per side (e.g. the last N
temperature readings, or a simple "was over threshold last time" flag) that
it currently doesn't carry — small in scope, but a behavior change to
alert firing, and (per the `PRESSURE_PEAK` finding above, now known to be
similarly cheap) worth re-examining alongside the walking-state gap rather
than fixing in isolation, since both are the same category of defect on
adjacent rules.

---

## 11. Thresholds are hardcoded; the contract requires them runtime-loadable **(found reconciling against Data Contract v1.1, §8.3)** — after study (S10 sort)

Data Contract v1.1 §8.3 requires every threshold value to live in a
runtime-loadable `thresholds.json`, not be hardcoded in source, explicitly
because they "จะต้องปรับหลังการทดสอบกับฮาร์ดแวร์จริงอย่างแน่นอน" — will
definitely need tuning after real-hardware testing, without a rebuild for
each adjustment:

```json
{
  "version": 1,
  "pressure": { "watchKpa": 75, "alertKpa": 200, "ptiKpaS": 80 },
  "temperature": { "deltaC": 2.2, "consecutiveReadings": 2 },
  "asymmetry": { "peakPct": 15, "ptiPct": 20, "concentrationPct": 40 },
  "model": { "minConfidence": 0.60 }
}
```

`constants.ts` currently exports every one of these as a hardcoded TS
constant instead — `PRESSURE_WATCH_KPA`, `PRESSURE_ALERT_KPA`,
`TEMP_DELTA_THRESHOLD`, and (once item 1 lands) the PAI watch threshold.
Changing any of them today means editing source and shipping a rebuild.

**This is not just a contract-compliance nicety — it blocks two other items
already in this backlog:**
- **Item 5** (sensitivity slider): the proposed mapping scales
  `PRESSURE_WATCH_KPA` and the ΔT margin per-patient within clinician-set
  bounds. That cannot work against a compile-time constant — there is
  nothing for the slider to write to at runtime.
- **Item 4** (75/200 kPa recalibration): once real hardware or the ESP32
  simulator is feeding data, tuning `PRESSURE_WATCH_KPA` is expected to
  happen repeatedly during that calibration phase. Doing that via source
  edits and rebuilds, over and over, is exactly the friction the contract's
  `thresholds.json` requirement exists to eliminate.

**Design constraint carried over from item 5, restated here since it
constrains the implementation:** whatever runtime-loading mechanism gets
built, patient-facing adjustment (the sensitivity slider) must be able to
scale `PRESSURE_WATCH_KPA` and the ΔT alert margin within clinician-set
bounds, but must never be able to move or disable `PRESSURE_ALERT_KPA` (200
kPa) or `TEMP_DELTA_THRESHOLD` (2.2 °C) — those stay fixed regardless of who
or what is writing to the runtime config. A `thresholds.json` design that
lets any writer touch every field equally would violate this the moment the
slider ships.

Not scoped further here — where the file lives, how/when it's fetched, what
happens on a missing or malformed file, and whether `MockDataSource` needs
its own copy are all open questions for whoever picks this up. This is an
architectural decision, not a threshold correction.

---

## 12. FSR calibration curve validation near ADC saturation — blocked on PCB arrival **(found in docs/reports/008-*.md, stopgapped in docs/reports/009-*.md)** — SR (S10 sort; `docs/SESSIONS.md` SR checklist)

Illustrative (not measured) values while investigating the Pa/kPa bug in
report 008 showed the FSR curve's `F_newton = a × R_fsr^b` term is steeply
non-linear near the top of the 0–4095 ADC range: a 33% increase in
adc_corrected (3000→4000) produced a **15x** increase in computed kPa
(195→3067). That's either a real, correctly-fitted property of the curve
near saturation, or a sign the calibration curve fit is poor at the high
end — and the high end is exactly where `PRESSURE_ALERT_KPA` (200 kPa)
matters most: a poor fit there could mean the alert tier fires on curve
artifacts rather than real load, or conversely stays silent when it
shouldn't.

**Cannot be resolved with real data yet — there is no PCB to generate a
real heel-strike-range sample from.** `docs/BLE-TEST-CHECKLIST.md` and the
reports through 008 only have real data in the 200–350 raw-ADC range
(light/resting touch); nothing near saturation has been captured from
actual hardware.

**Stopgap shipped in report 009, not a fix:** `isSuspiciousKpaJump()`
(`src/ts/data/blePacketParser.ts`) and `WebBleDataSource.checkSaturationCurve()`
log a dev-only console warning when a channel's kPa reading jumps more than
5x for less than a 50% increase in adc_corrected between two consecutive
samples. It does not clamp, reject, or correct the value — only makes a
suspicious jump visible rather than silently trusting a possibly-bad curve
fit. The 5x/50% thresholds are a cheap heuristic chosen to catch exactly
the pattern already observed, not a validated boundary — they may need
retuning once real saturation-range data exists.

**When a PCB is available:** capture raw ADC values across the full range,
especially 3000+, during a genuine heel strike; compare against the
standalone test page (already verified correct) the same way report 006's
checklist compares light-touch values; and use that to either confirm the
curve fit is sound at the high end or get a corrected calibration blob from
whoever owns that part of the pipeline. This item is closed only once real
data exists there, not once the warning heuristic exists.

---

## 13. Bundle tree-shaking of the BLE stack is non-deterministic — resolve before Capacitor packaging, not before **(found in docs/reports/007-*.md, reconfirmed in docs/reports/008-*.md)** — after study (S10 sort)

`WebBleDataSource` and everything it pulls in (`bleProtocol.ts`,
`blePacketParser.ts`, `webBluetooth.d.ts`) are gated behind
`usingWebBle`/`import.meta.env.DEV` in `data/DeviceManager.ts`, with the
intent that a production build never ships any of it. Whether that
actually happens depends on the minifier fully constant-folding
`usingWebBle` through to `bleSources = null` and eliminating everything
only reachable from there — which is NOT guaranteed by this gating
pattern. Observed directly: report 007's build included the whole
`WebBleDataSource` class (~70 kB → ~81 kB); report 008's build, with no
intentional change to the gating logic, excluded it again. Runtime
behavior is unaffected either way — `bleSources` genuinely is `null` in
production, `new WebBleDataSource()` never executes — this is a bundle-size
question, not a correctness one.

**Not a current problem:** testing right now targets a laptop + USB
dongle, not a packaged app, so shipped bundle size doesn't block anything.
**Must be resolved before Capacitor packaging begins** (see CLAUDE.md
"Next phase" and `docs/BACKLOG.md` item 3, which already tracks font
subsetting for the same class of reason — everything in `dist/` ships
inside the APK regardless of whether a given device would ever fetch it).

**Proposed direction, not implemented:** a dynamic `import()` for the BLE
module instead of a static one, which forces bundlers to put it in its own
chunk rather than relying on dead-code elimination to strip it from the
main one — a structural guarantee instead of a minifier heuristic. Not
scoped further here.

---

## 14. Flutter scaffold leftovers (S1B) — RESOLVED

Found in `docs/reports/020-flutter-scaffold.md`. The two items that needed a
decision were decided by the user during S2A and are recorded in
`docs/FLUTTER-PLAN.md` section 2:

- **Screen titles** move from the `AppBar` into the page body, so they scale
  with large text (`AppBar` caps text scaling at 1.34×). Applied when each
  screen is built for real (S5, S6B, S8A, S8B, S8C), not before.
- **Home greeting name** is set in Settings (S8B). When no name is set, Home
  shows just "สวัสดี".

The remaining bullets were never decisions; they are carried by the session
that builds each screen:

- A golden at text scale 2.0 for Home — S5 (the two-column foot buttons are
  the most likely thing to break).
- The English "Placeholder — built in S…" developer line goes away as each
  screen's session builds it.
- Reduce motion re-checked on the emulator — S5, where real animations arrive.

## 15. Variable FSR count is not in the Data Contract yet **(found in S2A)** — RESOLVED (S8D-1)

Resolved by DATA-CONTRACT v1.6 (2026-10-29, report 037): N = 8 is fixed
(§3.1: 28-byte samples, 232-byte packets, the site table with mm
positions, `shared/sensor_layout.json`); the parser stays N-generic, but
the app refuses an insole whose calibration has N ≠ 8. The simulator
builds N = 8 by default. Original note:

FLUTTER-PLAN §5 says a sample is `2N + 12` bytes, with N taken from the
calibration blob, and the Flutter parser supports that (N = 4/6/8 are
tested; see `docs/reports/021-flutter-parser.md`). The Data Contract §3.1
still fixes a 6-FSR, 24-byte sample block and a 200-byte packet. N = 8 makes
a packet 232 bytes, which still fits MTU 247 (244-byte payload), but nothing
in the contract says so. Before any hardware with N ≠ 6 exists, the
contract owner needs to add this to §3.1: the sample size, where N comes
from, and the FSR index → position table for other N (`sensor_layout.json`,
S5). The S2B simulator's `FSR_COUNT` build flag depends on the same
change.

## 16. Variable NTC count has no wire format **(found in S2A)** — RESOLVED (S8D-1)

Resolved by DATA-CONTRACT v1.6 §3.2 (report 037): temperature packet v2,
32 bytes with a `count` field (= 8), per-site temperature and quality;
the 12-byte packet is rejected (`tempLength`). Original note:

FLUTTER-PLAN §2 says NTC may increase to 6 per foot. The temperature packet
(contract §3.2) is a fixed 12 bytes carrying exactly two values (forefoot,
heel), with no count field. The parser handles only that format. A
different NTC count needs a new packet layout in the contract first.

## 17. Simulator: two concurrent centrals (S2C) — RESOLVED

Done in S2C (`docs/reports/023-sim-control.md`). The simulator keeps
advertising while connected, up to 3 centrals (`SessionTable::kMaxSessions`
= NimBLE's default `CONFIG_BT_NIMBLE_MAX_CONNECTIONS`, checked by a
`static_assert`). Verified live with the laptop (bleak) and a Note 10 (nRF
Connect) at the same time: the phone's START, STOP, disconnect and
reconnect left the laptop's 1 896-packet stream without a `seq` gap, and
the phone kept streaming after the laptop's STOP and disconnect. The
phone ran at MTU 120 (4 samples per packet) while the laptop ran at 247 (8):
packets are cut per connection.

What the opcodes mean with several centrals (decided at S2C plan approval):

| Opcode | Scope |
|---|---|
| `START_STREAM`, `STOP_STREAM`, `SYNC_TIME` | The connection that wrote it |
| `SET_RATE`, `TARE`, `REBOOT` | The whole device (every central sees the effect) |

Device Status `state` is 1 while any connection streams. What the app
must do about the device-wide ones is item 21.

## 18. Simulator scenario mode (`0x10 SET_SCENARIO`) **(FLUTTER-PLAN §2, not before the main app)** — after study (S10 sort)

The simulator's data comes only from a `DataSource`
(`firmware/simulator/lib/insole_core/src/data_source.h`): pure functions
for the sample, temperature and battery. The default is
`insole::synth::walking()`, chosen in one line in `src/main.cpp`. A scenario
mode adds more `DataSource`s (for example a high-pressure step, ΔT above
threshold, a sensor fault, or `-32768` temperatures) and an opcode to switch
between them. **Low battery comes from here**: `walking()` never drops
below 50 %, so `BATTERY_LOW` (< 15 %) never fires during long test runs.
The opcode isn't in the Data Contract §3.4 yet.

S7 note: a serial-command subset exists now (`n`/`t`/`p`/`?`,
`firmware/simulator/lib/insole_core/src/scenario.*`, for the S7 phone
check), each a pure `DataSource` as planned here. There is still no BLE
opcode, and still no low-battery, sensor-fault or `-32768` scenario.

## 19. `seq` / `t0_ms` behaviour across connections is not in the Data Contract **(found in S2B)** — SR (S10 sort; `docs/SESSIONS.md` SR checklist)

Contract §3.1 only says `seq` "wraps at 65535, used to detect dropped
packets", and that `t0_ms` is ms since boot. It doesn't say whether `seq`
restarts on `START_STREAM` or runs for the whole boot. The S2B simulator
does this, verified live by `sim_check.py`'s reconnect checks:

- `seq` is per connection and restarts at 0 on every `START_STREAM`
  (each new connection, and each STOP → START on one connection). Since
  S2C, a `START_STREAM` while that connection is already streaming is
  ignored, so a repeated write can't send `seq` back to 0 mid-stream.
- `t0_ms` is ms since boot and never restarts.
- A connection receives no sensor or temperature notification before its
  own `START_STREAM`.

The contract owner should add these three lines to §3.1 so real firmware
behaves the same. The old sibling-repo simulator restarted `t0_ms` on
`START_STREAM` instead (report 015), which contradicts "ms since boot".

## 20. Rule 9 (drop stale packets): design for S3A/S4 **(found in S2B)** — after study (S10 sort)

Given item 19's behaviour, the app should drop a stale packet left over
from an earlier connection with two checks, per foot:

1. **Drop any sensor or temperature packet that arrives before this
   connection's `START_STREAM` write is acknowledged.**
2. **`t0_ms` must never go backwards within a connection.** Only within a
   connection: across a `REBOOT` (or a power cycle) `t0_ms` legitimately
   restarts near 0 (S2C verified `t0` 163 106 → 1 536 ms across a REBOOT),
   so comparing against an earlier connection's `t0` would drop real data.

**Optional idea, for S3A to evaluate, not part of the design:** a `seq`
look-ahead. The first real packet has `seq` 0, so a packet with `seq` ≠ 0
followed by `seq` 0 would be stale. This needs look-ahead (hold the first
packet until the second arrives, as report 015 did with `t0`), and it is
fragile if the `seq` 0 packet itself is lost: then the stream starts at
`seq` 1 and the check either drops a real packet or never fires.

Why `seq` must restart rather than run for the whole boot: with a
boot-wide `seq` and `t0`, a stale packet (`seq` k) followed by the new
stream (`seq` k+1) looks continuous, so nothing marks it as stale. A single
counter also can't be shared by two centrals with different MTUs (item 17),
because their packets are cut differently.

The web app's report-015 check only looks for `t0` going backwards. Against
the new simulator, `t0` never goes backwards within a connection, so that
check never fires. That's harmless, because the new simulator sends no
stale packets, but worth knowing in S3B.

**S3A status:** checks 1 and 2 are implemented in
`mobile/lib/ble/ble_data_source.dart` (each connection also gets a
generation number, so a late notification from an older connection is
dropped too). The t0 and temp `t_ms` comparisons are modulo 2³², so the
49.7-day wrap is not "backwards". The `seq` look-ahead was **not**
implemented: it needs a held packet and fails when `seq` 0 is lost (see
report 024). `seq` gaps are only counted; gap handling is S4.

**S4 status:** check 1 changed: the gate now opens when the START write is
**issued**, not when it is acknowledged (item 27). `seq` gaps (with the
65535 wrap) and a lost start of stream are counted by `SeqTracker`
(`mobile/lib/ble/seq_tracker.dart`), and `DeviceManager` drops any batch
from an older session as a second line of defence. See report 026.

## 21. App: guard REBOOT and TARE (S8B Connection/Settings) **(found in S2C)** — RESOLVED (S8B)

Resolved in S8B (report 035):
- Both commands are only on Researcher (Settings → hold "ส่วนผู้วิจัย"
  2 s), each behind the TARE bottom sheet, whose warning says what a
  capture would lose.
- They are disabled while a research capture session screen is open
  (`activeCaptureProvider`), with the footer "ทั้งสองอย่างทำไม่ได้ระหว่าง
  เก็บข้อมูลวิจัย". `InsoleCommands` (`lib/device/insole_commands.dart`)
  refuses them too, in case a session opens while a sheet is up.
- The TARE sheet tells the researcher to have the wearer sit and lift
  both feet. Done = each foot's calibrating flag set and then cleared
  (the calibration re-read follows from BACKLOG 23's handling); 10 s
  timeout → "ไม่สำเร็จ".
- Still open: a *laptop* capture is invisible to the phone, so the phone
  cannot know one is running. The sheet's warning is the only guard there.


`REBOOT` and `TARE` act on the whole insole, not on one connection
(item 17). A `REBOOT` sent from the phone also disconnects the laptop's
research capture. A `TARE` puts calibrating-flag (bit1) packets into the
laptop's stream for one stride and changes `offset_adc` under it (item 23).
The phone app must:

- put both commands behind a confirmation dialog that warns about this;
- make sure no research capture is running before sending either command,
  or hide both commands during the study;
- for `TARE` on real hardware, tell the user to lift the foot off the
  insole first. The simulator's tare takes the minimum over one stride,
  relying on the swing phase. Real firmware cannot rely on that: it
  measures whatever load is on the insole when TARE arrives.

## 22. `SET_RATE` conflicts with rule 1 **(found in S2C, contract owner)** — after study (S10 sort)

Contract §3.4 `0x04 SET_RATE` (uint8 Hz, "for testing") changes the sample
rate. The packet has no field for sample spacing, and §3.1 / rule 1 fix
sample i at `t0 + i × 20 ms`. An app reading a 25 Hz stream would put every
sample at the wrong time. The simulator therefore accepts only 50 (a no-op)
and logs and ignores other rates (decided at S2C plan approval). The contract owner
should either drop `SET_RATE`, limit it to 50, or add the spacing to the
packet header.

## 23. No "calibration changed" signal after TARE **(found in S2C, contract owner)** — after study (S10 sort)

The Calibration characteristic is Read-only and read once at connect (§5.1).
After a `TARE` from one central, any other connected central keeps the old
`offset_adc` until it reads again. Nothing tells it to. Options: make
Calibration notify, or have the app re-read calibration whenever it sees
flags bit1 go from 1 to 0. Until then, item 21's guard is what keeps a
research capture consistent.

**S3A status:** the app side is done: the Flutter app re-reads calibration
when flags bit1 goes from 1 to 0. Packets keep the old offsets until the
new read returns. The contract-owner question (should Calibration notify?)
is still open.

## 24. Malformed control writes can't be reported **(found in S2C, contract owner)** — after study (S10 sort)

Contract §3.4 gives each opcode a payload but says nothing about a write
with the wrong length or an unknown opcode. The simulator requires the
exact length, logs and ignores anything else, and changes no state (a
2-byte `02 02` does *not* stop the stream). The write itself still
succeeds at the ATT level, so the app can't tell its command was ignored.
The contract could add an ATT error response or a status `error_code`.

## 25. Android connection interval is slower than requested **(found in S2C, for S3A)** — after study (S10 sort)

The simulator requests a 15–30 ms interval (contract §2.3). The laptop
(BlueZ) got 30 ms. The Note 10 in nRF Connect stayed at 48.75 ms (after a
brief 7.5 ms), with a 5000 ms supervision timeout instead of 4000. The
6.25 Hz stream still arrived in full at 48.75 ms. The Flutter app should
request high connection priority after connecting (Android
`requestConnectionPriority(HIGH)`, which gives 11.25–15 ms) and S3A should
log the interval it actually gets. This matters most for S4's ±10 ms
cross-foot timing check.

**S3A status — partly done.** The Flutter app calls
`requestConnectionPriority(high)` on every connect and reconnect. Android's
public API can't read the interval back, so the interval actually granted
comes from the simulator's serial log (`[ble] conn N: interval …`), which
the Note 10 checklist in report 024 captures.

**Measured at the S3A Note 10 checkpoint (2026-10-21):** after the app's
HIGH request, the Note 10 settled at **11.25 ms** (latency 0, supervision
timeout 5000 ms) on both boards. That held on every connect and reconnect
(first connect, EN reset, replug, Bluetooth off/on). Each connection
briefly passes through 45–48.75 ms and 7.5 ms first. The interval part of
this item is resolved; S4 still has to measure the actual ±10 ms
cross-foot timing.

**S4 status:** the cross-foot measurement is built: the debug screen's
timing check plus `firmware/simulator/tools/timing_check.py` bound each
foot's clock error from the `SYNC_TIME` the board logs (report 026). The
result comes from the S4 Note 10 checkpoint.

**Measured at the S4 Note 10 checkpoint (2026-10-22):**
- L/R alignment was within ±3.4 ms (±3 ms uncertainty) over 10.6 min.
  This used the laptop-clock method, adopted after the run.
- The `SYNC_TIME` write took 29–139 ms to complete on the Note 10, so the
  originally planned write-latency bound couldn't get below 23 ms (left)
  and 51 ms (right).

## 26. Android ≤ 11 location permission and the `permission_handler` pin **(found in S3A)** — after study (S10 sort)

- The manifest declares `ACCESS_FINE_LOCATION` (maxSdk 30) for BLE scanning
  on Android 11 and below, but the app only asks for `bluetoothScan` /
  `bluetoothConnect` itself and leaves location to flutter_blue_plus's own
  request. That path is untested: the Note 10 runs Android 12. Test it on
  an Android ≤ 11 phone before release, or ask for location explicitly.
- `permission_handler` is pinned to `^12.0.3` because 13.x
  (`permission_handler_android` 14.1.0) needs compileSdk 37, and AGP 9.1
  supports at most 36. Lift the pin when the Android Gradle plugin is
  upgraded.

## 27. The first packet after START can be dropped as "before START" **(found at the S3A Note 10 checkpoint, for S4)** — RESOLVED

Rule 9 check 1 (item 20) drops sensor/temp packets that arrive before
this connection's `START_STREAM` write is acknowledged. On the Note 10 one
reconnect of the right board showed `dropped before START 1`. The most
likely cause (not proven: the phone log had stopped by then, and the
app's log line doesn't record the `seq`) is that the board starts
notifying as soon as it handles START, and Android delivered the first
notification before the write-response callback. If so, that packet was
genuine (this connection's generation, most likely `seq` 0), so up to 8
samples (160 ms) were lost at the start of the connection. The gap counter
doesn't see it, because `seq` tracking restarts with each connection
(`LinkStats.newSession()`) and the first *accepted* packet becomes the
baseline.

For S4, either:
- open the gate when the START write is **issued**, not when it is
  acknowledged. The generation check already rejects anything from an
  older connection, and this connection's subscriptions are new, so a
  packet of this generation can only come from this connection's stream;
  or
- keep the gate but accept a packet held back until the ack if its `seq`
  is 0 or 1 and its `t0` is plausible.

Either way, count a first accepted `seq` k > 0 as k missing packets, so a
lost start of stream shows up in the gap counter.

**S4 status — fixed in code, pending the S4 Note 10 checkpoint.** The first
option is implemented (`mobile/lib/ble/ble_data_source.dart`). Packets that
arrive between the START write and its ack are counted as
`admittedBeforeAck`. A first accepted `seq` k > 0 is counted as k
`missingAtStart`, kept separate from mid-stream gaps (so real firmware that
doesn't restart `seq`, item 19, shows up as one clear number). Tests: a
packet before the ack is kept, one before the write is still dropped, a
late packet from the old link is still dropped.

**Verified at the S4 Note 10 checkpoint (2026-10-22):**
- The race happened once in the 10 reconnects (5 per foot), on
  the right foot: "a packet arrived before the START ack (kept)".
- That packet was kept. `missing at start` and `dropped before START`
  stayed 0 on both feet.
- Resolved.

## 28. Web-app CSV: resync steps of exactly 160 ms, and no `seq` **(found in S3B; user decided: no web-app change)** — after study (S10 sort)

The fallback web app's `tUnixMs` is device time plus an offset that
`WebBleDataSource.syncTime()` re-estimates every 5 minutes as "send time −
device time of the last sample received". The first re-estimate after a
connect gives a step of any size. Every later one is exactly 20 + 160·k ms:
- Chrome's timer sends exactly 300 000 ms apart (the S3B serial log shows
  `d_unix 300000` every time);
- 300 000 ms is exactly 1 875 packets;
- so k only counts how many more or fewer packets had arrived at send time
  than 5 minutes earlier.

Usually k = 0, which is invisible. S3B saw k = +1 once on the right foot in
9 minutes: a 160 ms hole in `tUnixMs` with no data lost, and the L/R
alignment moved from +36 to −124 ms. k = −1 would make `tUnixMs` go
backwards by 140 ms. The CSV has no `seq` column (fixed schema), so a
k ≠ 0 step looks exactly like a lost packet. The dev panel settles it: no
loss when `pkts = seq + 1` and `dropped=0`.

Decided in S3B: no web-app change (fallback only).
- `docs/STUDY-FALLBACK.md` reconnects both feet before each 3-minute trial,
  so no resync falls inside a trial.
- `firmware/simulator/tools/webapp_csv_check.py --assume-no-loss
  --write-corrected` undoes the steps within each take afterwards.

**For S4:** the phone app's 5-minute `SYNC_TIME` must not copy this offset
formula. Anything that anchors "now" to the last packet received is
quantised to the 160 ms packet period. Anchor to each packet's own arrival
time (e.g. a minimum-latency filter), and write `seq` into the S4C CSV.

**S4 status — the app part is done.** `mobile/lib/device/device_clock.dart`
anchors each packet to its own arrival, takes the 30 s minimum as the
offset, and slews toward it by at most 0.25 ms per sample: no steps, never
backwards within a session (tested, including bursty arrivals that gave the
web app its 160 ms steps). `SYNC_TIME` is still sent every 5 minutes but
sets nothing. Writing `seq` into the CSV is S4C. **For the contract owner:**
contract §4 describes the web app's formula; the app deliberately
doesn't follow it.

## 29. Chrome on Linux can't reconnect a remembered insole after about 30 s **(found in S3B)** — after study (S10 sort)

The web app's Connect reuses the remembered `BluetoothDevice` without a
new scan. BlueZ deletes an unpaired device `TemporaryTimeout` (30 s) after
it disconnects. After that, `gatt.connect()` fails at once with
"NetworkError: Bluetooth Device is no longer in range", and nothing reaches
the board. **Forget device → Connect → pick the insole** works every time.
That is the step in `docs/STUDY-FALLBACK.md`, so there is no code change.
A one-line web-app fix exists if ever wanted: call `forgetDevice()` when
`gatt.connect()` throws, so the next click opens the picker.

## 30. `thresholds.json` has no battery threshold **(found in S4, for S7)** — RESOLVED (S5)

Resolved in S5: `shared/thresholds.json` has `battery.lowPct` (15), an
additive key noted in `docs/DATA-CONTRACT.md` §8.3 as a local addendum to
v1.5. The app reads it (Home chips, `lowBattery` preset test). S7's
`BATTERY_LOW` rule should read the same key.

Original note:

Contract §8.3 defines `BATTERY_LOW` as below 15 %, but
`shared/thresholds.json` has no battery entry. The S4 `lowBattery` mock
preset (left foot 10 %) and its test cite the contract value directly. S7
should add it to `thresholds.json` (rule 12) and point the test at it.

## 31. How to read the PTI and concentration rules **(found in S4, for S7)** — RESOLVED (S7)

Resolved in S7 (user decision 2026-10-24, `docs/reports/030-*.md`):
- **PTI:** per zone, per walking step, PTI = ∫kPa dt over that stance.
  `PRESSURE_PTI` holds while a zone's **mean per-step PTI over the steps
  of the last `pressure.ptiWindowMin` (60) minutes** is above `ptiKpaS`,
  once the window holds at least `ptiMinSteps` (20) steps, and only while
  the foot is still walking.
- **Concentration:** per walking step, the top zone's peak divided by the
  sum of the six zone peaks is above `concentrationPct`, with the **same
  zone on top for `asymmetry.concentrationSteps` (20) steps in a row**.
  Quiet standing never fires it.
- Steps come from `mobile/lib/rules/step_detector.dart`
  (`steps.contactKpa`, `minStanceMs`, `maxStanceMs`, provisional; the SR
  session checks them against a manual step count).
The mock presets kept the per-step reading, so they needed no change.
Still to confirm with the contract owner (as a local reading, noted in
DATA-CONTRACT §8.3).

Original note:


Contract §8.3 gives `ptiKpaS` and `concentrationPct` without saying what
they are computed over. Read literally:
- an instantaneous concentration (one channel's share of the current
  total) is close to 100 % at every heel strike, so it would fire on every
  step;
- a PTI over a whole hour passes `ptiKpaS` for anyone who walks.

The S4 mock presets assume **per step**: PTI is the area under each
channel's curve (and under the max-over-channels curve) for one stance,
and concentration is the highest channel peak's share of the sum of that
step's channel peaks. The `watch` and `safeOrangeDot` presets and their
band test (`mobile/test/device/mock_data_source_test.dart`) are built on
that reading. S7 must confirm it with the contract owner. If S7 chooses a
different reading, change the presets and the test with it.

## 32. Align the TestProtocol doc with proposal doc 03 **(found in S4C)** — after study (S10 sort)

The IRB-approved procedure is proposal doc 03 (Thai). It differs from
`docs/SmartInsole_TestProtocol_v1.md` in two places, and the app follows
doc 03 (S4C plan approval, 2026-10-22):
- **Subject data:** doc 03 approves only sex, an **age range**, foot length
  (under the subject code) and room temperature. TestProtocol §4.1 / §6.2
  also lists exact age, weight, height, dominant side and humidity.
- **Timing:** doc 03 has a demonstration, then **30 s** practice before
  each 3-min recording, and rest **as long as the volunteer wants**.
  TestProtocol has 1 min practice and a fixed 1 min rest.

Update `docs/SmartInsole_TestProtocol_v1.md` to match doc 03 (or mark it
superseded by doc 03), so nobody reads the old values as the procedure.

## 33. Age-range bins to confirm against doc 03 **(found in S4C)** — RESOLVED

Resolved 2026-10-22 (user, from doc 03): doc 03 only admits volunteers
aged 21–30, so `ageRanges` in `mobile/lib/capture/capture_protocol.dart`
is 21–25 / 26–30. Doc 03's foot-length inclusion (25.5–27.5 cm, shoe
size 42) is enforced for `SI-` codes in the same file
(`footLengthEligible`). BACKLOG 32 should add both to TestProtocol_v1.

## 34. The mock can't drop one foot's link mid-recording **(found in S4C)** — after study (S10 sort)

The emulator rehearsal could not show the link-lost banner and cue live:
the mock's presets are switched from Settings, which is unreachable while
recording (Back is blocked). The behaviour is covered by tests (seq gap
and link loss with reconnect, the banner widget test, the golden) and is
part of the Note 10 checklist with a real board reset. If a live emulator
check is wanted later, add a debug-only way to drop a mock foot (e.g. a
mock "link drop in N s" option).

## 35. Retire the web app's capture mode after the study **(FLUTTER-PLAN §10, S4C)** — after study (S10 sort)

Phone capture (S4C) is the study tool; the web app's capture page stays
only as the fallback in `docs/STUDY-FALLBACK.md`. After the November data
collection, retire it as FLUTTER-PLAN says. The phone CSV format differs
from the web app's (long format, unix time per sample, `seq`, raw ADC,
gaps), so `tools/capture/load_capture.py` does not read web-app exports.


## 36. The study build needs a connect path that isn't the debug screen **(found in S4C)** — RESOLVED (S8B)

Resolved in S8B: the Connection screen (Home's foot tiles, the No-data
card, Settings › "เชื่อมต่อแผ่นรองเท้า") connects each foot on its own,
remembers it and reconnects it at app start. The debug screen is
"Diagnostics", reachable only from Researcher. The capture pre-check hint
and `docs/STUDY-CAPTURE.md` steps 3–4 point to Connection.


Today the only way to connect the insoles is Settings → "BLE debug
(temporary)", which S8B is meant to hide. Research capture's pre-check
and `docs/STUDY-CAPTURE.md` point there for now. Before the study build is
frozen (10 Nov), either Home / Connection must connect both feet, or the
study build keeps the debug screen. Whichever session does the connect
UI (S5 or S8B) should update the pre-check hint in
`mobile/lib/ui/screens/capture/capture_home_screen.dart` and
`docs/STUDY-CAPTURE.md` step 3.

S5 note: Home's No-data card has "เชื่อมต่อแผ่นรองเท้า", but it opens the
Connection placeholder (S8B). Research capture moved behind a 2 s long
press (Settings → "ส่วนผู้วิจัย"); the debug screen is still the only
connect path, so this item stays open for S8B.

## 37. Balance and peak asymmetry: interim definitions **(found in S5, for S7)** — RESOLVED (S7)

Resolved in S7:
- **`ASYMMETRY_PEAK`:** on every completed walking step, with both feet
  usable, PAI of the two feet's latest step peaks (each the highest zone
  of that step; the other foot's step must be recent). It holds after
  `asymmetry.peakSteps` (20) steps in a row above `peakPct`, and clears on
  the first step at or below it or when a foot is unusable. Its side is
  the foot with the higher peak. `PeakAsymmetry` (2 s window) is gone.
- **Balance note:** orange with the `triangle-alert` icon only while
  `ASYMMETRY_PEAK` holds, naming the rule's foot; otherwise `ink` as
  before. The 10 s weight share stays display only; its window moved to
  Home (`balanceWindowMs`), out of `lib/rules/`.
- **`watch` preset:** PEAK fires at once; after 20 steps PTI also holds
  and names the status (order TEMP_DELTA > PTI > PEAK >
  LOAD_CONCENTRATION, user decision), matching board HomeDWatch.
- `safeOrangeDot` also gets the orange note: its PAI (≈ 45 %) is a real
  level-2 `ASYMMETRY_PEAK`; the preset was kept as it is.

Original note:


**Home's balance card (user decision 2026-10-23, replaces the first D6
change).** "{L} : {R}" means weight share:
- each foot's share of the summed kPa over all six zones, as a mean per
  sample over a rolling 10 s window (`mobile/lib/device/rolling_load.dart`,
  `mobile/lib/rules/weight_share.dart`, both marked INTERIM). A mean, so
  lost packets do not make a foot look lighter;
- the note reads "ลงน้ำหนักเท้า{ซ้าย/ขวา}มากกว่า" when the two mean loads
  differ by more than `asymmetry.peakPct` (PAI formula), otherwise
  "ซ้ายและขวาพอ ๆ กัน";
- **until S7 the note is always `ink` with no icon.** There is no orange
  on the balance card before S7. **S7 turns it orange (with the
  `triangle-alert` icon) only while `ASYMMETRY_PEAK` is active**;
- the number keeps its shown value while the share is within 1 point of it
  (`shareDeadband`, display only), so it does not flicker at 10 Hz.

**`ASYMMETRY_PEAK` (S7).** Contract §8.3: "PAI > `asymmetry.peakPct`
sustained for ≥ 20 steps", PAI from §8.2, but the contract does not say
what a foot's peak is. `mobile/lib/rules/asymmetry.dart`
(`PeakAsymmetry`, INTERIM) is the starting point: a foot's peak is its
highest channel over the last 2 s, and there is no step detection or
20-step persistence yet. S7 must settle the peak with the contract owner,
add the persistence, and drive the balance note's orange from the rule.
Both functions share the PAI formula (`paiPercent`).

**Mock `watch` and S7.** To match board HomeDWatch, the `watch` preset's
left first metatarsal head peaks above `alertKpa` (240 kPa), so S7's
`PRESSURE_PEAK` can fire alongside the intended `PRESSURE_PTI` (both level
3). S7 decides which cause the status detail names; the board's detail is
the PTI one ("…รับน้ำหนักมากต่อเนื่องนานเกินไป").

## 38. One foot missing: the connected foot's level 3+ must win **(found in S5, for S7)** — RESOLVED (S7)

Resolved in S7: `AlertEngine.status` picks a level-3+ rule from a usable
foot over No data; otherwise No data names the missing foot
(`PatientStatus.missing`, detail "ยังไม่ได้เชื่อมต่อแผ่นรองเท้า{ขวา}
จึงยังบอกไม่ได้ว่าเท้า{ขวา}ปลอดภัยหรือไม่", draft). Two-foot values stay
"—" (rule 4).

Original note:


S5 shows No data whenever either foot is not usable (decision D7). With
the rules engine (S7): when one foot is missing and the connected foot
has a level 3 or higher status, show that status (max level), not No
data; and the No-data detail text must name which foot is missing
(e.g. "ยังไม่ได้เชื่อมต่อเท้าขวา"). Two-foot values (temperature
difference, balance) stay "—" either way (rule 4).

## 39. Home copy written in S5 that the spec does not give **(found in S5)** — APPROVED

Approved by the user's design review on 2026-10-23.


DESIGN-SPEC §6 does not give these strings; S5 wrote them in the spec's
style. Review with the rest of the draft health copy (Appendix A):

- pressure caption with one foot connected: "แรงกดเท้า{ซ้าย/ขวา}กระจายดี";
- foot map TalkBack label with no data: "เท้า{ซ้าย/ขวา} ยังไม่มีข้อมูล";
- pressure caption with no foot connected: "ยังไม่มีข้อมูล
  ต้องเชื่อมต่อแผ่นรองเท้าก่อน".

Also: the dots show each zone's peak over the last 2 s (the same window
as the balance card), so a zone touched once during a step stays
coloured for 2 s instead of flickering at walking pace.

## 40. Research capture: its alerts go into the export, and leave with it **(user request in S6A, for S7/SR)** — RESOLVED (S7)

Resolved in S7, all three parts:
1. While a session's flow screen is open (`activeCaptureProvider`, set
   by capture home around the push), every alert carries its stamp.
2. The export writes `alerts.csv` (export folder only, hashed in
   `manifest.json`; header only when there are none). Columns: `at_ms`,
   `code`, `level`, `patient_status`, `side`, `zone`, `site`,
   `measured_value`, `threshold`, `gait_class`, `gait_confidence`,
   `read_at_ms`, `details`. The planned "ISO local" column was dropped:
   a local time without its offset is ambiguous, and `at_ms` is exact.
   `tools/capture/load_capture.py` checks it; `--selftest` covers it
   (the shared fixture has one alert).
3. "Delete from phone" deletes the session's alerts too.

Original note:


The warm-compress test (proposal doc 03) needs the alert times of each
study session. S6A stores them: `alerts.capture_stamp` holds the running
capture's time stamp (`captureStampOf(sessionId)`, e.g. `20261110-093000`;
never the subject code), and retention never deletes an alert that has one.
What is still missing:

1. **S7:** while a research capture is running, every alert the AlertEngine
   raises carries that capture's stamp (`NewAlert.captureStamp`).
2. **S7/SR:** the capture export writes the session's alerts
   (`AlertRepository.forCapture(stamp)`: code, level, side, site/zone,
   measured value, threshold, time UTC ms + ISO local) as one file in the
   export bundle. That file is listed in the SHA-256 manifest, and
   `tools/capture/load_capture.py` loads and checks it (and its `--selftest`
   covers it).
3. **"Delete from phone"** (`capture_summary.dart`) also calls
   `AlertRepository.deleteForCapture(captureStampOf(sessionId))`, so the
   alerts go only when their capture goes. Not wired in S6A because the
   capture flow was out of scope; until it is, deleting a capture leaves
   its alerts in the database (harmless, but they are never cleaned up).

## 41. `rotated_foot` has no in/out-toeing direction for the gait note **(found in S7, for S8A)** — after study (S10 sort)

Contract §8.3.1 gives the `rotated_foot` note different zones for
in-toeing and out-toeing, but Model A's class is just `rotated_foot`.
`gaitNoteTh` (`mobile/lib/rules/gait_note.dart`) therefore gives no note
for it. When Model A (S8A) or the capture labels provide the direction,
add it to `GaitEstimate` and to the note's zone match.

**S8A (user decision 2026-10-25): left as is.** The hook stores the class
and its confidence for a `rotated_foot` result and adds no note
(`test/gait/gait_estimator_test.dart` checks it). Revisit when the real
model or the capture labels carry a direction.

## 42. The simulator's normal walk is gentler than the app's walking gate **(found in S7)** — RESOLVED (S8A)

**S8A:** `synth.h` `kWalkMotionScale` = 3.0 scales the walk's dynamic
accel (ax, ay and az − 1 g). With the contract statistic over
`walkingWindowMs`, the normal walk now gives lowest window / mean
0.167 / 0.335 g (left) and 0.174 / 0.345 g (right), against 0.069 /
0.071 g lowest before; ×4 gave a mean of 0.479 g. The `p` scenario's own
×4 is gone (it is the new walk plus the meta1 plateau).
`test_synth::test_accel_moves_enough_to_be_walking` now reads the gate
from `thresholds.json` and uses the contract statistic;
`test_scenario::test_normal_walk_keeps_the_gate_on` asserts the lowest
window ≥ gate + 0.01 g and a mean of 0.25–0.35 g. SR still records the
real boards' figures (SESSIONS SR).

**Also found at the S8A phone check:** with the real boards the rules read
the simulator's normal walk as "antalgic". The summed kPa dipped below
`steps.contactKpa` between heel and forefoot, so each stance split into a
~150 ms blip (rejected) and a 420 ms step; the left board's TARE'd offsets
(18–19 vs the right's 12) changed where the split fell, giving mean
stances of 420 vs 491 ms (15.6 % > `gait.stanceAsymmetryPct` 15). Fixed
in the simulator (wider midfoot, peak 24 kPa); `test_scenario` now checks
one step per stance at both offsets. The app's step detector has no
hysteresis, so a real foot with a weak midfoot could split stances the
same way: now BACKLOG 51 (S9, before SR); SR's manual step count stays.

**User decision 2026-10-24:** not in S7; do it in S8A, since the step
count depends on it. Raise the normal walk's motion so the gate statistic
is on for most of each stride, aiming for a mean around 0.3 g (typical of
a heel-mounted IMU); test it with the contract's statistic; keep `t` / `p`
/ `n` working. Separately, SR records the gate statistic with the real
boards (standing calibration and each normal-gait trial) and adjusts
`motion.walkingAccelG` if needed.


The app's gate (contract §8.3.2) is the mean of |‖a‖ − 1 g| over
`motion.walkingWindowMs` ≥ `walkingAccelG` (0.15 g). The simulator's
normal walk (`synth::gaitSample`) gives a lowest window mean of about
0.07 g and a highest of about 0.16 g, so with the simulator the gate is
on only briefly in each stride. Steps still count, because a step needs
the gate at one of its samples (S7 Note 10 run: 6 of 6 left and 5 of 6
right normal steps passed). But `PRESSURE_PEAK` cannot be shown from the
normal walk, because it needs the gate on at the high-pressure sample. The
existing native test (`test_accel_moves_enough_to_be_walking`) checks
the standard deviation of ‖a‖ (> 0.15), not the contract's statistic.
S7 worked around it inside its approved scope: the `p` serial scenario
scales the walk's dynamic accel ×4 (lowest window mean > 0.19 g,
`test/test_scenario`). Options, for the user: raise the normal walk's
motion and test it with the contract's statistic (a change to the
simulator's default output), or leave it until real-board data sets
`walkingAccelG` (SR). Real feet move far more at heel strike than the
simulator does, so this is a simulator limit, not evidence the gate is
too strict.

## 43. The PTI threshold's source does not confirm 80 kPa·s **(found in S6B, deadline 2026-11-05)** — OPEN — user action before the medical review (5 Nov)

**App freeze (user, 2026-12-05):** the app is frozen at 1.0.0+9; the medical expert's text feedback is not put into the app but goes into the thesis as future work. Volunteers see the draft text. The PTI source question stays for the thesis.

The alert detail shows "ที่มาของเกณฑ์" from `shared/thresholds.json`
`sources` (S6B), copied word for word from DATA-CONTRACT §8.3. For
`PRESSURE_PTI` that is "Waaijman et al. (2014)", but that paper does not
confirm the 80 kPa·s value (`pressure.ptiKpaS`). Before the medical
expert review (2026-11-05): find a verified source for 80 kPa·s, or
change the value to one the source supports, and update §8.3,
`thresholds.json` and its `sources` line together. Until then the screen
keeps the contract's text unchanged; nothing on screen says it is
unverified.

## 44. Icon stroke is Lucide's 2, not the spec's 2.25 **(found in the S6B review)** — OPEN — after study (S10 sort)

DESIGN-SPEC §5 gives `stroke 2.25` for the back link's `chevron-left` and
the status tag's icon (and the boards draw every Lucide icon at 2.25).
The app draws icons with `flutter_lucide`'s font glyphs, whose stroke is
fixed at Lucide's default 2 and cannot be set, on every screen since S5.
Options for S10: accept 2 and change §5, or draw the icons from the Lucide
SVGs (e.g. `flutter_svg`, stroke 2.25) everywhere. Not changed per screen,
so the app stays consistent.

## 45. The left insole was not reconnected within 5 minutes after S7 **(found in S6B, check in S9, before SR)** — MEASURED in S9-2 (waiting on user) — SR (S10 sort; `docs/SESSIONS.md` SR checklist)

After the S7 Note 10 run (report 030), the phone's database showed:
- the left foot's last temperature row at 19:05:36;
- `DEVICE_LOST` (left) at 19:10:56, 5 min later (`alerts.deviceLostAfterMin`);
- the right foot's rows continuing until 19:24:27.

So the left link dropped at about 19:05:50 and the app had not got it
back 5 minutes later. The cause is not known yet. What the evidence
shows so far:
- Both S7 serial loggers stopped at about 19:01:14. The last left
  line, 19:01:13.785, shows the board still streaming with 0 drops.
  So no serial log covers the drop, and the left board's state at
  19:05 (reset, still advertising, connected) is unknown.
- Closing the logger did not stop the left stream at once: data kept
  arriving for about 4.5 minutes after.
- When the S6B logger opened the left port at 20:38:45, the board
  rebooted (`POWERON_RESET`), as in the known "port open resets the
  board" behaviour. The app was not running then (the S6B debug build
  was installed over it later), so this says nothing about auto-reconnect.

Questions for S9:
- Did the board reset or crash?
- Was the phone screen off, or the app in the background?
- Did auto-reconnect give up?
- Does the app retry at all after a link loss on that path? Check the
  Diagnostics foot card's "link losses / failed", the Reconnects card and
  the event log.

**S8B:** every automatic reconnect (at app start, and after a streaming
link is lost) is now logged per foot: "auto-reconnect #n (app start | link
lost) to <id>", then "→ streaming after X s (k failed tries)" or "→ failed:
<kind>" / "→ cancelled". Researcher › Diagnostics has a **Reconnects**
card (attempts, how many reached streaming, the last outcome and duration,
the last 5 records per foot) and "Copy log" includes the lines. S9 reads
the reset-to-streaming time from there.

**S9 checklist step** (`docs/SESSIONS.md` §3, S9): reset one board while
both stream, once with the screen on and once with it off. Keep both
serial loggers running throughout, and record how long auto-reconnect
takes. Expected: well under `deviceLostAfterMin`, with no DEVICE_LOST.
If either case does not reconnect, fix it before SR.

**S9-2 result (2026-11-02, release 1.0.0+3, report 040 item 4):** every
reset reconnected on its own, with no DEVICE_LOST.

- Android notices a board that resets about 8.3–8.7 s after it went
  down (the link supervision timeout). Auto-reconnect then takes
  1.9–3.2 s, with 0 failed tries.
- **Screen on, app on screen:** an EN press reconnected in 2.2 s.
- **Screen off, app in the background:** five resets. Four were USB power
  drops of the left board and one was an EN press; the logger reopen
  gave the timed one. The app was never frozen. From the board's boot
  (logger) to streaming took 9.8 s.
- **Not reproduced:** the S7 failure, where the board did not come back
  for 5 minutes. Its cause stays unknown.
- **Still to check:** a 30-minute screen-off run with resets in it
  (SR, together with item 52).

## 46. Thai line breaks leave a short word alone on the last line **(found in the S6B phone check)** — RESOLVED in S10

Thai has no spaces between words, so Flutter breaks lines by dictionary.
A short word can end up alone on the last line, e.g. "ไม่" in the
DEVICE_LOST detail and "เดิน" in the PEAK detail. That reads badly for
older patients.

In S10: keep such phrases together, e.g. with a non-breaking join
(U+2060 WORD JOINER between the last two words) or a shared helper that
binds the final short word to the one before it. Check every screen at
100 % and 200 % text. The goldens show the change.


**RESOLVED in S10.** "หรือไม่" (DEVICE_LOST, BATTERY_LOW) and "ตอนเดิน"
(PEAK) are joined as phrases, so the last line keeps both words. See
BACKLOG 60 for the helper and its tests.

## 47. My feet sub-tab labels break inside words at 200 % text **(found in S6B part 2)** — OPEN — after study (S10 sort)

At 200 % text the segmented control's three labels wrap inside a word
("แรง/กด", "อุณห/ภูมิ", "การ/เดิน"; goldens `my_feet_*_200`). Each
option is a third of the width and a single Thai word has no break
point, so it breaks by character. Options for S10: let the control
scroll sideways, stack the options above a scale, or shorten the labels
with the user's OK. The bottom bar labels behave the same at 200 %
(existing). In the test renderer the chart note also breaks inside
"ติดกัน"; on the emulator it breaks correctly (BACKLOG 46 covers the
general case).

## 48. Model A's runtime makes the release APK bigger **(found in S8A)** — OPEN — after study (S10 sort)

`tflite_flutter` 0.12.1 bundles LiteRT's native libraries for every ABI
(arm64: `libtensorflowlite_jni.so` 4.3 MB + `libtensorflowlite_gpu_jni.so`
2.5 MB uncompressed); the release APK went from 64.6 MB to 84.6 MB
(S8A spike). The study phone has
room, so nothing is needed for the study. Options for S9: per-ABI APKs
(`--split-per-abi`, arm64 only for the Note 10) or an app bundle. The
dummy model (`assets/models_dummy/`, 266 KB with `check.json`) is also in
release builds, never loaded there.

## 49. Rule-based gait classes are provisional **(found in S8A, before the study start, 2026-11-12)** — OPEN — SR (S10 sort; `docs/SESSIONS.md` SR checklist)

The `gait.*` keys (`ruleSteps` 4, `toeHeelPtiPct` 10,
`heelForefootPtiPct` 15, `stanceAsymmetryPct` 15; DATA-CONTRACT §8 S8A
addendum) were set from the app's mock walks and the simulator, not real
feet. SR records the class shown for each instructed gait trial in a
confusion table (SESSIONS SR) and tunes them in `thresholds.json`. Known
from the mocks: the `watch` preset reads `antalgic` (its stance times
are 1200 vs 960 ms, which the rule correctly calls asymmetric). The rules
never give `rotated_foot`. The gait result never changes a level
(rule 11).

## 50. "ยืนหรือนั่งอยู่" wraps in the Gait tab's half-width card **(found in S8A)** — OPEN — after study (S10 sort)

At 24/700 the "ตอนนี้" value "ยืนหรือนั่งอยู่" needs two lines in its
half-width card at the 390 dp reference width even at 100 % text:
"ยืนหรือนั่ง / อยู่" (golden `gait_idle_100`). On the 411 dp emulator it
fits on one line. The break falls between words and the card grows to
fit, so nothing is cut, but the steps card beside it is half empty. Options for S10: a smaller value style
for this card, or the user's OK on a shorter label.

## 51. The app's step detector splits one stance on a short dip below `contactKpa` **(found at the S8A phone check)** — RESOLVED in S9-1 (2026-11-01)

**Problem.** `StepDetector` (`mobile/lib/rules/step_detector.dart`) starts
a stance when the summed kPa rises above `steps.contactKpa` and ends it
when the sum falls back below. It has no hysteresis and no merge, so a
brief dip in the hand-off from heel to forefoot ends the stance early.

**What happened.** The S8A Note 10 run showed it with the simulator's old
walk (`synth.cpp` before `2e2a326`, midfoot `{0.40, 0.40, 860}`, peak
about 18 kPa):
- Each stance split into a ~150 ms blip (rejected as shorter than
  `minStanceMs`) and a ~420 ms step.
- The TARE offsets (left 18–19, right 12) moved where the split fell.
  Mean stances were 420 vs 491 ms, a stance PAI of 15.6 %.
- The rule-based gait therefore read a normal walk as antalgic.

**Why the simulator fix is not enough.** The simulator was fixed (a wider
midfoot), but a real foot with little midfoot load can produce the same
dip. Split steps would also skew every step-based figure: the step count,
PTI per step, `LOAD_CONCENTRATION`, `ASYMMETRY_PEAK` and the gait rules.

**User decision 2026-10-25: a pre-SR item, scheduled as S9's first item**
(`docs/SESSIONS.md` S9).
- Add hysteresis, or merge stances separated by a short dip.
- Use new provisional keys in `thresholds.json` `steps`, recorded in the
  DATA-CONTRACT §8 addendum.
- Tests replay the pre-fix simulator walk at offsets 12 and 19 and expect
  one step per stance.
- Two real steps separated by a genuine swing still count as two.
- SR's manual step count stays, and it now also checks the new keys.

**Fixed in S9-1 (report 039): merge across a short dip** (user decision
2026-11-01). New provisional key `steps.mergeGapMs` = 120 ms (both
`thresholds.json` copies, `version` 1; DATA-CONTRACT §8 addendum). A dip
shorter than that does not end a stance; a step is therefore reported at
most `mergeGapMs` after its end, with the start, end, peak and PTI it had
at its end. The replay of the pre-fix walk
(`firmware/simulator/tools/presplit_walk/`, fixture
`mobile/test/fixtures/steps/presplit_walk.csv`) showed the dip is one
sample (20 ms) and the swing about 500 ms; 100 was not used because it is
one of the no-literal test's allowed literals. Tests
(`test/rules/step_replay_test.dart`, `step_detector_test.dart`,
`step_merge_walk_end_test.dart`): one step per stride at offsets 12 and
19 on both feet, every stance within the limits, stance PAI below
`gait.stanceAsymmetryPct` / 2 for both board pairings, the walk still
splits with `mergeGapMs` 0, a gap of `mergeGapMs` is two steps, the delay
is bounded, and "กำลังเดิน" and the step-based rules end at the same tick
as without the merge. The existing step tests keep every assertion; only
their helper adds `mergeGapMs` of unloaded samples (user decision
2026-11-01). SR's hand count also checks `mergeGapMs`.

## 52. Auto-reconnect searches without a time limit **(found in S8B)** — OPEN — SR (S10 sort; `docs/SESSIONS.md` SR checklist)

At app start, a remembered insole is reconnected by `BleDataSource`'s own
retry loop (S3A), which keeps scanning until the insole advertises. The
20 s window and "ไม่พบแผ่นรองเท้า" apply only to a search the user starts
on Connection. An insole that stays off therefore keeps the phone scanning
in the background. S9 (battery and background run) should measure what it
costs and decide whether to back off, e.g. stop after a few minutes and
retry when the app comes to the foreground. Each attempt is logged
(BACKLOG 45), so the Reconnects card shows it.

**S9-2:** not measured. The 30-minute unplugged run (checkpoint items 1
and 5) needs the Note 10 at ≥ 60 % battery, and it was at 15 %. The
user moved it to SR (2026-11-02). One data point: the right board was
off from 14:38 to 15:02 while auto-reconnect scanned. The battery rose
7 → 11 % on laptop USB over that time, so the drain was too small to
show against charging.

## 53. The Diagnostics "Connect as" path does not remember the insole **(found in S8B)** — OPEN, minor — after study (S10 sort)

Diagnostics' scan list connects through `BleDataSource.connectTo`
directly, not through `FootFinder`, so an insole connected there is not
remembered for auto-reconnect at the next start. Researchers should use
Connection. Either route Diagnostics' connect through the finder, or
leave it as a raw tool and say so on the card.

## 54. Home's two foot tiles stay side by side at 1.3 × "ใหญ่มาก" **(found in S8B)** — tiles RESOLVED in S10; tab-bar labels after study

At the Note 10's phone scale 1.3 with "ใหญ่มาก" (≈ 1.88) nothing clips
(golden `home_safe_130xl`), but the foot tiles stay in two columns with
short lines, and the tab bar labels wrap to two lines ("เท้า / ของฉัน").
The Note 10 run (report 035) shows the same wrap already at phone
1.0 × ใหญ่มาก, as does the "ใหญ่มาก" option itself in Settings.
S10's large-text pass should decide whether the tiles stack above 1.3 like
the other two-column rows, and how the bar handles two-line labels.

**S10 (report 041):** the foot chips stack full width above text scale
1.3, the same breakpoint as the small cards (`home_screen.dart`
`_FootChips`; goldens `home_*_130xl`, `home_*_200`). **After study:** the
tab bar's two-line labels at "ใหญ่มาก" (they wrap, nothing clips).

## 55. ModemManager wrote to a replugged simulator board **(found at the S8B Note 10 run)** — RESOLVED 2026-10-25

After the LEFT CP2102 was plugged back in, the simulator read 19 `p`
commands (meta1 ~250 kPa scenario) that the serial logger did not send,
right after ModemManager probed the new tty (report 035). No phone was
connected to that board. Resolved by the user: the udev rule
`/etc/udev/rules.d/99-cp2102-no-modemmanager.rules` sets
`ID_MM_DEVICE_IGNORE=1` on the CP2102 boards. `udevadm info` shows the
property on both by-path ports. This is a dev-laptop setting, not in the
repo; on another laptop, add the same rule. Sending `?` through the
logger's `--commands` FIFO after a replug still confirms the scenario
before a phone connects.

## 56. The foot-check reminder shows "smartinsole" and the Flutter launcher icon **(found in S8C)** — RESOLVED in S10 (2026-11-02)

The notification's header shows the app label `smartinsole` and the
default Flutter launcher icon (the small status-bar icon is our
`ic_stat_foot_check`). The Bluetooth-on and permission prompts also show
"smartinsole" (report 035). S10 should set the Thai/English app name and a real
launcher icon; nothing in `lib/notify/` needs to change.

**Done in S10 (report 041, user decisions 2026-11-02):** `android:label`
"SmartInsole"; an adaptive launcher icon (`mipmap-anydpi-v26/ic_launcher.xml`:
white Lucide `footprints` on `primary` #155E75, also as the monochrome
layer). Android 7 keeps Flutter's PNGs (no image tools on the laptop). The
notification header's icon is the small icon, not the launcher icon: no
notification uses `@mipmap/ic_launcher` (the reminder and the plugin's
init default use `ic_stat_foot_check`); the foot alerts' `ic_stat_foot_alert`
changed from Lucide `bell` to `footprints` (white outline, transparent,
kept in `keep.xml`, so `tool/check_release_resources.sh` checks it). Both
notifications are tinted `primary`.

## 57. Front preview mirroring on the camera plugin's SurfaceTexture path is untested **(found in S8C)** — OPEN, Note 10 checkpoint — after study (S10 sort)

`camera_android_camerax` mirrors the front preview only on its ImageReader
path. On the SurfaceTexture path the app mirrors it itself, after asking
`MainActivity` (`smartinsole/camera_preview`, `handlesCropAndRotation`).
The emulator takes the ImageReader path, so the app's own mirror has only
a widget test. The Note 10 checklist (report 036, items 3–4) logs the path
and checks the preview. If a later plugin version mirrors on both paths,
the preview would be mirrored twice; re-check after any `camera` upgrade.

## 58. The MCP driver build keeps the database in memory **(found in S8C)** — OPEN, minor — after study (S10 sort)

`test_driver/main_mcp.dart` runs with an in-memory database (mock and
fake-BLE rule), so a restart or reboot on the emulator loses saved foot
checks. Cross-day views (compare with yesterday, the 7-day row over real
days, photo history over days) were checked only with widget tests and
goldens. If an emulator check across restarts is needed, add a driver flag
for a file database in the app's private folder (never the phone's real
one).

## 59. The Saved reminder for a finding older than yesterday is not designed **(found in S8C)** — OPEN, needs a design — after study (S10 sort)

Saved shows "เมื่อวานพบสิ่งที่ควรให้แพทย์ดู …" only for yesterday's
finding (§11.5). A finding from two or more days ago, with no check since,
shows nothing on Saved; the alert stays in "แจ้งเตือน". Listed under
"Not designed yet" in DESIGN-SPEC §14.

## 60. Thai word breaking can split phrases in other running text **(found in S8C)** — RESOLVED in S10

Flutter's Thai line breaker split "ไม่แน่ใจ", "ตั้งเวลา" and "แพทย์ดู"
in foot-check copy (report 036). These are now kept together with word
joiners (U+2060) and checked by `test/footcheck/thai_line_break_test.dart`.
Other screens' running text (alert details, Home advice, Settings lines)
was not checked. S10's large-text pass should look for awkward splits at
1.3 × "ใหญ่มาก" and add joiners, extending that test to cover them.
BACKLOG 69 (the alert-detail sites line) is done in the same pass (user
decision 2026-10-31).


**RESOLVED in S10.** `mobile/lib/text/thai_break.dart`: `keepTogether`
puts U+2060 between the words of a phrase, as Flutter's dictionary
splits them (a table, `thaiWords`, checked against
`TextPainter.getWordBoundary`). Applied where copy is composed for the
screen: site and region names, "เท้าซ้าย/ขวา", "ตอนเดิน", "หรือไม่",
and (found on the emulator) "ต่อเนื่อง", "น้ำหนัก", "จุดเดียว", inside
running text on Home, Alerts (list and detail), My feet and in
notifications; a no-break space before each "·" in the sites line and in
Home's date. Names standing alone (rows, table cells, chart labels,
TalkBack labels) stay plain. Titles (follow-up 2026-11-04, 3789261): short
names and words kept whole too ("อุ่นกว่า", "เกินไป", "ค่อนข้าง",
"เชื่อมต่อ", "เหลือน้อย"); the long names break only between their parts
(`keepTogetherInTitle`: "โคน / นิ้วหัวแม่เท้า", "ขอบเท้า / ด้านนอก",
"ส้นเท้า / ด้านนอก"); "แผ่นรองเท้า" stays plain (too wide joined).
Other dictionary splits
that read oddly (e.g. "ท่า / เดิน" in a PTI step) are left for S10b's
copy review. Finding: a joiner **inside** a
word (the first S10 version joined every letter) cuts the Thai around it
into pieces the dictionary cannot read, and Flutter then breaks plain
words nearby ("สู / งมาก"); a joined phrase wider than the line has the
same effect, so long names in titles break between their parts. Tests:
`test/text/thai_break_test.dart` (table = dictionary words; every line
break in every alert copy falls between words at 260–400 px and scales
1.0/1.3/1.88, with a control that proves the check fails; every title,
in each style it is drawn in (detail, list, My feet banner from 216 px,
Home status), also never breaks inside a short table phrase, with a
control; storage,
capture, BLE, device and gait never see a joiner) and
`test/footcheck/thai_line_break_test.dart` (site names, the sites line,
46's words, Home's date). New goldens at 130 % for Home, Alerts and My
feet. Lines holding a joiner sit about 2 px lower (U+2060 is not in the
body font, so a fallback font's line metrics count); the Note 10 smoke
check looks at the Samsung font. The foot-check copy keeps its own
joiners from S8C. The capture screens are English and researcher-only:
nothing to join.

## 61. Resources looked up by name must be kept in release builds **(found at the S8C Note 10 run)** — FIXED for the reminder; standing check for S9

The release APK lacked the reminder's small icon `ic_stat_foot_check`:
the release build's resource shrinker removes resources no code references
by R id, and `flutter_local_notifications` looks the icon up by name. On
the Note 10 reminder setup failed at every start ("invalid_icon"), so no
reminder was ever scheduled. The emulator reminder checks (E15, E17, E18) ran a debug
build, which does not shrink resources, and passed (report 036).

Fixed with `android/app/src/main/res/raw/keep.xml` (`tools:keep`). Names
looked up at runtime are now constants in
`lib/notify/android_resources.dart`; `test/notify/android_resources_test.dart`
fails if one is not kept or if lib/ passes a literal name to the plugin,
and `tool/check_release_resources.sh` fails if a release APK lacks a kept
resource (run after every release build; `mobile/CLAUDE.md`). Both were
shown to fail with keep.xml removed.

**For S9:** alert notifications add their icons and sounds to
`AndroidResources` and keep.xml, and the Note 10 run uses a release APK
that passed the check. Any other by-name lookup (`getIdentifier`) follows
the same rule.

**S9-1 (report 039):** the foot alert icon `ic_stat_foot_alert` is in
`AndroidResources` and keep.xml; the S9-2 release APK must pass the check
with it listed.

## 62. Evening reminders may come up to 1 hour late **(found at the S8C Note 10 run)** — CLOSED in S10: accepted (user decision 2026-11-02)

The reminders are inexact alarms (`inexactAllowWhileIdle`, no exact-alarm
permission). On the Note 10, `dumpsys alarm` shows each one, set a day or
more ahead, with a delivery window of 1 hour, so 19:00 may come as late as
20:00. Accepted for now (DESIGN-SPEC §11.8, report 036). If patients find
it too late, options are a window alarm (`setWindow`, e.g. 15 minutes) or
exact alarms, which need `SCHEDULE_EXACT_ALARM` / `USE_EXACT_ALARM` and
their policy review.

**Closed (S10):** the reminders stay inexact
(`inexactAllowWhileIdle`, no exact-alarm permission); up to 1 hour late is
accepted for the study. Reopen only if patients find it too late.

## 63. The laptop web fallback cannot capture from 8-sensor boards **(found in S8D-1)** — CLOSED 2026-11-01 (user decision 2026-10-31: one phone only)

The frozen web app reads only DATA-CONTRACT v1.5. With a v1.6 board:
`parseCalibrationJSON` (`src/ts/data/blePacketParser.ts`) throws unless the
calibration lists exactly 6 channels, so Connect fails; past that, samples
would be read at a fixed 24-byte stride (wrong values, no error) and a
32-byte temperature packet as 0.08 °C (its `count` and `reserved` bytes
read as `temp_forefoot`). Nothing usable can be captured, so the study has
no laptop fallback for the real boards (report 037;
`docs/STUDY-FALLBACK.md` carries a warning). Options for the user:
(a) phone capture only, with the fallback dropped from the study-day plan;
(b) a second Android phone with the app installed as the fallback;
(c) a user-requested fix to the web app (allowed by `CLAUDE.md` as a bug
that affects data capture): parse N from the calibration, v2 temperature.
Decide before S9 (1 Nov) so S9/S10 can plan for it.

**Decision (2026-10-31): (a), one phone only (the Note 10).** No laptop
fallback; the web app is retired as one and its code is left untouched.
Export after every participant and run `load_capture.py check` before the
next one; if the phone fails mid-session, stop and reschedule that
participant inside the IRB window (1–30 Nov); bring a charged phone, a
power bank and a spare USB cable on study days. Written into
`docs/STUDY-CAPTURE.md` and `docs/STUDY-FALLBACK.md` (now a "retired"
page) in S9-1 (report 039).

## 64. `concentrationPct` 40 % was set for 6 sensors **(found in S8D-1)** — RESOLVED by design in S11 (6 zones again); the value is still checked at SR

**S11 (DATA-CONTRACT v1.7, 2026-11-25):** each foot has 6 zones again, so
an even load is 16.7 % per zone and 40 % has the meaning it was set with.
The test is now "an even load over 6 zones". SR still records the
top-zone share (SR checklist item 8): 40 % is provisional for the real
thin-film FSRs. The S8D-1 text below is the history.

`LOAD_CONCENTRATION` keeps `asymmetry.concentrationPct` 40 % (user decision
2026-10-29: not changed silently). Over 8 zones an even load is 12.5 % per
zone instead of 16.7 %, and the two new zones (medial arch, lateral heel)
add to the sum, so the same foot reaches 40 % less often. SR records the
top-zone share per walking trial on the real boards and the user decides
whether to change the value before the study (12 Nov). A test documents
the current behaviour (`alert_engine_test.dart`, "an even load over 8
zones").

## 65. `steps.contactKpa` and the gait PTI shares now sum 8 zones **(found in S8D-1)** — RESOLVED by design in S11 (6 zones again); the values are still checked at SR

**S11:** the sums are over 6 zones again; heel = site 5, forefoot = 0–3,
as when the values were tuned. SR's confusion table and step hand count
(SR checklist items 5 and 9) still check them on real sensors. The S8D-1
text below is the history.

`steps.contactKpa` (10) is compared with the sum of all zones' kPa, which
now has 8 terms; `gait.toeHeelPtiPct` and `heelForefootPtiPct` are shares of
a whole that now includes the medial arch and lateral midfoot (heel = sites
5 + 7, forefoot = 0–3). All were tuned on 6 zones. Check them with SR's
instructed gaits together with BACKLOG 49 and 51.

## 66. Model B's temperature features name the old 2 sites **(found in S8D-1)** — OPEN, before Model B training — after study (S10 sort)

**S11:** now over 6 sites per foot (DATA-CONTRACT v1.7 §7.3 note); Model
A's input is 24 channels again (`model_input.json` v3).

DATA-CONTRACT §7.3 features 0–5 are forefoot / heel temperatures and ΔT.
With 8 sites per foot they have to be redefined (per site, or the largest
|ΔT| and its site) with the AI team before Model B is trained. Model A is
not affected beyond its 28-channel input (done in S8D-1).

## 67. Send DATA-CONTRACT v1.7 to the hardware team **(S8D-1; v1.7 since S11)** — OPEN — user action before the boards

**S11:** send v1.7 instead. Appendix C now describes 6 sites of the 8
pads, the 200-byte sensor packet, the 26-byte temperature v2 (quality at
offset 20), the 6-channel calibration JSON (381 bytes compact in the
example), what the app rejects in which order, and asks which mux channel
each site uses, avoiding both halves of a bridged pair (report 043: C05 =
C06). `mobile/test/ble/appendix_c_test.dart` keeps its numbers and
examples equal to the code. On the first real-board connection,
Diagnostics must show `N 6 · temperature v2, 6 sites · rejects 0`. The
S8D-1 text below is the history.

Appendix C of `docs/DATA-CONTRACT.md` is the one-page summary for the
hardware team: channel order, the 232-byte sensor packet, temperature v2,
the 8-channel calibration JSON, what the app rejects and how Diagnostics
shows it, and hex examples generated from the test vectors. Ask them to
confirm the Appendix B items. On the first real-board connection in SR,
Diagnostics must show `N 8 · temperature v2, 8 sites · rejects 0` for each
foot (`docs/SESSIONS.md` SR checklist).

## 68. Home's date line can stay on yesterday after midnight **(found at the S8D-1 Note 10 run)** — RESOLVED (S8D-2)

**S8D-2 (commit 981fca3):** `HomeScreen` and the Alerts list watch the
foot check's `todayProvider` (a timer that asks for a re-read at local
midnight, plus `refresh()` on app resume in `foot_check_host.dart`)
instead of reading `clockProvider` once at build; the day itself is still
worked out from the clock at read time (rule 2). Home's date line and the
Alerts "วันนี้" / "เมื่อวาน" titles now roll over with no data event.
`test/ui/day_rollover_test.dart` crosses midnight on Home and Alerts and
resumes after a skipped day; all 3 fail without the fix. The Temperature
tab already keys its day on the snapshot's minute. Two pushed foot-check
screens still read the clock at build: item 71.

Original entry:


On 2026-10-31 at 00:36 the Note 10's Home still read "วันศุกร์ 30 ตุลาคม":
the app process had been running since 16:47 the day before with
Bluetooth off, so nothing rebuilt `HomeScreen`. `HomeScreen.build` reads
`clockProvider` once (`home_screen.dart:34`), and every section below it
rebuilds through `select`, which does not touch the header. A fresh
process showed 31 Oct. Fix: rebuild the header on a day change (a
provider that ticks at local midnight, or on app resume) and add a test
that crosses midnight. Check the other "today" labels (Alerts groups,
Temperature tab `watchDay`, Foot check "วันนี้ยังไม่ได้ดูเท้า") for the same
pattern.

## 69. The alert-detail sites line can break inside a site name **(found in S8D-2)** — RESOLVED in S10

The `TEMP_DELTA` detail's line "จุดที่อุ่นกว่าบนเท้าขวา: กลางส้นเท้า ·
ส้นเท้าด้านนอก" wraps at 100 % text on 390 dp between "ส้นเท้า" and
"ด้านนอก" (golden `alert_detail_temp_delta_100`), so the name reads as two
words. Keep each name together (word joiners, as DESIGN-SPEC decision 22)
or put the list on its own line. Same family as BACKLOG 46 and 60.
**Scheduled with BACKLOG 60 in S10** (user decision 2026-10-31).


**RESOLVED in S10** (BACKLOG 60): each name in the line is joined and a
no-break space sits before each "·", so a line breaks only after "· ";
`thai_line_break_test.dart` checks the line with all 8 sites.

## 70. The chart's end label can cover part of the threshold line **(found in S8D-2)** — RESOLVED in S8D-2

On the Temperature chart the end label (the last point's site name) sits
above the end dot, or below it when there is no room or "ระดับที่ควรระวัง"
is in the way (130 % text, golden `my_feet_temp_two_sites_130`). Below the
dot its 85 % white backdrop covers a short stretch of the dashed threshold
line, as the gap label already can. Readable, but the threshold is the
line the note refers to; consider a placement left of the dot or a
lighter backdrop if the user minds.

On a day with a gap (the sample day on the emulator, 130 % text, report
038 screenshot 17) neither spot by the dot is free, so the label goes
under the gap label: it still names the site but sits well below the dot,
and its backdrop covers a short stretch of the line there.

**Resolved (user decision 2026-10-31):** the third spot (under the gap
label) is removed. When the label cannot sit next to the dot it is
dropped; the banner and the top-3 rows already name the site. Above or
below the dot it is kept as is, including the short stretch of threshold
line its backdrop covers below the dot.

## 71. Two pushed foot-check screens read the day at build **(found in S8D-2)** — OPEN, minor — after study (S10 sort)

`compare_screen.dart:56` ("วันนี้ · {d MMM}" caption) and
`photo_history_screen.dart:34` ("วันนี้" / "เมื่อวาน" day titles) read
`clockProvider` once at build, the BACKLOG 68 pattern. Both are pushed
screens a user leaves quickly, so the window is small: one open across
midnight shows yesterday's words until something rebuilds it. Fix the same
way (watch `todayProvider`) when either screen is next touched.

## 72. Foot alert notifications with the screen off **(S9-1, user decision 9)** — MEASURED in S9-2 (waiting on user); the limitation stays — SR (S10 sort; `docs/SESSIONS.md` SR checklist)

S9 posts a system notification for `TEMP_DELTA`, `PRESSURE_PEAK`,
`PRESSURE_PTI` and `LOAD_CONCENTRATION` (DESIGN-SPEC §11.9), but only while
Android lets the app run: there is no foreground service (v1 scope, user
decision 2026-11-01). STEP 0 saw Samsung's Freecess freeze the app's
process after it left the screen, and a frozen app reads no BLE and raises
nothing. S9-2 measures, on the Note 10 with both simulator boards, whether
a `p` / `t` command still produces a notification with the screen on, the
app in the background, and the screen off (after 1, 5 and 15 minutes).
The result goes here and into FLUTTER-PLAN §1 as a stated limitation for
the thesis. A foreground service (with its own persistent notification) is
the fix if the study needs it; not in v1.

**S9-2 result (2026-11-02, Note 10, release 1.0.0+2/+3, report 040
item 7):** in this run Samsung did not freeze the app. Freecess froze
other apps (Shopee at 15:15:44) but never `th.ac.kmutt.smartinsole`,
which held two BLE links. Every alert was posted:

| Case | Command | Notification |
|---|---|---|
| Screen on, app on screen | `t` 14:23:44 | TEMP_DELTA 14:24:44, sound (the user heard the later one at 15:04:36) |
| Screen on, app in the background (1 min after Home) | `p` 15:07:37 | PRESSURE_PEAK +4 s, LOAD_CONCENTRATION +26 s, both sound |
| Screen off, app in the background for 28 min | `t` 15:34:12 | TEMP_DELTA 15:35:06, sound (`notification_alert` buzz + beep) |

- **The screen-off stretches were shorter than planned.** A tap (Samsung
  "tap to show") woke the screen twice, so the screen was off 15:14:43–
  15:19:54 and from 15:31:06. At the alert it had been off 4 min, with
  the app in the background since 15:06:40. The 1- and 5-minute points
  had no fresh alert code (30-minute repeat window), so for them only
  "not frozen, data still arriving" was checked.
- **A longer screen-off run is for SR.** Freecess might freeze the app
  after a longer screen-off time, or with no BLE link up. It goes with
  the 30-minute run (items 1 and 5).
- **The thesis limitation stands:** there is no foreground service, so
  nothing guarantees the app keeps running.
- **Seen too:** Android grouped 4 of the app's notifications into one
  group (`ranker_group`), and an app update removes the app's
  notifications from the tray.

## 73. The notification permission is only asked for the reminder **(S9-1)** — RESOLVED in S9-1 (user decision 2026-11-02)

Android 13+ asks for the notification permission at the first open of
"ตรวจเท้า" and when the reminder switch is turned on (S8C). A user who
turns the reminder off before that is never asked, and on Android 13+ then
gets no foot alert notifications either (the permission is per app). The
Note 10 (Android 12) is not affected: notifications are allowed by
default there. Fix when an Android 13+ phone is used: also ask on the first
alert, or at the first connection.

**Resolved (report 039):** the app also asks once the first time both
insoles stream (`AlertNotificationHost`, flag `notify.connectPromptShown`),
never during a research capture (then once the session is closed); the
"ตรวจเท้า" and reminder asks stay. Tests: `test/notify/connect_prompt_test.dart`.

## 74. The app's quiet-standing baseline is a separate recording from capture trial 00 **(S9-1)** — RESOLVED in S9-2 (2026-11-02)

Training takes each subject's baseline from capture trial 00 (the 30 s
standing calibration); the app takes it from Researcher › "บันทึกค่ายืนนิ่ง
30 วินาที" (DATA-CONTRACT §7.1). Same statistic, duration and channels,
but two recordings. Options when Model A arrives (late Nov): record the
app baseline right after trial 00 on the study day, or have a valid
trial 00 also save the app baseline (reads the capture's 50 Hz rows only;
capture recording and timing unchanged).

**Decision (user, 2026-11-02): both, with one code path.** Training and
evaluation use capture trial 00; live use in the app uses the Researcher
recording. Both go through the same baseline function (median, same
window, same rejection rules: lost packets, reconnect, TARE, walking gate,
foot not loaded above `steps.contactKpa`) in Dart and in
`tools/model/preprocess.py`. A test feeds a trial-00 fixture through both
paths and gets identical baselines. DATA-CONTRACT §7 and STUDY-CAPTURE
say so. Built at the start of S9-2 (SESSIONS §S9 item 9). Today the
Python side takes the median of all valid trial-00 rows, with no window
and no rejection rules.

**Resolved (S9-2, report 040; user decisions 1a, 2a, 3a, 4b):** one
per-foot function, `FootBaselineWindow` (`mobile/lib/gait/baseline_window.dart`)
and its Python port `foot_baseline_window` (`tools/model/preprocess.py`):
the first `baselineSeconds` × 50 samples that pass; refused on a reconnect,
lost packets, a TARE, a sample marked invalid (new), not 8 FSR, the walking
gate, a foot not loaded, or too few samples (new). The Researcher recording
feeds it from the 50 Hz path (now exactly 1500 samples per foot; the time
rule kept 1501 on the emulator); capture trial 00 feeds it from its CSV
(`capture/trial_baseline.dart`, and `trial_baseline` in Python). Training
uses the newest valid trial-00 attempt that passes. The capture Saved
screen shows trial 00's result right after it is saved, so it can be redone
while the volunteer is there (display only), and `load_capture.py check`
reports it (FAIL study, INFO rehearsal). `shared/test_vectors/baseline/`
is matched exactly by both Dart paths. DATA-CONTRACT §7.1, STUDY-CAPTURE.

## 75. The launcher badge and the in-app bell count different things **(found at the S9-2 Note 10 checkpoint)** — RESOLVED: left as is (user decision 2026-11-02)

The Samsung launcher badge counts the app's notifications in the tray.
The bell counts every unread alert in the Alerts list, including
DEVICE_LOST, BATTERY_LOW and PRESSURE_WATCH, which never notify, and
alerts whose notification was already removed. S9-2 fixed the case
that made them drift: opening an alert in the app now cancels its
notification (report 040, item 8). The counts can still differ, e.g.
badge 1 and bell 16 on the Note 10. Options:
- leave it (the badge says "something to look at", the bell says how
  many);
- set the badge number from the bell's unread count (a launcher-badge
  plugin; Samsung supports it).

**User decision (2026-11-02):** leave it. DESIGN-SPEC §7.2 now says the
launcher badge counts tray notifications and the bell counts unread
alerts.

## 76. One `p` event gives two sound notifications about 21 s apart **(found at the S9-2 Note 10 checkpoint)** — RESOLVED in S10 (2026-11-02)

A high MTH1 load raises PRESSURE_PEAK at once and LOAD_CONCENTRATION
about 21–26 s later (its window). Each posts its own notification with
sound, so the patient hears two alerts for one cause. This is per spec:
each code notifies (DESIGN-SPEC §11.9). Options:
- keep it;
- post the second one silently when it is the same foot and zone within
  a few minutes;
- group them as one notification.

**User decision (2026-11-02):** within 2 minutes of a foot notification
for the same foot, post the next one silently. It is still shown in the
tray. Do it in S10, with a test. The 2 minutes go in `thresholds.json`
(rule 12), and DESIGN-SPEC §11.9 is updated with it.

**Done in S10 (report 041):** `NotificationQuietWindow`
(`mobile/lib/notify/quiet_window.dart`) in `AlertNotificationService`. With
sound on, a foot alert notification raised within `alerts.quietNotifyMin`
(2, both `thresholds.json` copies, `version` 1) of the last one that
**sounded** for the same foot goes on the silent channel and is still
posted (user decision at plan approval: counted from the last sounded one).
Timed by the alerts' own `atMs`; per foot; in memory (after an app restart
the next alert sounds). Tests in `test/notify/alert_notification_test.dart`.
DESIGN-SPEC §11.9 and decision 32; DATA-CONTRACT addendum row.

## 77. A refused side shows as "disconnected by user" in the BLE log **(found at the S9-2 Note 10 checkpoint)** — OPEN, minor — after study (S10 sort)

When "เชื่อมต่อเท้าซ้าย" first reached the right board and refused it by
its side byte (rule 8), the event log line read "disconnected by user".
That is misleading in a diagnostic log. Log the refusal reason
("wrong side") instead. Log text only; behaviour is correct.


## 78. The real right board runs a self-test sketch, no BLE **(found in SR-1, report 042)** — OPEN: FW-1

The hardware team's right board, on its own ESP32 USB-Serial/JTAG port,
runs a hardware self-test: at boot it checks an MPU6050 (0x68, PASS) and a
64 GB SD card, then prints a 16-channel `MUX raw ADC` table every second.
It never advertises. So it cannot send v1.6 data, and none of report 042's
BLE checks could run. At rest every mux channel reads 319–1247 (not near 0),
and C05 ≈ C06 within ±3 ADC in 99 % of readings. The chip is unknown: the
ROM banner is printed before the USB port comes up.

**User plan (2026-11-09, agreed with the hardware team):** each side writes
its own v1.6 firmware; the first to pass is used on both insoles. Ours is
FW-1 (`firmware/insole/`, report 043). Flash only after the user confirms
the hardware team agreed to overwrite their sketch.

## 79. The hardware team's left board (INSOLE-L-001, firmware 1.6) does not pass v1.6 **(found in SR-1, report 042)** — OPEN, for the hardware team

Reached by mistake in SR-1 (only START/STOP sent). **Do not connect to it
again unless the user says the hardware team agreed.** Report 042's
labelled section has the details. Blockers:
- the calibration JSON is cut off at 511 bytes, so the app refuses the
  insole (`calibrationNotJson`); writing `b` as `-1` instead of `-1.0000`
  would fit;
- every channel has `offset_adc` 4000 and the same `a`/`b`, so every
  reading would be 0 kPa.

Issues:
- ch0 ≈ ch1 and ch4 ≈ ch5 (98 %);
- the saturated flag is set on every packet;
- t0 steps of 161 ms in 45/561 and a clock of +819 ppm;
- the temperature period is 30,015 ms;
- the battery is a constant 100 % / 4100 mV.

Correct:
- 232-byte packets, seq from 0 with no gaps, 6.25 Hz;
- the IMU works;
- temperature v2 is 32 bytes / count 8;
- status changes are notified.

## 80. On first connect the app binds the first matching insole it sees **(found in SR-1, report 042)** — CLOSED in S10b (report 046)

`FootFinder.find` (Connection) tries boards with the service UUID one at a
time: first those already seen (most recently seen first), then any whose
advert arrives while no attempt is running; signal strength plays no part,
and boards not seen in the last 3 s are skipped. It takes the first whose
`foot_side` matches, or a
board of this foot that cannot stream. Nothing checks which board it is.
After that the app sticks to that address. So a spare board or another
team's insole within range during the first connect can be bound instead
of the study's own: in SR-1, `INSOLE-L-001` was in range at −80 dBm. The
identity shows only on Researcher › Diagnostics (`cal <device_id>`) and in
the capture sidecars. Options (they can combine):
- a procedure: only the two study boards powered while connecting, then
  check `cal` on Diagnostics (no code);
- show the calibration `device_id` on Connection and on the Researcher
  readiness card;
- a Researcher setting with the expected `device_id` per foot; any other
  board is refused (rule 8 style);
- try candidates by signal strength;
- refuse a calibration whose `device_id` ends in `-TEST` (FW-1's test
  board) for `SI-` captures, so a test board can never record study data.

**Closed (S10b, user decision at plan approval 2026-12-02, option C):**
each foot binds one board at pairing (BLE address + calibration
`device_id`); a bound foot tries only its address, and a board at that
address with another calibration id is refused before START
(`ProblemKind.otherBoard`). Researcher › **แผ่นรองเท้าที่จับคู่ไว้** shows
both boards and has **จับคู่ใหม่** per foot (shows the found id; "ไม่ใช่
แผ่นนี้" skips it); Diagnostics shows the binding; every sidecar records
both boards' calibration ids and addresses. The patient's disconnect
keeps the binding (it only stops the reconnect at start). A calibration
id ending in `-TEST` is refused for `SI-` captures. The Note 10's
existing address-only binding records its id at the next connect.

## 81. The calibration JSON must fit in 512 bytes **(found in SR-1, report 042)** — RESOLVED in the contract (2026-11-09)

A GATT value holds at most 512 bytes. The Appendix C 8-channel example is
594 bytes as printed (478 compact), and `INSOLE-L-001`'s read stopped at
511. Appendix C item 4 now says: send it compact (no spaces or newlines),
at most 512 bytes. Both firmware tracks must follow it; FW-1's acceptance
checks it (`compare.py`). Still open in the contract (spec review, report 042):
nothing limits the digits in the numbers. Compact, the 8-channel test
vector is 492 bytes (20 spare), so fitted per-sensor `a`/`b` written with
long decimals could overflow. A rule like "at most 4 significant digits
for `b`, integers for `a` and `offset_adc`" would settle it; this needs the
user's OK as a contract change.

**S11 (6 channels):** the 6-channel example is 381 bytes compact, and
FW-1's stored digits give at most 481 bytes even with a 32-character id
(`test_calibration.cpp`), so our firmware always fits. Firmware that
writes long decimals could still overflow; the digit rule stays open for
the hardware team's track.

## 82. The Safe banner line breaks inside "เกินไป" **(found at the S11-2 Note 10 checkpoint)** — RESOLVED in S10b (report 046)

My feet › Pressure, Safe banner (`my_feet_copy.dart`): the line
"ยังไม่มีจุดใดรับน้ำหนักมากเกินไป" is plain text, so at the user's text
scale (1.3) on the Note 10 it wraps as "…มากเกิน / ไป", although
"เกินไป" is in `thaiWords`. The title "แรงกดกระจายดีทั้งสองข้าง" wraps as
"…ทั้งสอง / ข้าง" (a word boundary; "ทั้งสองข้าง" is not in the table).
Unchanged since S10, so not an S11 regression. Fix in S10b with the
expert's text: run the banner lines through `keepTogether` and extend the
line-break guard to them (report 045).

**Resolved (S10b):** title and line go through `keepTogether`
("ทั้งสองข้าง", "น้ำหนัก", "เกินไป"); the guard checks them at every app
text size × phone font 1.0 / 1.3 from a 320 dp phone, with a control
showing the +7 text did split.

## 83. Foot-check reminders on the Note 10 appeared all at once, hours late **(found at the S11-2 Note 10 checkpoint)** — RESOLVED by procedure in S10b (report 046)

After 1.0.0+7 was installed (2026-11-27) the app was not opened until
2026-12-01 23:32. At that start the tray held the reminders for 29 Nov,
30 Nov and 1 Dec, all posted at 23:32:57, the moment the process started;
the next one was scheduled for 2 Dec 16:22 (`inexactAllowWhileIdle`, window
+1 h). So the 1 Dec 16:22 reminder did not show at 16:22–17:22. The likely
cause is Samsung's battery management holding an unused app's alarms (the
app had not been opened for 4 days), but this was not proven: just before
that start Claude had run `am force-stop` on the app (report 045), which
removes alarms rather than delivering them, and the reminder plan never
schedules a past time. Check in S10b: leave the app unopened past one
reminder time and see whether it fires (`dumpsys alarm`,
`dumpsys notification`); if Samsung holds it, decide whether the study
procedure asks volunteers to open the app daily or to exempt it from
battery optimisation (a phone setting, so the user's call).

**Investigated (S10b, report 046 §B7, read-only adb on 2026-12-02):** the
2 Dec 16:22 reminder (alarm window to 17:22) was posted at 22:20:57 while
the app was not open (last closed 01:09, opened 23:18). `dumpsys
deviceidle` shows the phone in deep idle from 16:18:15 to its next
maintenance window at 22:18:15 (6 h, `max_idle_to`); the screen was off
15:10–23:18; the app's standby bucket went to RARE (`reason=p`, adaptive
battery's prediction) at 16:18. The alarm (`inexactAllowWhileIdle`) was
held to that window. The app scheduled it correctly; the 1 Dec case was
clouded by the force-stop. Not an app bug, so no code change. Options for
the user (phone setting or procedure, not code): (a) accept (a reminder
can arrive hours late on an idle phone); (b) ask volunteers to exempt the
app from battery optimisation (Settings › Apps › SmartInsole › Battery ›
Unrestricted); (c) exact alarms (`SCHEDULE_EXACT_ALARM`, policy review;
not requested, per the user).

**Decision (user, 2026-12-05):** option (b). The study Note 10's
SmartInsole battery setting is set to Unrestricted by the research team
(volunteers use the study phone); STUDY-CAPTURE step 0. No code change, no
exact-alarm permission.

## 84. Android's auto-group header shows the reminder's camera icon over foot alerts **(found at the S11-2 Note 10 checkpoint)** — OPEN, minor — after study

With 4 or more of the app's notifications in the tray, Android bundles
them under its own summary (id 2147483647), whose small icon is the
reminder's camera. Each foot alert inside still shows the footprints
icon and "SmartInsole". Setting an explicit `groupKey` per channel (alerts
vs reminders) would give foot alerts their own footprints header.

## 85. The FOOT_CHECK_FINDING title leaves "ดู" alone on its line **(found while recording the expert-review clips, 2026-12-02)** — RESOLVED in S10b (report 046)

Foot-check finding result (opened from the Alerts list): the title
"พบสิ่งที่ควรให้แพทย์ดู" wraps as "พบสิ่งที่ควรให้แพทย์ / ดู" on the
emulator (1080 px, Thai, font scale 1.0) at the app text size "ใหญ่"; at
"ปกติ" it fits on one line, so it shows at the larger sizes (and on
narrower phones). Fix in S10b: keep "แพทย์ดู" (or "ให้แพทย์ดู") together
through `keepTogether` and add the title to the line-break guard at every
text size.

**Resolved (S10b):** "แพทย์ดู" is in `thaiWords` and joined in
`FootCheckCopy.foundTitle` and the Alerts list title; guarded at every
text size.

## 86. A foot-check finding saved without photos still talks about photos **(found while recording the expert-review clips, 2026-12-02)** — RESOLVED in S10b (report 046)

A finding saved answer-only (no photos; the sample alert's check) shows
"ควรทำ: ไปพบแพทย์หรือพยาบาลภายใน 1–2 วัน และนำรูปที่ถ่ายไว้ไปให้ดู" in
the Alerts list and on its result screen, and offers "ดูรูปที่บันทึกไว้".
Fix in S10b (user, 2026-12-02): a finding without photos must not tell the
volunteer to show photos and must not offer "ดูรูปที่บันทึกไว้"; the
expert reviews the photo-free wording.

**Resolved (S10b):** a finding whose check has no photos now (saved
answer-only, or photos past 30 days) says "ไปพบแพทย์หรือพยาบาลภายใน 1–2 วัน"
(draft for the expert, Appendix A) in the Alerts list and on Something
found, and Something found shows "ดูรูปที่บันทึกไว้" only when the check
has photos. Saved's general photo-history button is unchanged.

## 87. PTI detail can show the measured value equal to the threshold **(found while recording the expert-review clips, 2026-12-02)** — RESOLVED in S10b (report 046)

`PRESSURE_PTI` detail › ดูตัวเลขละเอียด showed "ค่าที่วัดได้ 80 kPa·s
เฉลี่ยต่อก้าว" and "เกณฑ์ 80 kPa·s เฉลี่ยต่อก้าว": the alert fires above
the threshold, but both round to the same whole number. Fix in S10b
(user, 2026-12-02): show a decimal where rounding would make them equal,
or say "above the limit" explicitly. Check the other codes' measured vs
threshold lines for the same rounding.

**Resolved (S10b):** PEAK, WATCH, PTI, LOAD_CONCENTRATION and the ΔT row
add a decimal (up to 2) until the shown value is above the shown
threshold; past that the value reads "มากกว่า {threshold}". Boundary
tests in `alert_view_test.dart`. Checked the other codes: DEVICE_LOST
rounds minutes up (always above), BATTERY_LOW and ASYMMETRY_PEAK show no
threshold row.

## 88. How many pressure sensors the FSR insole has is unconfirmed **(found in S10b)** — OPEN — hardware team (user to confirm 6 per foot)

The docs said "the insoles keep their 8 Velostat pads" (S11). S10b
replaced "Velostat" with thin-film FSR (user, 2026-12-02) but kept the
count of 8 as written, without the material. Whether the FSR build also
has 8 sensors (6 read) or only the 6 read sites is for the hardware team
to confirm; the app reads 6 either way.

## 89. FSR range: 200 kPa is past the FSR 402 datasheet's force range, and the pull-down decides where the ADC saturates **(found in S10b, report 046 §C9)** — OPEN — bench test when an FSR is wired

Datasheet estimate only (generic FSR 402-style part, Ø 12.7 mm): 200 kPa
is about 25 N, past the ~20 N force range (≈158 kPa). With 1 kΩ the
divider reaches the C3's 2.45 V flag only near 460 kPa, so 200 kPa reads
(about 2.1 V, ~2,600 counts) but where the FSR's response flattens; with
3.3 kΩ it saturates near 66 kPa and with 10 kΩ near 16 kPa, so neither
can reach `watchKpa` 75 / `alertKpa` 200. The bench test (report 043 §8)
decides; no threshold change without the user.

**Plan (user, 2026-12-05):** the user runs a 1 kΩ bench test at 75 and
200 kPa (puck on the active area, loaded with bottles) once an FSR is
wired.

## 90. A participant's non-capture data stays on the phone after Delete from phone **(found in S10b, report 046 §C10)** — RESOLVED by procedure in S10b

Delete from phone removes the session folder and its capture-tagged
alerts only. Temperature readings, daily summaries (30-day retention),
untagged alerts (30 days), the quiet-standing baselines (kept until
replaced or cleared), foot checks and photos (30 days), the name in
Settings, and a staged export copy (if the export script's removal was
answered "no") stay. "Clear app database (test data)" removes all but
the capture-tagged alerts, the capture folders and the export folder.
Decide whether the study procedure runs the clear between participants.

**Decision (user, 2026-12-05):** run "Clear app database (test data)"
after each participant, only after export, `load_capture.py check` PASS,
backup and Delete from phone (STUDY-CAPTURE, Export step 6). The clear
never touches settings (binding, sound, name…). The greeting name stays
"อาสาสมัคร" for every participant, never a real name (IRB: codes only;
STUDY-CAPTURE step 0).


## 91. A reconnect scan that runs longer than 30 min never finds a board that comes on later **(found at the S10b Note 10 checkpoint, report 046 §6, 2026-12-05)** — RESOLVED in S10b, build 1.0.0+9 (report 046); the on-phone long-wait check moves to SR checklist item 18

The app was started at 02:51 with both boards off. Its reconnect scan
kept running, unchanged, for 4 h. At 06:48 the bound right board was on
and advertising (seen by the laptop), but the scan had returned 0
results (`dumpsys bluetooth_manager`: "Forced Filter(1) 0/0 results",
14 332 s). Android downgrades an app's BLE scan that runs longer than
30 min to opportunistic. Background and foreground did not restart it.
Turning the phone's Bluetooth off and on did (streaming 2 s later).
Study impact: opening the app before switching the insoles on, and
switching them on more than 30 min later, leaves both feet unconnected
with no message. Fix: restart the shared scan before 30 min (for
example every 25 min) while a bound foot is still searching; fake-clock
test. Until fixed: switch the insoles on before opening the app, or
toggle Bluetooth.

**Fix (S10b, commit 0e68400, build 1.0.0+9):** `BleHub` restarts the
shared scan every 25 min (`scanRefreshAfter`) while any owner still needs
it, through the same start limiter (at most 4 starts per 30 s, always
filtered by the service UUID); it stays stopped once no foot searches.
`FakeBleCentral.downgradeAfter` reproduces Android's 30-min downgrade; the
test with a board switched on 4 h later fails without the refresh
(`LinkSearching`) and passes with it. On the Note 10 the long-wait check
was stopped by the user after 16 min (2026-12-05), before it could show
the 30-min case: SR checklist item 18.

## 92. Model A study run, when the study data exists **(found in ML-1, report 047)** — PARTLY DONE: interim N=10 run in ML-2 (report 049); the final-N re-run is BACKLOG 99

The ML-1 pipeline (`tools/model/`) has run only on SYNTHETIC and
REHEARSAL data, whose numbers say nothing about real gait. When the SI-
sessions are exported: `load_capture.py check` on every session (a
session without a trial-00 baseline cannot be used), then
`uv run tools/model/train_loso.py <study folder> --seeds 1,2,3` (about
2.5 h on the laptop; about twice that if the walking filter triggers the
sensitivity run), read `windows.md` first, then `summary.md`, then
`export_model_a.py --from-run`. The exported files stay outside git until
the consent form and IRB are checked (mobile/CLAUDE.md).

## 93. ML-1 spec gaps written down **(found by the ML-1 spec review, report 047 §5)** — OPEN — decide before the thesis tables

DATA-CONTRACT §7 is silent on these; the pipeline does the following:
(a) a fold's Min-Max includes the inner validation subject (only the
held-out subject is excluded; decision 4a); (b) `--rehearsal-baseline`
bypasses the baseline function, for TEST- codes only; (c) the 10 MB size
limit is checked as 10 MiB; (d) the rules replay restarts at each trial
and does not model the app's `usable`/stale snapshot check (gap-free runs
stand in for it). Write the chosen reading into §7.1/§7.5 when the
contract is next touched.

## 94. A trained Model A has never run on a phone **(found in ML-1, report 047)** — PARTLY DONE in S13 (1.0.1+11, report 051): the masked re-export runs and passes its check on the emulator; the Note 10 figure waits for the S13 checkpoint

The app is frozen at 1.0.0+9 and its release slot is empty. The export is
checked by `verify_export.py` (a Python mirror of the app's loader and
on-device check), and laptop TFLite inference takes 0.09 ms, but the
§7.5 phone figure (≤ 100 ms) and the drop-in itself need a separate
post-study build with the files in `mobile/assets/models/`. Whether to
make one is the user's decision.

## 95. Boards without battery measurement (255) refuse every `SI-` capture **(user, 2026-12-09; the hardware team's insoles, firmware `insole_ble_v17`)** — RESOLVED in S12, build 1.0.0+10 (report 048)

The +9 pre-check refused an `SI-` start on any foot reporting
`battery_pct` 255, and the hardware team's insoles always report 255 /
0 mV. S12 adds a per-session, per-foot researcher confirmation ("I
charged this insole's battery fully or measured it at ≥ 3.9 V just
now.") that lets the `SI-` start; the tick is saved in `session.json`
and every sidecar, `load_capture.py check` prints it as INFO, and
STUDY-CAPTURE keeps a battery log outside the app that each tick must
match. User decisions (2026-12-09): a foot's tick also clears when that
foot stops streaming, and a tick belongs to one subject code (1a); the
goldens plus the Note 10 checkpoint stand in for emulator screenshots of
the 255 state, since no mock preset reports 255 (2a).
(Numbered 95 because 92–94 are taken on the unmerged ML-1 branch.)

## 96. The walking gate rejects most windows of real walking **(found in ML-2, report 049)** — RESOLVED for ML-2 (user 2026-12-10, report 050) and for the app's model in S13 (1.0.1+11, report 051)

The window filter replays the app's step detector (summed load ≤ contactKpa
marks swing). On the study insoles the summed load rarely falls that low
during swing, so most gap-free windows of every gait fail the gate, and
they fail at different rates per gait. The ML-2 gate rule triggered, so a
no-gate sensitivity run exists (numbers in the local interim report only).
The frozen config keeps the gate. Changing it for the final-N run would
be a decision made on interim data; the same detector also decides when
the app runs Model A. Options: keep it; replace it with a different
walking test; or contactKpa per foot from the baseline. Decide before
BACKLOG 99.

**Decision (user 2026-12-10):** the gate is dropped from ML-2 v2. It
failed its own pre-registered criterion (≥ 80 % pass per gait); the
decision was made on that criterion, not on F1, and the interim no-gate
results had been seen before it. Still open: the app uses the same
detector to decide when Model A runs, so the deployed model and the
trained one see different windows until the app's detector changes
(post-study).

**S13 (user 2026-12-10, report 051):** the app runs the model on any
window with both feet touched (a sample above `contactKpa` on each foot),
not gated on the step detector; the rules keep it. Risk: BACKLOG 100.

## 97. App +10 cannot take a session baseline with the study insoles **(found in ML-2, report 049)** — RESOLVED in S13, build 1.0.1+11 (report 051)

`baseline_window.dart` refuses every right foot: the right insole has no
IMU, all-zero accel gives |a| = 0, and the movement gate reads that as
"moved" on the first row. Its all-or-nothing notLoaded rule also refuses
normal quiet standing on the left. Without both baselines
`gait_estimator.dart` falls back to the rules (`noBaseline`), so Model A
could not run in the app even if bundled (BACKLOG 94). ML-2 uses the
user's fallback rule (`baseline_v2.py`) on the laptop. A post-study app
fix would skip the IMU gate for a foot whose IMU reads all-zero and
remove low-load rows instead of ending the baseline. Also: the deployable
wrapper feeds masks = 1, so a field sensor failure reads as zeros.

Measured in report 050 (`verify_ml2_real.py`, numbers local): wherever
every FSR is valid, the exported model matches the training pipeline
exactly; on windows where training masked an FSR, the app-side input
(mask = 1, the channel counted in the foot's relative-pressure sum)
changes the output materially and often the class. Masked FSRs are
common on these insoles, so a post-study app build that wants Model A
needs mask inputs (a contract change) or working sensors.

**S13 (user 2026-12-10, report 051):** the app uses training's fallback
baseline rule (accepts all ten dev sessions, equal to `baseline_v2.json`
wherever training has a value) and live per-window validity masks into a
mask-aware re-export of the frozen weights (`model_input_v4.json`,
`[1, 100, 36]`); with the masks equal to training's, outputs match
within 1e-5 and the class matches on every dev window. Masks that
differ (training's whole-trial ranges, the live dead-channel rule) are
measured and reported locally, not tuned. Note 10 checkpoint pending.

## 98. Insole hardware faults found in the first ten sessions **(found in ML-2, report 049)** — OPEN — hardware team, before subject 11

List: `~/smartinsole-data/ml2/hardware_faults.md` (local, not in git).
In short:
- right IMU absent; left IMU intermittently all-zero
- left DS18B20s mostly read 0.0 in many sessions; right DS18B20s degrade
  in later sessions; every 0.0, 85.0 and negative reading is flagged
  "normal" (the firmware or app quality flag does not catch them)
- BLE link loss on both feet
- three FSR channels dead for whole trials
- R fsr0 changes scale between sessions (sensor or board change, which
  the user is confirming)
- R fsr2/fsr3, L fsr1 and the left heel FSR decline over the study

Updated list (user decision 6, 2026-12-10, report 050): the left heel
FSR fades across sessions and is not masked, so its low values enter
the model as data; the left DS18B20s are valid in only three sessions;
the app's baseline refuses the right foot in every session (BACKLOG 97).

Check, replace and recalibrate before subject 11.

## 99. Final-N run of the frozen ML-2 v2 config **(ML-2, reports 049, 050)** — OPEN — after the remaining subjects

Superseded procedure: report 049 §5 (v1 config, renamed folders, manual
digest checks). For v2 (report 050 §4):
1. Extract the new export read-only.
2. `verify_inputs.py`.
3. Build at NEW paths (`clean_v1-final/`, `clean_v2-final/`,
   `ml2/baseline_v2-final.json`); do not rename or touch the interim
   folders, which the lock re-hashes. `make_clean_v2.py` with the same
   spec, extended only by mask ranges for the new sessions, decided
   before looking at any results; then `baseline_v2.py`.
4. Write a data manifest (clean_v2, baselines, index) and run
   `final_ml2.py check --data …`, then `final_ml2.py final --data …`
   from the tag **`ml2-v2-frozen`** (commit d06fccb):
   `git worktree add ../smartinsole-ml2-final ml2-v2-frozen`, and run
   both commands from there. A later main changes `load_capture.py`
   (S12, PR #44), which the freeze hashes, so `load_config` refuses
   there. Do not move or re-create the tag.

App work after the freeze (S13 app fix, user 2026-12-10): branch from
main after PR #45, so the collection app keeps the S12 battery check.
It must not change any file the frozen v2 config hashes
(`train_ml2.FROZEN_FILES`). After it, confirm that
`final_ml2.py check` still passes in a worktree at the tag.

`final` refuses unless the pinned final config and lock match, the
tree is clean, and the ten development participants' inputs are
byte-identical to the lock. It runs PRIMARY holdout (train on the
development participants, test on everyone else) and SECONDARY LOSO on
all N plus G2, and logs every run in `models/frozen/final-runs.jsonl`.
If the development participants do not rebuild identically, stop and
decide; do not edit the lock. Cite only runs in the ledger.

No tuning against final-N results.

## 100. The app's model labels quiet standing **(found in S13, report 051)** — OPEN — thesis limitation, no change planned

Since 1.0.1+11 the model runs on any window with both feet touched, not
only while the step detector sees walking (user decision 2026-12-10, the
detector misses most real walking on the study insoles). Quiet standing
with both feet loaded therefore gets a gait label, though training saw
only walking trials. The Gait tab is advice only and never a risk level
(rule 11). Options after the study: a walking test that works on these
insoles, or an "unknown" output trained on standing windows.

## 101. An all-zero IMU counts as walking **(S14, report 052)** — OPEN — thesis limitation, no change planned

The walking gate of `PRESSURE_PEAK` is the mean of | |a| − 1 g | (contract
§8.3.2). A foot whose IMU reads all zero gives 1 g, far above the limit,
so it always counts as walking, and the 200 kPa alert can fire while the
person stands. S14 changed no rule; it only removed a planned banner line
that would have been untrue for these feet.

## 102. The insoles' kPa is not calibrated **(S14, report 052)** — OPEN — hardware, needs insole calibration

The load on one foot often never falls to `steps.contactKpa` (10 kPa)
during walking. This one cause made the old kPa-coloured map red and
keeps the step detector, and with it the rule-based gait result, from
counting steps (see 96). The share colours hide only the first effect. A
share still depends on the sites being comparable with each other, so a
site that reads too high also takes too large a share.
