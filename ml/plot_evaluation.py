"""Render aggregate evaluation without exposing dataset examples."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def main():
    directory = Path(__file__).resolve().parent / "evaluation"
    labels = {
        "message": "SMS spam",
        "url": "URL phishing",
        "job": "Job posting fraud",
        "email": "Email phishing",
    }
    results = [
        (labels[p.stem], json.loads(p.read_text()))
        for p in sorted(directory.glob("*.json"))
        if p.stem in labels
    ]
    if not results:
        raise SystemExit("Train at least one model before plotting evaluation.")
    fig, (metrics, calibrate) = plt.subplots(1, 2, figsize=(11, 4.2), layout="constrained")
    x = np.arange(len(results))
    for index, (metric, color) in enumerate(
        (("precision", "#36748c"), ("recall", "#268377"), ("f1", "#8a659e"))
    ):
        bars = metrics.bar(
            x + (index - 1) * 0.25,
            [report["test"][metric] for _, report in results],
            width=0.23,
            color=color,
            label=metric.upper() if metric == "f1" else metric.title(),
        )
        metrics.bar_label(bars, fmt="%.2f", fontsize=8)
    metrics.set(ylim=(0, 1.13), ylabel="Score", title="Held-out classification metrics")
    metrics.set_xticks(x, [label.replace(" ", "\n", 1) for label, _ in results])
    metrics.legend(loc="upper center", ncols=3, frameon=False)
    calibrate.plot([0, 1], [0, 1], ls="--", color="#b4bcc0", label="Ideal")
    for label, report in results:
        curve = report["calibration_curve"]
        calibrate.plot(curve["predicted"], curve["observed"], marker="o", ms=4, label=label)
    calibrate.set(
        xlim=(0, 1),
        ylim=(0, 1.03),
        title="Held-out reliability curve",
        xlabel="Mean estimated probability",
        ylabel="Observed positive proportion",
    )
    calibrate.legend(loc="upper left", frameon=False, fontsize=8)
    for axis in (metrics, calibrate):
        axis.spines[["top", "right"]].set_visible(False)
    fig.savefig(directory / "benchmarks.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
