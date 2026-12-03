# SomniLoop V2 Batch 3 — stage-aware simulated cue policy

Original engine and original trained model stay unchanged. This module uses the Batch 2 causal event candidates and a completed, recording-aligned stage estimate from either the original model or the frozen Batch 1 selected model. No expert labels reach the decision function. Expert stages are added after a decision for descriptive evaluation only.

Run from the V2 root with the V2 virtual environment:

```
python -m pytest -q somni_finish/test_cue_v2.py
python -m somni_finish.scan_cue_v2 --model v1 --start 30600 --seconds 900
python -m somni_finish.scan_cue_v2 --model v2 --start 30600 --seconds 900
```

Use v2 only after Batch 1 freezes a selected model. The hash is verified. Reports are separate by model. Longer development scans are permitted on participant 00 only. Do not tune on final test participants.

## Policies

- legacy: original engine cue events (includes exploratory calming cue).
- event_only: individual candidate events, shared quality checks, 30-second engineering cooldown.
- stage_gate: adds latest completed stage (age 0–29 recording seconds) and uncalibrated maximum class score >= 0.65. Spindle candidates eligible in N2/N3; slow-wave candidates eligible in N3 only by conservative design.
- full: adds a 3-second wait since most recent completed spindle candidate and 8-second candidate expiry. These are provisional engineering parameters, not validated physiological timing or actual phase targeting. Slow-wave candidates have completed by availability; the policy does not target upstates. Pending opportunities are cleared on quality failure, stage rejection or active cooldown. Simultaneous candidates are prioritised deterministically; channel counts are not unique physiological events.
- NeuroGuard: original disturbance flags are exposed for monitoring only, no automatic calming intervention.

All modes are replay-only: no speaker output. Reports contain reasons and eligible cue timestamps, expert stage at decision time, candidate start/end/availability, model score, and joint processing latency. Stage-policy disagreement is measured relative to the proposed stage whitelist, not a clinical false-positive rate. No event-level accuracy, memory improvement or PTSD efficacy can be claimed. The selected stage estimate describes the preceding epoch; transitions within the current epoch remain a limitation. Batch 4 must connect the policy to the dashboard and verify actual browser audio separately.
