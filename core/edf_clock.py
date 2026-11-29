from datetime import datetime
from pathlib import Path


def edf_start(path):
    with Path(path).open("rb") as source:
        source.seek(168)
        date = source.read(8).decode("ascii").strip()
        time = source.read(8).decode("ascii").strip()

    try:
        day, month, yy = map(int, date.split("."))
        hour, minute, second = map(int, time.split("."))
        year = 1900 + yy if yy >= 85 else 2000 + yy
        return datetime(year, month, day, hour, minute, second)
    except ValueError as exc:
        raise ValueError(f"{path}: unreadable EDF date {date!r} or time {time!r}") from exc


if __name__ == "__main__":
    import json
    import mne

    cfg = json.loads(Path("config.json").read_text(encoding="utf-8-sig"))
    eeg_start = edf_start(cfg["recording"])
    ref_start = edf_start(cfg["reference"])
    offset = (ref_start - eeg_start).total_seconds()
    annotations = mne.read_annotations(cfg["reference"])

    with mne.io.read_raw_edf(
        cfg["recording"], include=cfg["eeg_channels"], verbose="ERROR"
    ) as raw:
        duration = raw.n_times / raw.info["sfreq"]
        print("MNE EEG start:", raw.info["meas_date"])
        print("MNE annotation origin:", annotations.orig_time)

    print("PSG header start:", eeg_start)
    print("Hypnogram header start:", ref_start)
    print("Offset in seconds:", offset)

    overlaps = []
    for onset, length, stage in zip(
        annotations.onset, annotations.duration, annotations.description
    ):
        left = max(0.0, onset + offset)
        right = min(duration, onset + offset + length)
        if right > left:
            overlaps.append((left, right, stage))

    if not overlaps:
        raise ValueError("No expert intervals overlap the PSG. Check the file pairing.")

    for left, right, stage in overlaps[:5]:
        print(f"{left:8.1f} to {right:8.1f} seconds | {stage}")
    print(f"PASS: {len(overlaps)} expert intervals overlap the EEG recording.")
