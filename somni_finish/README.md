# SomniLoop and NeuroGuard

This folder runs inside the existing SOMNILOOP project, next to config.json and .venv. The project-level config.json selects the PSG and matching hypnogram. settings.json in this folder sets the processing and rule parameters. The supported acquisition mode is Sleep Cassette at 100 Hz, two EEG channels, one-second updates. This prototype replays recorded physiology and simulates feedback. The recording cannot respond to a cue.

## Windows runbook

Open the SOMNILOOP folder in VS Code and select Terminal → New Terminal. Extract the ZIP into the project root. The command below should print True.

    Test-Path .\somni_finish\server.py

Keep this terminal open. Define the interpreter once per terminal.

    $py = '.\.venv\Scripts\python.exe'
    & $py -m pip check
    & $py -m pytest -q somni_finish/test_system.py

Expected with the previously linked Sleep Cassette pair: ten passing tests. Nine use synthetic engineering signals or fixtures. One verifies real EDF sampling, window shape and annotation overlap. If an import is missing, run the following in this environment and rerun the tests.

    & $py -m pip install -r .\somni_finish\requirements.txt

Generate the first feature tables and plot.

    & $py -m somni_finish.feature_check
    Invoke-Item .\reports\somniloop\five_minute_band_trends.png

Expected for SC4001E0: 112 and 592 channel-window rows. The second interval starts at 30600 s, near the verified transition to stage 1. Actual usable counts vary. The CSV stores empty power values during exclusions. EEG is in microvolts, PSD in square microvolts per Hz, and integrated power in square microvolts. Overlapping bands need not add to 100%.

Exercise the shared pipeline without the UI.

    & $py -m somni_finish.run --start 30600 --seconds 90

Expect 90 one-second updates, initial buffering/warm-up, calibration on 20 clean windows per channel, a summary, and an export folder. This command runs without pacing. Each rolling window uses only samples up to the printed decision time. A window ending at 30605 spans [30600,30605). A new session or seek resets the causal filter, baselines and simulation clock.

Start the web application.

    & $py -m uvicorn somni_finish.server:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000 in Edge or Chrome. If port 8000 is occupied, use --port 8001 and the corresponding URL. Keep the terminal open. Select an SC record, start second and speed. Start/reset opens a new session. Pause/resume preserves filter and refractory state. Change speed on the next start. Stop & export saves one CSV and one JSON, even if there are zero cues. Closing the browser saves an interrupted session on disk. Use a single local playback tab for the demo.

Waveforms show the most recent five seconds. The chart labels indicate channel and raw/filtered trace. The browser keeps the most recent 120 updates visible. The session log retains every update. The timeline shows the reference stage behind each window endpoint. Hover on Detector markers to inspect decisions. Suppressed updates include the proposal and suppression reason. Each session directory is under reports/somniloop. CSV fractions (fields relative_*) are 0–1. The UI displays percentages. JSON includes a browser audio log. Browser callbacks confirm software scheduling/completion only. Audible output also depends on OS volume and speakers. At 2×, 5× and 10× automatic cues are visual only. At 1× enable audio by checkbox. Manual previews and automatic audio share a wall-clock cooldown. The default audio gain is low. A scheduled cue interrupted by closing a tab may have only a scheduling acknowledgement. Save after the sound ends to capture its completion.

## Validation

The split is declared in evaluate.py. SC participant 00 is development, 01 and 02 validation, and 03 and 04 final test. Both available nights of a participant use the same split. The program discovers matching PSGs in the configured PSG's directory and demands the named participants. If only one pair was copied into data/raw, point config.json to the full extracted sleep-cassette folder's first pair before using this evaluator.

    & $py -m somni_finish.evaluate development --seconds 120
    & $py -m somni_finish.evaluate validation --ablate
    & $py -m somni_finish.evaluate test

First command is a wiring check. Short prefixes can contain only wake and little usable data. Full recordings and seven ablation variants can take substantial CPU time. A progress line reports each recording hour. Finish tuning on validation, fix settings.json, then run the frozen test once. Keep the output JSON with the recorded settings and configuration hash. Click Load evaluation results on the dashboard. No metric is shipped precomputed.

For each complete 30-second recording-clock epoch, only five-second windows wholly inside that epoch enter voting. Exclude movement, unscored, and mixed reference intervals. Stages 3 and 4 are the positive class. Wake, REM, 1 and 2 are negatives. Require at least half of the possible windows to be eligible; a strict majority of eligible delta-rich votes makes a positive epoch. Report epoch coverage and abstentions alongside conditional metrics. Cooldown affects cue counts independently of EEG decisions. For a correct positive epoch the reported first-positive delay measures recording seconds from that epoch's start to its first positive window. This measure and computational processing latency answer different questions. The confusion matrix uses [[TN, FP],[FN, TP]]. Precision or recall is null when its denominator is zero. The dashboard's disturbance score is a weighted engineering index. EEG sigma enrichment is a spectral candidate; spindle event accuracy requires spindle annotations.

The engineering summary measures processing latency (EDF chunk read through decision), process CPU use over elapsed wall time, and end-of-session resident memory. It excludes network and speaker latency. For paced playback compare adjacent recording timestamps (exactly one second) and the selected speed. Test audio with speakers while awake. Do not apply cues to sleeping participants.

## NeuroGuard research evaluation

The REM-like path uses low Delta, theta/alpha balance, EOG variability, relative EMG envelope and recent sleep-like EEG. These are provisional proxies. Sleep-EDF stage labels alone cannot validate arousal events, nightmares, PTSD status, treatment benefit, or REM identification by this proxy.

The PhysioNet 2018 arousal challenge is a candidate for a separate validation cohort. It requires a new montage/channel adapter, verified reference event semantics, and restriction to the scored time mask. CAP annotations label cyclic alternating pattern phenomena; using them requires a CAP-specific target definition. Neither dataset has been fed through this adapter here.

A segment-level scorer is provided for independently prepared expert reference onsets and predicted episode onsets on the same continuously scored interval. Each CSV has a column onset_s in seconds from that interval's start. Exclude unscored intervals before matching and never join times across participants. One prediction matches one reference within ±5 s; remaining predictions are false alarms. Use separate counts by recording before pooling. The session converter groups contiguous decision updates into episodes.

    & $py -m somni_finish.onsets --help
    & $py -m somni_finish.arousal --help

No expert arousal scores are reported for SC4001.

## Team handoff

Keep Git at the project root. Ignore .venv/, data/, reports/, *.edf, *.part, config.json (machine-specific data paths), __pycache__/ and .pytest_cache/ in the root .gitignore. Commit the somni_finish folder, root ignore file and existing requirements-lock.txt. Check git status before committing. Each person clones the repository, opens it in VS Code and creates a Python 3.12 environment. Their local config.json must refer to their own files. A teammate without data can run the included first-pair downloader after installing packages.

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
    .\.venv\Scripts\python.exe -m somni_finish.download_pair

For a new repository, use git init, git add somni_finish .gitignore requirements-lock.txt, git diff --cached --stat, then git commit -m "Add SomniLoop replay and evaluation". Publish via VS Code Source Control → Publish to GitHub and select your team's intended visibility. Other teammates use Git: Clone in VS Code and paste the repository URL. Assign one owner each for data/engine, run/server, index.html, and evaluate/tests. Each teammate creates a feature branch, commits their owned changes, and opens a pull request. Run tests after merging.

The engine interface is Engine.update(end_second, two_channel_chunk_in_uv, eog_chunk_in_uv, emg_envelope). It returns channel quality, spectra, thresholds, decisions and arbitration reason. The WebSocket uses JSON commands start/pause/resume/stop/audio and messages start/frame/saved/error. All stimuli are centralized through simulation eligibility and browser audio gating.

## Judge demo and AI log

Show the first transition by starting SC4001E0 at 30600 s, then point out the reference change at 30630 s. Stage labels are sent to the visualization; the engine interface never accepts them. Compare Delta and Sigma, show the quality and agreement fields, pause, resume, stop, and open both exports. A quiet interval with no eligible cue is a valid result. Demonstrate the audio separately with the labelled preview. Explain which timing numbers were measured, name the held-out participants, and report only metrics from actual local runs.

For the team AI-use log, record date/time, request, generated files, human reviewer, verification command, observed result, changes made, and unresolved limits. Mark the code as AI-assisted. Check event-specific disclosure rules against the organizer's supplied instructions.

## Five-stage SomniLoop classifier

From the project root on Windows, use Python 3.12:

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
    .\.venv\Scripts\python.exe -m somni_finish.download_pair

For five-stage training, place the Sleep Cassette PSGs and matching hypnograms
for participants 01 and 02 alongside the configured PSG. The first-pair
downloader supplies the demonstration recording only.

    .\.venv\Scripts\python.exe -m somni_finish.five_state
    .\.venv\Scripts\python.exe -m pytest -q somni_finish/test_system.py
    .\.venv\Scripts\python.exe -m uvicorn somni_finish.server:app --port 8000

Open http://127.0.0.1:8000. The classifier predicts Awake, N1, N2, N3 or
REM after each complete 30-second epoch. Participant 01 is used for training
and participant 02 for evaluation. Adaptive cueing runs separately.
