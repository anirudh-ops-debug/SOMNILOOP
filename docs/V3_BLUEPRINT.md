# SomniLoop 3.0 — Sleep Assist research blueprint

## Isolation
V3 is based on the V2 development commit ac7c33b. V2 and the hosted cloud branch remain independent. The new server is local only; it does not alter V2 routes or deploy configuration. No hardware is needed for the first lab.

## Launch
From a separate Git worktree, use the existing V2 Python interpreter. Synthetic mode requires FastAPI/Uvicorn only. EDF replay additionally requires the original config.json, dataset and frozen V2 reports/models copied into the new worktree. Keep the dataset at its existing absolute path; adjust the copied config if it used a relative path.
- python -m unittest somni_finish.test_sleep_assist_v3 -v
- python -m uvicorn somni_finish.v3_server:app --host 127.0.0.1 --port 8003
- Open http://127.0.0.1:8003

## Experimental policy
V2 disturbance candidate + usable EEG + recent predicted sleep stage and score >= .65 -> three consecutive flagged updates -> virtual audio for at most 10 recording seconds -> observe for five consecutive flag-free updates or 20 seconds -> 30 s cooldown. Missing context, discontinuity or poor signal aborts an active virtual intervention. These are conservative engineering test choices, not clinically validated thresholds. Candidate flag clearance is not proof of sleep recovery. Synthetic scenarios are explicitly fabricated; EDF replay never plays automated audio and cannot respond to sound. The optional synthetic-only browser chord is not music therapy; gain is digital, not measured sound level.

## Proposed hardware architecture (not built)
Battery-powered research-grade EEG acquisition headband / certified isolated acquisition device -> timestamped samples and quality metadata -> vendor SDK or LSL adapter -> buffered and validated stream -> V2-compatible signal processing and staging -> V3 policy -> supervised audio controller -> separate measured response analysis.
Use a certified acquisition product rather than connecting DIY mains-powered electronics to people. ESP32 is an optional communications controller, not a direct EEG amplifier. Do not attach electrodes to people until electrical safety, isolation, ethics, and supervision requirements are met. Electrode montage and sampling rate changes require new validation; do not assume a frontal headband is equivalent to Fpz-Cz/Pz-Oz.

Proposed interfaces: device_id, sequence, monotonic timestamp, sampling rate, channel labels, units, sample array, quality flags. Reject duplicate/out-of-order blocks, detect dropouts, check unit scaling, and disable output on transport loss. Audio hardware must have an independent stop, volume cap, verified sound-pressure measurement, and no automatic escalation. No patient control endpoint exists in this prototype.

## Validation roadmap
1. Unit test stable, clearing, persistent, artifact, awake/stale, discontinuity scenarios.
2. Compare V3's virtual decisions on prerecorded EDF against independently reviewed disturbance evidence; no causal response claims.
3. Build a mock hardware adapter and perform disconnected/invalid packet tests.
4. Bench-test isolated acquisition and audio on a phantom or dummy load. Develop an ethics-approved protocol before any human feasibility testing.
5. Evaluate false-positive rate, cue-induced arousals, response windows and user experience against an appropriate control condition. No PTSD diagnosis, nightmare detection or treatment claim.

## Audio Studio (V3 only)
Four original 24-second procedural loops: Stillness (piano-like), Midnight Rain (filtered noise), Weightless (pads), Quiet Horizons (bells). No external service or track downloads. Manual preview supports 10, 30, 60 or 300 seconds; local audio is decoded in-browser (20 MB / 10 min limit) and never uploaded. Local tracks play once, not looped. Synthetic 1x automatic triggers remain capped at 10 seconds; EDF is always silent during replay. All output uses gentle fades, a capped digital gain, and immediate manual stop with a short fade. Digital gain is not calibrated SPL. Audio event metadata is included in JSON; it is not evidence of actual audible delivery or clinical effect.

Run pure audio synthesis checks with Node if installed: node somni_finish/test_v3_audio.cjs.
