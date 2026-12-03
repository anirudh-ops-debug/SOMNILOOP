# SomniLoop hosted research demo

Use the separate `somniloop-v2-cloud` branch. Run `python deploy/prepare.py` using the original environment on Windows; it verifies and copies the frozen models and selected nonpatient reports. This publishes model weights and reports if pushed to a public repository. Do not commit real patient recordings, passwords, or the local config. The public Sleep-EDF demo pair is fetched at build time and verified against the local file hashes.

Render native Python web service: build `python -m pip install -r requirements-cloud.txt && python deploy/bootstrap.py`, start `python -m uvicorn deploy.cloud_app:app --host 0.0.0.0 --port $PORT --workers 1`, health path `/healthz`, private environment variable `DEMO_PASSWORD` (16+ characters). Browser HTTP authentication username `demo`, password chosen by operator. One simultaneous WebSocket connection; close other tabs before starting. Local app remains unchanged. The demo uses one recording, exports are ephemeral, and this is not production patient-data hosting. If a model exceeds Git's limit, stop and arrange a separate artifact store. Use only public research data, not actual patient uploads. Model and reports remain unmodified except sanitizing the demo summary's original local path in the copied file.

Data: Sleep-EDF Database Expanded, PhysioNet, https://physionet.org/content/sleep-edfx/1.0.0/ , DOI 10.13026/C2X676, Open Data Commons Attribution License v1.0.

Build preflight: `bootstrap.py` now checks installed dependencies (`pip check`), EDF annotations, frozen artifact hashes, real V1/V2 replay, all 11 V2 cue timestamps, authenticated WebSocket replay, assets and exports. A failure stops the build. The test uses a subprocess-only random credential and does not alter the live password. Browser audio, actual Render runtime memory and external network access still require a live check.

Frozen JSON reports are restored to their original byte representation only if an LF/CRLF conversion exactly matches the original SHA-256. Model hashes remain byte-exact. `.gitattributes` prevents future line-ending normalization of copied deployment assets.
