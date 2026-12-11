# 053 — Final N: the clean_v1 QC rebuilt from RAW, signal-only QA of the first new batch

Branch `work/final-clean-v1-script` from main `a4cc1d5`.

**No study numbers here**, as in reports 049–052. That covers subject codes,
per-trial statistics and anything a model produced. They are in
`~/smartinsole-data/ml2/final-qa-11-16/`. **No model has seen any data from
the participants after the first ten.** The final run waits until every
participant's data is in.

## 1. Decisions recorded (user, 2026-12-11)

1. "Train the new participants" means the frozen final run only: train on the
   ten development participants with the frozen config and test on every new
   participant; LOSO on all N is the disclosed secondary result. No retraining
   on all participants for evaluation. A deploy-only model, trained on all
   participants with the unchanged frozen config, may follow the final run,
   with no evaluation claim.
2. v2 is primary and v3 secondary. Both roles were already written in report
   052 §1.1 (commit 493a289, pushed before the v3 development run), so they are
   not re-named.
3. Recruitment closed on 2026-12-11. Planned final N = 20 (10 development +
   10 new). One code in the new range was never assigned (it is verified
   against the exports in §4). The first new batch (five participants) is in.
   The last five have been recorded but not yet exported. **The final runs once, on all participants.**
4. **Pre-commitment**, written before any final run into both final ledgers
   (`final-runs.jsonl`, `final-runs-v3.jsonl`, `data_sha256: null` so the
   runners' "earlier run on this data" check ignores it). Both runners parse
   the ledgers.
5. Cleaning for the new participants: a script with the interim QC's fixed
   thresholds, accepted only if it reproduces the interim clean_v1 on the
   first ten. Never re-derive a threshold from new data.
6. Masks for the first new batch: approved. The rule is now written in the
   spec: **mask a whole-trial zero channel only when the gait cannot explain
   the zero** and the fault persists over consecutive trials. Toe walking
   loads the hallux, so a mostly-zero hallux there was masked in the
   development data. Heel walking unloads it, so the mirror case in the new
   batch is kept.
7. One new participant's rotated-foot trial was recorded as in-toeing, against
   the out-toeing-only protocol (the researcher's choice). The frozen config
   drops it, and `final_ml2.py` lists it, so that participant counts with four
   gaits. It is a **protocol deviation**.

## 2. `tools/model/make_clean_v1.py` (new)

The interim clean_v1 came from outside the repo (`Data_Cleaned.zip`). No
tool here could produce the same QC for new participants, and
`make_clean_v2.py`, `index.csv` (`completed_walk`, `rotation`) and the
fsr5 restore all start from it. The script reimplements the README's rules
with its fixed thresholds:
- ADC ceiling: ≥ 3900 on the left, ≥ 3895 on the right heel.
- Extreme kPa: ≥ 1000 kPa with the saturation flag, and the 17-sample
  proximity rule.
- Isolated excursion: ≥ 250 kPa and ≥ 4×.
- Temperature: outside 15–45 °C, a 5 °C jump then return, and non-normal
  quality.
- IMU: all six axes zero, or an axis at the int16 rail.

**Acceptance.** On the RAW export of the ten development participants, all
150 files are byte-identical to the interim clean_v1:
- 68 trial CSVs;
- `index.csv`;
- `qc/flagged_ranges.csv`, `summary_by_reason.csv` and `review_retained.csv`;
- 77 sidecar copies.

`verify_inputs.py` passes. Only the README is not produced. The script was
committed (ed7c209) **before** it ran on any new participant.

Details the README leaves open were fixed by matching the interim copy, not by
looking at new data:

| detail | as implemented |
|---|---|
| excursion with a blanked neighbour | the neighbour disqualifies the run. Inside a run, a ceiling sample counts at its raw value, while an extreme-kPa sample disqualifies |
| excursion run of two | at least one sample carries the saturation flag |
| temperature jump neighbours | the adjacent readings of the same file as recorded, both inside 15–45 °C |
| temperature "back near the earlier level" | `TEMP_RETURN_C` = 2.5 °C. Any value in (1.81, 4.81) reproduces the interim copy. On the new batch the ends of that interval differ by at most one temperature cell. **Temperature is not a model input** |
| flagged range | adjacent rows of one side, same connection and columns and reason, no missing packet, step ≤ 30 ms |
| `review_retained.csv` | every channel whose ADC is 0 over a side's whole recording |

The temperature tolerance is the only number that is not in the README. It is
reported as a limitation of the reimplementation.

## 3. Folders

- The real new batch is in `~/smartinsole-data/raw-real-11-16/`, as the zip
  and its SHA-256, extracted read-only.
- The earlier synthetic set for the same code range was renamed
  `raw-final-11-20-SYNTHETIC/`. Nothing in the repo, the two frozen tags,
  `models/frozen/` or `ml2/` referred to its old name. The final runners take
  their paths only from the `--data` manifest, which will name the real
  folders.

## 4. Signal-only QA of the first batch

| check | outcome |
|---|---|
| manifests (size + SHA-256) | all match |
| `load_capture.py check` (tag and main give identical output) | only the failure kinds of the development data: left BLE link loss, missing packets, short trials, the app baseline refusal (BACKLOG 97) |
| a channel stuck at the ADC ceiling | none |
| IMU | right all-zero as before. One session has right IMU data for part of its first two trials |
| temperature screen | most sessions below the 80 % validity bar. Descriptive only |
| ADC ≤ 5 for > 98 % | does not reproduce the development masks by itself: it also fires on gait-explained zeros. Hence the rule in §1.6 |
| attempts | one participant has a stopped first attempt in two trials. The completed second attempt is used (frozen rule: valid and `completed_walk` = 1) |
| unassigned code | no file, folder or reference in any export. The codes jump across the repair gap. A never-exported session on the phone cannot be ruled out from the laptop |
| `make_clean_v2.py` trial run with the draft spec | masks land as approved. The heel restore count equals the heel-ceiling count clean_v1 blanked. A trial only: the final clean_v2 is built once, from all participants |

**Calibration constants.** Every trial of every session so far has the same
`a`, `b` and offset for all six channels on both feet. The device ids,
firmware and boards are also the same throughout. The user reports two sensor
repairs, one between the 8th and 9th participants and one across the
unassigned code. **No recalibration is recorded after either repair**: the
app kept converting ADC to kPa with the pre-repair constants. The per-session
table is in `ml2/final-qa-11-16/calibration_constants.md`. This is a
limitation for absolute kPa. The model's relative-pressure input is less
exposed, but not immune.

## 5. Next

When the last five participants' export arrives:
1. Check their codes against the plan (expected five, no gap or duplicate).
2. Run the same QA, attempt table and mask proposal, and stop for approval.
3. Build clean_v1 for all 20 at new paths with this script. The ten
   development participants come out byte-identical, and the lock re-checks
   that. Then build clean_v2 with the final spec, and `baseline_v2`.
4. Write the data manifest.
5. Run `final_ml2.py check`/`final` from tag `ml2-v2-frozen`, then
   `final_ml3.py` from `ml3-v3-frozen`, once.
