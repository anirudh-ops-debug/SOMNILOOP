# SomniLoop V2 — Batch 2: microarchitecture

This increment adds three new Python files and does not change the legacy detector,
classifier, dashboard, or model. Requires only existing NumPy/SciPy and Sleep-EDF.

## Run (PowerShell at V2 project root)

    $py = '.\.venv\Scripts\python.exe'
    & $py -m pytest -q somni_finish/test_micro_v2.py
    & $py -u -m somni_finish.scan_micro_v2 --start 30600 --seconds 900

For a longer development scan on the same participant:

    & $py -u -m somni_finish.scan_micro_v2 --start 27000 --seconds 10800

Only participant 00 is permitted by the scan CLI. The final test cohort must remain
uninspected while we develop the detector and policy. Both scans export events.csv
and summary.json under reports/somniloop/v2_micro/<record>_<start>_<seconds>.

## Method and interpretation

* Each channel is analysed independently at 100 Hz. One-second input chunks are
  processed using causal stateful filters; timestamps of threshold crossings are
  recorded on the sample grid. The result becomes available no earlier than the
  end of the enclosing chunk. Filter and envelope delay are not compensated.
* Spindle candidates use a third-order Butterworth sigma bandpass (11–16 Hz), a
  trailing 200 ms RMS envelope, and an adaptive threshold derived from the median
  and MAD of past clean one-second envelope summaries. A 4 microvolt minimum,
  1.6x median and median + 3 scaled MAD are engineering starting settings, not
  normative thresholds. After crossing, hysteresis closes the event below 65%
  of its onset threshold. Completed 0.5–2 s bursts with estimated zero-crossing
  frequency 10–17 Hz are retained. Events spanning chunks are tracked once.
  The envelope/zero-crossing test is a morphology proxy, not a full spindle scorer.
* Slow-wave candidates use a causal 0.5–1.25 Hz bandpass and complete cycles
  between downward zero crossings. The candidate must last 0.8–2 s, have a
  negative peak of at least 15 microvolts in magnitude and peak-to-peak amplitude
  of at least 40 microvolts. No cortical up-state or prospective phase trigger
  is inferred. Slow-wave candidates share the startup calibration gate.
* EEG-only quality screening checks finite values, amplitude, flatline and jumps
  including chunk boundaries. Artifacts reset filter/event state, and subsequent
  warm-up excludes unreliable outputs; a seek resets calibration as well.
  EOG/EMG are not used in this new detector yet. The original detector is unchanged.
* No expert annotations are passed to the candidate detector. Offline scans attach
  reference stages retrospectively to complete events, and report approximate
  event counts per minute of ready channel exposure by stage. Stage-boundary
  events are marked mixed/unscored; event counts across the channels must not
  be added as unique physiological events. No reference spindle or slow-wave
  annotations exist here; stage distribution is a consistency check, not an
  event-level sensitivity or precision estimate.
* A completed candidate is observed evidence, not a cue opportunity by itself.
  Batch 3 will separately check the most recent available predicted stage,
  event timing, quality, and a software cooldown. No cues are emitted here.

## Verification

Seven synthetic unit tests passed in the development environment. Real EDF
scan results, performance and detector thresholds are not verified locally
on the presentation laptop. Do not claim improved clinical accuracy from these
engineering tests. No memory, nightmare, or treatment outcome is assessed.
