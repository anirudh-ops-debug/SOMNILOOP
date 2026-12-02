# SomniLoop 2.0 — Increment 1

## Architecture and provenance

Original source: https://github.com/anirudh-ops-debug/SOMNILOOP (master, 29 November 2026). The V2 presentation layer uses the original `Recording`, `Engine`, `LiveStages` and `Session`. No existing source files, settings, model artifacts or data are replaced by this increment. The new API is `somni_finish/v2_server.py`, the browser presentation layer is `v2.html`, `v2.css`, `v2.js`, and `test_v2.py` contains three integration tests. Original server and dashboard remain available at `/` on the V2 server or independently on the untouched prototype laptop folder.

## Run

From `D:\Projects\SOMNILOOP-V2`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q somni_finish/test_system.py somni_finish/test_v2.py
.\.venv\Scripts\python.exe -m uvicorn somni_finish.v2_server:app --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001/v2. The app serves its Plotly bundle locally, so it needs no internet after dependencies and recordings are installed. The original dashboard remains at http://127.0.0.1:8001/.

## Engineering explanation

The EDF loader reads two EEG channels at 100 Hz; one second supplies 2×100 samples. The original engine evaluates the most recent five seconds every second, after warmup and calibration, with signal quality, spectral, agreement and cooldown gates. The independent ExtraTrees classifier consumes a full recording-aligned 30-second epoch (2×3000 samples) and outputs a five-stage estimate. Expert intervals are reference labels, aligned by EDF header timestamps, not cue-engine inputs. A prediction for [a,b) becomes available at b. The selected frame shows the latest completed prediction available at that moment, not a future prediction. The expert card uses the same interval. The synchronized chart also displays the reference timeline including known upcoming annotations; those are not used for cue decisions.

V2 separates activity state, proposal, eligible cue, and scheduled browser audio. Unlike the original continuous-tone visualization, this increment uses a short 0.66-second demonstration tone only on new eligible events at 1× speed when audio is enabled. Manual preview is independent and is not evidence of an automatic cue. Frequencies (400/600/220 Hz) are demo labels, not physiological or therapeutic stimulation frequencies. The original continuous behavior remains in V1. Demonstrate only with awake listeners at low volume.

## Evidence and known limits

- Historical AI log: demo `SC4001E0-PSG.edf` at 30600 s, delta cue events at 30627 and 30657 s, withheld disturbance proposal at 30643 s. Must reproduce locally; never substitute the historical events for actual measurements.
- Original five-stage model trains on participant 01 and evaluates on participant 02; no broader generalization claim. Actual metrics read from `reports/somniloop/somniloop_five_state/evaluation.json`.
- Browser retains at most 300 frames, plus recent completed epochs. Full expert annotations and original server-side export rows remain in memory. Backend long-session memory remains an open engineering task. Older raw waveform frames are not retained in exports.
- Recording discovery uses the original configured Sleep Cassette directory and SC filename convention; Sleep Telemetry is not supported by this loader.
- Missing expert reference permits playback with absent labels in V2. Missing model permits cue-only playback. A corrupt model or recording may still fail to open; error is displayed. If browser connection drops, reload after restarting service.
- PTSD/nightmare detection and therapeutic efficacy are NOT validated. Sleep-EDF replay cannot respond to cues. Demo tones do not implement targeted memory reactivation.

## Local acceptance checklist

1. All existing and new tests pass; record version and actual output.
2. Start `SC4001E0-PSG.edf` at 30600 s, 1×, strict agreement enabled. First predicted stage should be available no earlier than 30630 s if model and signal valid. Compare cue times to historical log and record deviations.
3. Select a timeline moment or use the scrub slider. Confirm EEG evidence, cue explanation and stage refer to the selected decision timestamp. Follow live returns to latest frame.
4. Pause/resume, then stop; download CSV/JSON and inspect contents. Switch to another compatible recording, check new session/reset.
5. Open model page and verify actual confusion matrix, coverage, precision, recall and F1. Verify separate rule validation report if generated.
6. Check manual preview and automatic cue on physical speakers. At accelerated replay automatic audio stays silent. Verify projector contrast and fonts in room.
7. Measure performance on the presentation laptop, including observed UI responsiveness; report no unmeasured performance claims.

## Next increment

After the UI passes, freeze V1/V2 baseline results, train a broader participant-wise classifier with explicit train/validation/test separation and compare the same evaluation cohort. Add contextual decision logic behind a separate experimental mode, rather than modifying original rules silently. Choose actual demo segments from exported logs.
