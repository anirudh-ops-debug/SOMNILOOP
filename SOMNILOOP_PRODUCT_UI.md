# SomniLoop 2.0 — Unified product interface

This update replaces the four existing research interface files in the V2 project. The default `/` address redirects to `/research`. There is one user-facing interface with eight workspaces and a shared replay session. Legacy endpoints remain available for compatibility and recovery, not as product modes. No changes to the stage model, event detectors, cue policy, training, or dataset. No new packages, fonts, or CDN dependencies.

## Installation
Back up or commit all four target files first. Extract the archive into the V2 project only. Run the existing research integration tests and `python -m somni_finish.verify_research`. Launch `python -m uvicorn somni_finish.research_server:app --host 127.0.0.1 --port 8001`; open `http://127.0.0.1:8001/`.

## Acceptance checks
- Check the default root redirect, first-load state, no JavaScript errors, and offline asset loading.
- Replay SC4001E0 at 30600, V2 model, 10x. Verify the 11 known development events through 31470 and export. At 1x, manually preview and verify automatic sound on physical speakers.
- Verify shared time selection and follow live across all workspaces; inspect a spindle/slow-wave candidate, inspect cue audit, check record switching, pause/resume, validation report loading and exports.
- Inspect the 300-frame bound in browser memory; verify rendering performance on the actual projector/laptop.
- Verify missing model, missing reference, recording errors, and no-event state. Keep the existing V2 checkpoint available.

## Limits
Microarchitecture inspection overlays candidate intervals on the existing legacy-filtered waveform, not the detector's internal filtered trace or envelope. A candidate may lie outside the retained window. The cue audit reflects the full policy's early return sequence and marks subsequent conditions not evaluated. The model score is uncalibrated. NeuroGuard is monitoring-only. No claims of clinical efficacy, diagnosis, validated spindle accuracy, or readiness for clinical sale. Existing independent staging results and development-only cue reports remain unchanged.

## Verification at delivery
Node syntax, Python compilation, unique HTML IDs and JS static ID references, and navigation targets checked. Browser test could not execute due to browser environment navigation restriction; actual backend parity, browser behavior, audio and rendering performance must be verified locally.
