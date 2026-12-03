# SomniLoop V2 — integrated research replay

Launch from V2 only: `.\.venv\Scripts\python.exe -m uvicorn somni_finish.research_server:app --host 127.0.0.1 --port 8001`. Open `/research`. Existing `/` and `/v2` (if installed) remain unchanged.

## Pipeline
One second of two-channel 100 Hz recorded EEG is passed to the original spectral/quality engine, the causal microarchitecture candidate detector, and the aligned 30-second classifier. The frozen selected model is hash-checked. Full policy uses the latest completed stage (not future expert labels), uncalibrated score >=0.65, age <=29 s, candidate type, quality, provisional 3 s post-spindle wait, 8 s expiry and 30 s engineering cooldown. Spindle opportunities: N2/N3; slow-wave opportunities: N3. NeuroGuard is monitoring only. Brief tones are demo feedback at 1x, not learned TMR stimuli. The original V1 logic remains separate.

## Verified by the team's supplied development report
SC4001E0-PSG, 30600–31500 s, 900 s. Legacy 27 cues, 16 outside proposed stage policy; event-only 24/5; stage gate 12/0; full 11/0 (8 sigma, 3 delta). Mean joint scan latency 10.78 ms, p95 18.61 ms. These are development-recording results, not clinical or unseen-cohort evidence. The previous model also produced 11/0 with full policy. The final held-out staging metrics must come from `v2_staging/test.json`, not this scan. No event ground truth, memory outcome or PTSD annotation exists in Sleep-EDF. Counts of events are channel-specific candidates. No phase-targeting validated. No therapeutic sound frequencies established.

## Demo and checks
Run `python -m somni_finish.verify_research` to compare each integrated eligible cue with the saved Batch 3 CSV. It prints real times; use them rather than inventing a timestamp. Start at 30600 for identical calibration. At 5x/10x cues are visual only; use 1x for automatic demo audio. In Model & validation show actual split, final test if present, ablation and timestamp table. Pause at a cue to inspect stage age, event evidence and thresholds; stop/export. Check physical speaker and projector separately. Browser retains 300 recent frames; backend retains session log until export. `suppressed` in inherited export is the number of withheld updates with a visible candidate/pending indicator, not count of distinct events. No performance claim until local checks finish.
