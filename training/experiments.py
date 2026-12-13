"""Run a fixed, resumable validation-only experiment grid."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from training.data import ROOT, write_json


def plot_training(run, destination):
    from matplotlib.figure import Figure

    epochs = run["epochs"]
    steps = [epoch["epoch"] for epoch in epochs]
    figure = Figure(figsize=(9, 3.6), layout="constrained")
    loss, operating = figure.subplots(1, 2)
    for key, label in (("train_loss", "Training"), ("validation_loss", "Validation")):
        loss.plot(steps, [epoch[key] for epoch in epochs], marker=".", label=label)
    for key, label in (("validation_f1", "F1"), ("validation_fpr", "False-positive rate")):
        operating.plot(steps, [epoch[key] for epoch in epochs], marker=".", label=label)
    loss.set(ylabel="Weighted BCE loss", title="Fit and validation loss")
    operating.set(ylabel="Validation metric", title="Validation operating point", ylim=(0, .75))
    operating.axhline(.7, color="0.55", linestyle=":", label="SRS F1 target")
    for axis in (loss, operating):
        axis.axvline(run["best_epoch"], color="0.65", linestyle="--", label="Selected epoch")
        axis.set(xlabel="Epoch")
        axis.legend(fontsize="small")
    figure.savefig(destination, dpi=150)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "model-experiments.json")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "research")
    parser.add_argument("--full", action="store_true", help="Refit the validation winner on the complete train fold.")
    parser.add_argument("--plot", type=Path, help="Save a learning curve for the full refit.")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args()
    if args.plot and not args.full:
        parser.error("The learning curve requires --full.")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    def fit(name, variant, selection, epochs, patience):
        directory = output / name
        directory.mkdir(exist_ok=True)
        result = directory / "training.json"
        command = [sys.executable, "-m", "training.train", "--output", str(directory),
                   "--selection", selection, "--epochs", str(epochs), "--patience", str(patience),
                   "--threads", str(config["threads"]), "--batch-size", str(config["batch_size"]),
                   "--seed", str(config["seed"]), "--device", args.device, *variant]
        if not result.exists():
            started = perf_counter()
            if (directory / "training-state.pt").exists():
                command.append("--resume")
            print(f"{name} started", flush=True)
            with (directory / "run.log").open("a", encoding="utf-8") as log:
                status = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False)
            write_json(directory / "execution.json",
                       {"command": command[1:], "exit_code": status.returncode,
                        "invocation_seconds": round(perf_counter() - started, 3)})
            if status.returncode:
                return {"name": name, "exit_code": status.returncode}
        report = json.loads(result.read_text(encoding="utf-8"))
        return {key: report[key] for key in ("validation_f1", "validation_fpr", "validation_operating_point",
                                             "threshold", "best_epoch", "sha256", "config")} | {
            "name": name, "exit_code": 0,
            "fit_seconds": round(sum(epoch["seconds"] for epoch in report["epochs"]), 3),
            "peak_epoch_rss_mib": max(epoch["process_rss_mib"] for epoch in report["epochs"]),
        }

    runs = []
    for name, variant in config["variants"].items():
        row = fit(name, variant, config["pilot_selection"], config["epochs"], config["patience"])
        runs.append(row)
        write_json(output / "pilot-grid.json", {"runs": runs})
        print(json.dumps({key: value for key, value in row.items() if key != "config"}), flush=True)
    valid = [row for row in runs if row["exit_code"] == 0 and row["validation_fpr"] <= .25]
    if not valid:
        raise SystemExit("No run reached a feasible validation operating point.")
    winner = max(valid, key=lambda row: (row["validation_f1"], -row["validation_fpr"]))
    write_json(output / "pilot-grid.json", {"winner": winner["name"], "runs": runs})
    if args.full:
        winner_name = winner["name"]
        row = fit(f"full-{winner_name}", config["variants"][winner_name], "data/selection.json", 14, 4)
        write_json(output / "full-selection.json", {"pilot_winner": winner_name, "candidate": row})
        if row["exit_code"]:
            raise SystemExit(row["exit_code"])
        if args.plot:
            run = json.loads((output / f"full-{winner_name}" / "training.json").read_text(encoding="utf-8"))
            plot_training(run, args.plot)


if __name__ == "__main__":
    main()
