import json
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mne

ROOT = Path(__file__).resolve().parents[1]


def read_header(path):
    with path.open("rb") as file:
        header = file.read(256)
        date = header[168:176].decode("ascii")
        clock = header[176:184].decode("ascii")
        day, month, yy = map(int, date.split("."))
        hour, minute, second = map(int, clock.split("."))
        year = 1900 + yy if yy >= 85 else 2000 + yy
        start = datetime(year, month, day, hour, minute, second)

        count = int(header[252:256])
        record_seconds = float(header[244:252])
        labels = [file.read(16).decode("ascii").strip() for _ in range(count)]

        # Skip the fields between channel labels and samples per data record.
        file.seek(count * (80 + 8 + 8 + 8 + 8 + 8 + 80), 1)
        samples_per_record = [int(file.read(8)) for _ in range(count)]

    return start, labels, samples_per_record, record_seconds


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))
    psg = ROOT / cfg["recording"]
    reference = ROOT / cfg["reference"]
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)

    eeg_start, labels, samples, seconds = read_header(psg)
    ref_start, _, _, _ = read_header(reference)
    offset = (ref_start - eeg_start).total_seconds()

    print("Native channel sampling rates:")
    rates = {}
    for label, count in zip(labels, samples):
        rates[label] = count / seconds
        print(f"  {label:24s} {rates[label]:g} Hz")

    channels = cfg["eeg_channels"]
    for channel in channels:
        if rates.get(channel) != cfg["expected_eeg_hz"]:
            raise ValueError(f"Check native sampling rate for {channel}: {rates.get(channel)}")

    print("PSG header start:", eeg_start)
    print("Hypnogram header start:", ref_start)
    print("Clock offset in seconds:", offset)

    with mne.io.read_raw_edf(
        psg, include=channels, preload=False, verbose="ERROR"
    ) as raw:
        fs = raw.info["sfreq"]
        duration = raw.n_times / fs
        stop = min(raw.n_times, round(30 * fs))
        eeg = raw.get_data(picks=channels, start=0, stop=stop, units="uV")
        times = raw.times[:stop]

    annotations = mne.read_annotations(reference)
    intervals = []
    for onset, length, label in zip(
        annotations.onset, annotations.duration, annotations.description
    ):
        left = max(0, onset + offset)
        right = min(duration, onset + offset + length)
        if right > left:
            intervals.append((left, right, label))

    if not intervals:
        raise ValueError("No expert intervals overlap the EEG. Check the file pair.")

    print(f"Recording duration: {duration / 3600:.2f} hours")
    print("First five expert intervals on the EEG timeline:")
    for left, right, label in intervals[:5]:
        print(f"  {left:8.1f} to {right:8.1f} seconds | {label}")

    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(11, 5))
    for ax, channel, values in zip(axes, channels, eeg):
        ax.plot(times, values, linewidth=0.7)
        ax.set_ylabel(f"{channel}\n(uV)")
    axes[-1].set_xlabel("Seconds from recording start")
    fig.suptitle("SC4001 - First 30 seconds of recorded EEG")
    fig.tight_layout()
    fig.savefig(reports / "first_eeg.png", dpi=150)
    plt.close(fig)

    levels = {"4": 0, "3": 1, "2": 2, "1": 3, "R": 4, "W": 5}
    fig, ax = plt.subplots(figsize=(11, 3.5))
    for left, right, label in intervals:
        stage = label.removeprefix("Sleep stage ")
        if stage in levels:
            ax.hlines(levels[stage], left / 3600, right / 3600, linewidth=2)
    ax.set_yticks(list(levels.values()), list(levels))
    ax.set_xlim(0, duration / 3600)
    ax.set_xlabel("Hours from EEG recording start")
    ax.set_ylabel("Expert sleep stage")
    ax.set_title("SC4001 - Expert hypnogram (unscored intervals left blank)")
    fig.tight_layout()
    fig.savefig(reports / "expert_hypnogram.png", dpi=150)
    plt.close(fig)

    print("PASS: EEG and expert intervals inspected. Both plots saved.")


if __name__ == "__main__":
    main()
