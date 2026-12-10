# Study day: research capture on the phone

How to run one volunteer session with the phone app and get the data onto
the laptop. The procedure follows the IRB-approved proposal **doc 03**.
Where `docs/SmartInsole_TestProtocol_v1.md` differs, doc 03 wins (see
BACKLOG 32). **One phone only** (user decision 2026-10-31, BACKLOG 63):
there is no laptop fallback. If the phone fails in the middle of a
session, stop and reschedule that participant inside the IRB window
(1–30 Nov): `docs/STUDY-FALLBACK.md`.

Built in S4C (`docs/reports/027-flutter-capture.md`). Code:
`mobile/lib/capture/`. Tools: `tools/capture/`.

**Study build: 1.0.0+10, frozen** (1.0.0+9 was frozen on 2026-12-05,
report 046; the user reopened it once for S12, the battery manual check,
report 048). Check Settings › เกี่ยวกับแอป reads "1.0.0+10" before each
participant. SHA-256 of the installed APK: see report 048. There will be
no other build: the alert and advice text
is the draft text, and the thresholds are as shipped. Each insole is
accepted for the study against DATA-CONTRACT v1.7 Appendix C
"Acceptance" before its first participant.

## IRB rules the app enforces

- **Subject codes only.** The code field accepts `SI-001` to `SI-999`
  (study) or `TEST-001`… (rehearsal) and nothing else. There is no name
  field and no free text anywhere in the flow.
- **Coded data only** (doc 03): sex, an age range (never an exact age),
  foot length per foot, and room temperature. For an `SI-` code **all are
  required** (doc 03 records the room temperature every time). Start
  stays disabled, with a "Required for SI- codes: …" line, until every
  field is filled and valid. `TEST-` codes keep them optional.
- **Inclusion (doc 03):** age 21–30, so the age-range choices are
  21–25 / 26–30. For an `SI-` code, a foot length outside 25.5–27.5 cm
  (shoe size 42) blocks Start with "Does not meet the inclusion
  criteria". `TEST-` codes take any value.
- **Data stays on the phone** in the app's private storage until you
  export it. The export copy goes to the app's own external folder, which
  other apps can't read (Android 11+). It is removed from there after the
  laptop copy passes its checks.

## Before the volunteer arrives

0. **Study-day kit:** the phone charged, a charged power bank, a spare
   USB cable, and a new USB cable for the left board (the old one dropped
   the board 4 times in S9-2). Turn the **notification volume** up, not
   only the ringer: foot alerts sound on the notification stream. Before
   the first participant, check that one test foot alert is heard: a `t`
   on a simulator board, **outside a capture** (alerts during a capture
   post no notification), then wait for the TEMP_DELTA notification
   (about 1 min). The previous participant's session is exported and its
   laptop copy passed `load_capture.py check` (see "Export"); do not start
   a new participant before that.
   **Insole batteries and the battery log (every participant; S12):**
   charge **both insoles fully** before each participant, or measure
   each battery at **≥ 3.9 V** with a multimeter just before the
   session. The hardware team's insoles (firmware `insole_ble_v17`) do
   not measure their battery: they report `battery_pct` 255 / 0 mV, the
   app shows "battery not measured (USB/255)", and an `SI-` capture
   starts only after you tick, for each such foot, **"I charged this
   insole's battery fully or measured it at ≥ 3.9 V just now."** in the
   pre-check (step 4). Write one line per participant in the **battery
   log**, kept with the study records (paper or the study spreadsheet,
   never in the app or this repo):

   | Subject code | Time | Method | Left V | Right V | Checked by |
   |---|---|---|---|---|---|
   | SI-001 | 2026-12-10 09:05 | charged full / multimeter | 4.05 | 4.02 | (initials) |

   Method is "charged full" or "multimeter"; the voltages only when
   measured. **Every ticked confirmation in the app must match a log
   line** (same code, a time just before the session's start), and
   `load_capture.py check` prints "battery checked manually (L/R)" for
   each such session so the two can be compared. The tick is never
   remembered: each new session asks again.
   **Battery (once, on the study Note 10; S10b, BACKLOG 83):** Settings ›
   Apps › SmartInsole › Battery › **Unrestricted**. Otherwise Android's
   adaptive battery and deep doze can hold the daily foot-check reminder
   for hours (seen 2 Dec: due 16:22, shown 22:20). Volunteers use this
   phone, not their own, so this is set once by the research team; check
   it is still Unrestricted after any phone update.
   **Greeting name (IRB: participant codes only):** the app's greeting
   name stays **"อาสาสมัคร"**. Never type a participant's real name
   into it. The between-participants clear does not reset it, so check
   it still reads "อาสาสมัคร" before each participant.
1. Phone charged. Sound on, media volume up: the cues play on the media
   stream, so they still sound in silent mode. Do Not Disturb off.
2. Both insoles charged to **at least 80 %**. The pre-check blocks
   anything lower, with no way around it. An insole that reports no
   battery level (255, "USB") is charged fully or measured ≥ 3.9 V and
   written in the battery log (step 0) instead.
3. Connect the left and the right insole: Settings (gear, top right of
   Home) → **เชื่อมต่อแผ่นรองเท้า** → **เชื่อมต่อเท้าซ้าย**, then
   **เชื่อมต่อเท้าขวา**. Each card turns green ("เชื่อมต่อแล้ว"). An
   insole connected before is reconnected on its own at app start.
   **Board binding (S10b, BACKLOG 80):** each foot is bound to one board
   (BLE address + calibration `device_id`) at its first pairing, and the
   app connects only that board from then on; another board of the same
   foot is never tried, and a board at the bound address with another
   calibration id is refused before it streams. Check the bound boards on
   Researcher › **แผ่นรองเท้าที่จับคู่ไว้** (and on Diagnostics, line
   "bound"): the ids must be the study boards'. To change a foot's board
   (a wrong board bound, or the old one is retired): switch every other
   insole of that foot off, then Researcher › **จับคู่เท้าซ้าย/ขวาใหม่**
   → **จับคู่ใหม่**, check the id it shows, and press **ใช่ ใช้แผ่นนี้**
   or **ไม่ใช่แผ่นนี้** (skips that board and searches again). The
   patient's **ยกเลิกการเชื่อมต่อ** only stops the reconnect at app
   start; the binding stays.
4. Settings → under **สำหรับผู้วิจัย**, press and hold **ส่วนผู้วิจัย**
   for 2 seconds. Researcher opens (S8B). Under **เก็บข้อมูลวิจัย**, all
   three checks must be green: both connected, battery ≥ 80 % on both,
   and at least 49 samples/s per foot over the last 10 s (it reads
   "(กำลังวัด)" for the first 10 s). Then **เริ่มเก็บข้อมูลวิจัย** opens
   Research capture, unchanged. Under **1 · Pre-check**, both feet must
   be green: streaming, battery ≥ 80 %, firmware and calibration read.
   For an `SI-` code the pre-check also refuses a board whose
   calibration id ends in `-TEST` (S10b), and a board that does not
   measure its battery (`battery_pct` 255; the row reads "battery not
   measured (USB/255)") until its manual battery check is ticked: a
   checkbox under that foot, **"I charged this insole's battery fully
   or measured it at ≥ 3.9 V just now."** Tick it only after the
   battery-log line is written (step 0). Each foot with 255 needs its
   own tick; the time of the tick is saved in `session.json` and every
   sidecar of that session. The ticks clear when any session opens (new
   or resumed), when you leave the screen, and when that foot's board
   changes; a foot's tick also clears when that foot stops streaming, and
   a tick belongs to one subject code (ticked before a code is typed, the
   first valid code claims it; any other code clears it). They are never
   carried to the next session. A real battery level below 80 %
   has no tick: charge the insole. `TEST-` rehearsals accept a 255 board
   and a `-TEST` board; for them the tick is optional and recorded if
   ticked (S12). The readiness card shows "USB" for 255 and lets it pass,
   so the rehearsal can start.
   (**ส่งออกไฟล์** opens the same screen even when a check fails, for
   exports, resume and the test-data clear.)
5. **Record the app version and build** in the participant's session log:
   Settings → **เกี่ยวกับแอป** → **เวอร์ชัน**, e.g. "1.0.0+1 ·
   รุ่นทดสอบงานวิจัย" (version + build number). The build number shows
   that the frozen study build was used. If it differs between
   participants, note it and tell the study lead before going on.

## The session

1. **2 · New session**: type the subject code, then sex, age range, both
   foot lengths and the room temperature (all required for `SI-` codes). The box below shows the gait
   order for this session (normal first, the other four random) and the
   antalgic pain side (odd code = left, even = right). Tap **Start
   session**. The screen stays on from here until you leave the session.
2. **Calibration (30 s standing still):** ask the volunteer to stand still
   with weight on both feet, then tap **Start recording**. It stops on its
   own. Trial 00 is also each volunteer's Model A baseline (DATA-CONTRACT
   §7.1, BACKLOG 74): when it is saved, the screen shows
   **Baseline (30 s standing): OK**, or **Baseline failed** with the foot
   and the reason (packets lost, the insole reconnected, a TARE, the
   volunteer moved, not standing on the insole, part marked invalid,
   shorter than 30 s), and "Redo trial 00 now, while the volunteer is
   here". Do that: training uses the newest valid trial-00 attempt that
   passes, and a volunteer with none has no baseline. A trial that ends up
   to 0.1 s short (`baselineToleranceSamples`, a board clock a little slow
   against the phone) still passes. Nothing is
   blocked; the line is only information. A `TEST-` rehearsal's 10 s
   calibration says "Baseline not checked" instead.
3. **For each of the 5 gaits**, in the order shown:
   1. Demonstrate the gait. For antalgic the screen shows the pain side;
      for rotated foot, pick in-toeing or out-toeing first (required).
   2. Tap **Start practice (30 s), then record**. Practice is not recorded.
      Recording (3 min) starts by itself when practice ends. Use **Record
      now, no practice** only for a redo.
   3. Put the phone in your pocket and walk beside the volunteer.
4. **While recording**, nothing reacts to a short touch, and Back is
   blocked. The only controls are two **hold-for-2-seconds** buttons:
   - **Mark invalid** / **Valid again**: hold when the volunteer leaves the
     instructed gait, and hold again when they are back in form. Those rows
     get `valid = 0`.
   - **Stop early**: ends the recording now. It is saved as
     `stopped_early` and stays valid; the analysis decides later whether
     to use it. Press Redo if you want a full recording.
5. **Foot alerts during the session** post no system notification and
   never interrupt a trial; a tap on an old notification in the tray
   does nothing while the session screen is open. Between trials (the
   Ready and Saved screens) a grey line shows them: "Alerts this
   session: 2 (no notification) · latest TEMP_DELTA L 16:12". They are
   in the export's `alerts.csv`.
6. **Cues** (sound + vibration), so you don't need to look:

   | Cue | Sound | Vibration |
   |---|---|---|
   | Practice starts | two low beeps | two short |
   | Recording starts | one high beep | one |
   | 10 s left | two beeps | two |
   | Recording ended | three beeps | two long |
   | A foot's link lost (repeats every 5 s) | three low beeps | four short |
   | Link back | one high beep | one short |

   Holding **Mark invalid** confirms with the "10 s left" cue; **Valid
   again** confirms with the "link back" cue.

7. **After each recording**, the screen shows samples per foot and any
   gaps. Rest is open-ended (doc 03); the rest clock is only for your
   information.
   - **Next** when the volunteer is ready.
   - **Redo this trial** if it went wrong (a gap, wrong gait, stopped
     early). The old attempt is **kept**, marked invalid (`redo`), and the
     trial is recorded again as attempt 2.
8. After the last gait, the summary shows every trial. Any done trial can
   still be redone from there.

**If the app closes mid-session**, open Settings → hold **ส่วนผู้วิจัย**
for 2 s → the
session under **3 · On this phone** → **Resume**. A recording that was
running is kept, marked `interrupted`, and that trial must be recorded
again.

## Alerts during the session (S7)

Every alert the app raises **while this session's screen is open** (any
phase: calibration, a trial, rest or the summary) is tied to the session
by its time stamp, never by the subject code. It goes into the export as
`alerts.csv` and is deleted from the phone with the session.

- **Do the warm-compress step (doc 03) with the session open**, so its
  `TEMP_DELTA` alert lands in this session's `alerts.csv`. An alert raised
  after you leave the session screen is not part of the export.
- The app counts a temperature difference as an alert when it is
  **above** 2.2 °C on two readings in a row (readings come every 30 s).
  Doc 03 counts a warm-compress event as qualifying at **≥ 2.2 °C** on
  the reference thermometer. The two differ only at exactly 2.20 °C; the
  analysis uses doc 03's definition for qualifying events.
- **`PRESSURE_PTI` is not expected to fire during data collection.** It
  is the mean per-step pressure-time integral over the last 60 minutes of
  walking, and the trials are 3 minutes each, so a session never builds
  that window up. Its evaluation relies on the unit tests
  (`mobile/test/rules/alert_engine_test.dart`), not on study data. A
  `PRESSURE_PTI` row in a study export would be unexpected and worth a
  look.
- The same alert (code + foot + zone or site) is raised at most once per
  30 minutes, so a second warm compress within 30 minutes on the same
  foot and site gives no second row.

## Clearing test data before the study (S6B)

Testing the app on the study phone leaves rows in its database: alerts,
temperature readings, daily summaries, foot checks and (since S9)
quiet-standing baselines. Clear them once,
before 2026-11-12, the study start (SR checklist):

1. Disconnect both insoles first (Settings → **เชื่อมต่อแผ่นรองเท้า** →
   **ยกเลิกการเชื่อมต่อ** on each foot; they are then not reconnected at
   the restart, and stay bound to their feet, S10b). While an insole is connected the app keeps
   writing temperature readings, so a reading can land between the clear
   and the restart (seen in S6B: one row).
2. Settings → hold **ส่วนผู้วิจัย** 2 s → **ส่งออกไฟล์** → Research
   capture.
3. Scroll to **4 · App database (test data)** → *Clear app database
   (test data)*. The button is disabled while a session screen is open.
4. The first confirmation says what goes, and how many capture sessions
   on the phone keep their alerts. *Continue*, then *Clear*.
5. The result lists what was removed. Close the app from Recents and
   open it again, so the alert engine starts clean.
6. Settings → hold **ส่วนผู้วิจัย** 2 s → **Diagnostics** (Storage
   card): "alerts N" must equal "capture-tagged N", and
   both "temperature rows" lines read 0.

What it deletes: every alert **without** a capture stamp, every
temperature reading, daily summary and foot check, every quiet-standing
baseline, and the files in the foot-photo folder. What it never deletes:
alerts with a capture stamp (study data: they go only with their session,
through *Delete from phone*), the capture session folders, the export
folder, and **any setting** (checked in S10b: it works on the database
and the photo folder only): the board binding of both feet, the paused
flag, sound, text size, the reminder and its time, and the greeting name
all stay.

Why an in-app action and not adb: the study phone runs the release build,
which is not debuggable, so `adb shell run-as` cannot reach the app's
database. (On a debug build the equivalent is
`adb shell run-as th.ac.kmutt.smartinsole` and deleting rows with
`sqlite3`, which is not installed on stock Android; use the app action.)

## Export (right after the session)

1. Summary (the list icon at the top right, or the screen after the last
   gait) → **Export for USB (adb)**. The screen shows the folder it staged
   the files in.
2. Plug the phone into the laptop (USB debugging on), then:

   ```
   python3 tools/capture/export_capture.py --dest ~/smartinsole-data
   ```

   For each staged session the script:
   - pulls it and checks every file's SHA-256 against `manifest.json`;
   - runs the data checks (see below);
   - saves it to `~/smartinsole-data/<sessionId>/`, never overwriting a
     different copy;
   - asks before removing the staged copy from the phone.

   Add `--serial <id>` if more than one device is attached.
3. **Check it before the next participant** (one phone only, BACKLOG 63):
   `python3 tools/capture/load_capture.py check ~/smartinsole-data/<sessionId>/`
   must end in `PASS`. The export script already runs these checks; run
   it again on the saved copy and read the result before the next
   volunteer starts. If it fails, keep the data and tell the study lead.
4. **Back up** `~/smartinsole-data/<sessionId>/` to a second place (the
   protocol asks for two copies).
5. Only then: in the app, Summary → **Delete from phone**. It asks twice,
   and only works after an export.
6. **Between participants (S10b, user decision 2026-12-05):** only after
   steps 1–5 (export, `load_capture.py check` PASS, backup, delete),
   run *Clear app database (test data)* as in "Clearing test data"
   below (disconnect both insoles first, restart the app after). It
   removes the previous participant's untagged alerts, temperature
   readings, daily summaries, foot checks, photos and quiet-standing
   baselines, so the next participant records a new baseline (Researcher
   › "บันทึกค่ายืนนิ่ง 30 วินาที") before their capture. Then in Settings
   change **ชื่อที่ใช้ทักทาย** if it shows the previous participant's name:
   the clear does not touch settings.

## What the checks say

`python3 tools/capture/load_capture.py check <session folder>` prints one
line per check; `PASS` at the end means no FAIL.

- **FAIL**, in a valid attempt:
  - a 50 Hz step is more than 1 ms off 20 ms;
  - missing packets or a link loss;
  - a `completed` trial shorter than planned, or with fewer than 98 % of
    its samples;
  - labels inconsistent with the code (pain side, rotation, file names);
  - a planned trial with no valid attempt (when the session is done), or
    with two.
- **WARN**: stopped early, or segments marked invalid. These are fine,
  just shown.
- **INFO**: problems in attempts already marked invalid (e.g. a redone
  one).
- **INFO battery checked manually (L/R)** (S12): the researcher ticked
  the manual battery check for those feet (boards reporting 255). Never
  a FAIL; compare it with the session's battery-log line.
- **Trial 00 baseline** (S9-2, BACKLOG 74): OK names the calibration
  attempt training will use and its samples per foot; "no baseline" lists
  each valid attempt's failure. FAIL in a study session, INFO in a
  rehearsal (its 10 s calibration is shorter than the 30 s window).
  `python3 tools/model/preprocess.py baseline <session folder>` prints the
  baseline itself.
- **`alerts.csv`**: FAIL on an unknown code, a level that does not match
  its code, a zone / site / side that is not valid for the code, rows
  out of time order, or an alert from before the session was created.
  WARN when the file is missing (an export from before S7).

## Files (one session folder)

| File | Contents |
|---|---|
| `session.json` | Code, coded subject data, room temperature, `batteryManualCheck` per foot (`{"batteryManualCheck": true/false, "batteryManualCheckUnixMs": <tick time or null>}`, S12; absent before +10), trial order and seed, pain side, timings, calibration summary (resting kPa per channel; starting temperature per site = each foot's first normal-quality reading of that site in the calibration trial, so the two feet's values may come from readings up to 30 s apart; starting ΔT per site = left − right of those, null unless both feet have one), every attempt, exports |
| `<code>_<nn>_<label>_a<k>.csv` | One row per sample per foot: unix time, device time, side, connection session, seq, sample index, missing packets, flags, `valid`, raw ADC ×8, kPa ×8, accel g ×3, gyro °/s ×3, and on the first row after each temperature reading its time, °C ×8 and quality ×8 (`temp0_c..temp7_c`, `temp0_q..temp7_q`; site i = FSR i) |
| `<code>_<nn>_<label>_a<k>.json` | Sidecar: gait and model index, pain side / rotation, planned and actual duration, end reason, valid / invalid reason, marked segments, gaps, per foot calibration table (its `deviceId` is the board's identity), board BLE `address`, firmware, battery (`batteryStartPct`/`batteryEndPct`, 255 = no battery) and `externalPowerStart`/`externalPowerEnd` (S10b), `batteryManualCheck` (true/false) and `batteryManualCheckUnixMs` (the tick's time, or null; S12; absent before +10), counts, temperature readings, app version |
| `alerts.csv` | Export only: the alerts raised while the session screen was open, oldest first (header only if none). `at_ms` (unix ms), `code`, `level` (1–5), `patient_status` (what Home showed), `side`, `zone` (since S8D also a `TEMP_DELTA`'s site), `site` (only alerts stored before S8D: forefoot / heel), `temp_sites` (a `TEMP_DELTA`'s qualifying sites, `zone:deltaC:unixMs;…`), `measured_value`, `threshold`, `gait_class`, `gait_confidence`, `read_at_ms`, `details` (JSON) |
| `manifest.json` | Size and SHA-256 of every file (from the export) |

`nn` is 00 for calibration, then 01–05 in the subject's order. For
training, `load_capture.model_matrix(trial)` gives the 24 model channels
in `shared/model_input.json` order. It pairs the feet by the same rule
the app uses (`pairing` in that file) and drops rows marked invalid.

**Capture schema 3 (S11, 6 FSR + 6 temperature sites, DATA-CONTRACT
v1.7).** Every sidecar names its schema. Older files still load: schema 2
(S8D, 8 FSR + 8 temperature sites, 28-channel model rows) and schema 1
(before S8D: 6 FSR, forefoot / heel temperature, the 24-channel v1
layout). A schema-2 trial never gives schema-3 model rows, and a schema-2
trial 00 is refused as a baseline for a v1.7 insole (`wrongInsole`). A
session started on an older app and finished on the new one mixes
schemas; the loader reads each trial by its own schema. Clear test data
before the study starts, so study sessions are schema 3 only.

## Protocol deviations

Changes to the procedure or the app after the study started. The IRB's
own deviation log is kept by the researcher, outside the repo.

- **2026-12-10:** all study data (participants 1–20) was collected with
  app 1.0.0+10. App 1.0.1+11 (S13, report 051) is for app deployment
  only (baseline rule, FSR validity masks, model trigger) and was not
  used to collect study data. Its recording is unchanged from +10.
