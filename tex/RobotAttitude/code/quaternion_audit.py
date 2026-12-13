"""Compare unit quaternions without Euler angles, including gimbal-lock poses."""
import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial.transform import Rotation

from comparison import METHODS, norm_weights, replay
from library_filters import LIBRARY_METHODS, replay_library
from paired_motion import replay_pll, simulate
from sequence import TIME, UP, WINDOW


def continuous(q):
    q = np.array(q, dtype=float, copy=True)
    assert np.isfinite(q).all()
    assert np.allclose(np.linalg.norm(q, axis=1), 1, atol=1e-6)
    for k in range(1, len(q)):
        if q[k] @ q[k - 1] < 0:
            q[k] *= -1
    return q


def errors(truth, estimate):
    a = Rotation.from_quat(truth, scalar_first=True)
    b = Rotation.from_quat(estimate, scalar_first=True)
    x, y = a.inv().apply(UP), b.inv().apply(UP)
    tilt = np.rad2deg(np.arctan2(np.linalg.norm(np.cross(x, y), axis=1),
                                np.sum(x * y, axis=1)))
    full = np.rad2deg((a.inv() * b).magnitude())
    return tilt, full


def run(output, seeds, seed_start=0):
    output.mkdir(parents=True, exist_ok=True)
    t = TIME[WINDOW:]
    masks = {"all": np.ones(len(t), dtype=bool),
             "pulse_or_spin": (t >= 4) & (t < 8), "recovery": t >= 8}
    names = (*METHODS, "MEKF calibrated", "MEKF gated", "MEKF soft", "PLL (9-axis)")
    rows = []
    for singular in (False, True):
        scenario = "singularity" if singular else "nominal"
        for condition in ("rotation", "translation", "residual10", "norm_preserving"):
            for adaptive in (False, True):
                mode = "weighted" if adaptive else "baseline"
                samples = {}
                fig, axes = plt.subplots(6, 1, figsize=(9, 10), sharex=True)
                for seed in range(seed_start, seed_start + seeds):
                    truth, gyro, mag, force, extra = simulate(
                        seed, singular=singular, return_quaternion=True)
                    reference = continuous(truth[WINDOW:])
                    initial = Rotation.from_quat(reference[0], scalar_first=True)
                    if singular:
                        vertical = Rotation.from_quat(reference, scalar_first=True).inv().apply(UP)
                        assert np.allclose(abs(vertical[masks["pulse_or_spin"], 0]), 1, atol=1e-9)
                    if condition == "translation":
                        force = force + extra
                    elif condition == "residual10":
                        # 90% compensated translation, not a full kinematic model.
                        force = force + 0.1 * extra
                    elif condition == "norm_preserving":
                        # Apparent world vertical slowly tilts 5 degrees while
                        # its magnitude remains one g before sensor noise.
                        theta = np.deg2rad(5) * np.clip((TIME - 2) / 6, 0, 1)
                        rotvec = np.zeros((len(TIME), 3))
                        rotvec[:, 1] = theta
                        apparent = Rotation.from_rotvec(rotvec).apply(
                            np.tile(UP, (len(TIME), 1)))
                        true_r = Rotation.from_quat(truth, scalar_first=True)
                        force = force + true_r.inv().apply(apparent - UP)
                    weights = norm_weights(force)[0] if adaptive else np.ones(len(force))
                    if seed == seed_start:
                        for j in range(4):
                            axes[j].plot(t, reference[:, j], "k--", lw=1.5, label="Truth")
                    for name in names:
                        kwargs = dict(initial=initial, return_quaternion=True)
                        if name == "PLL (9-axis)":
                            q = replay_pll(gyro, force, mag, weights, **kwargs)
                        elif name in LIBRARY_METHODS:
                            q = replay_library(name, gyro, force, weights, **kwargs)
                        else:
                            q = replay("MEKF" if name.startswith("MEKF") else name,
                                       gyro, force, weights,
                                       calibrated=name in ("MEKF calibrated", "MEKF gated", "MEKF soft"),
                                       gate_threshold=9.21034 if name in ("MEKF gated", "MEKF soft") else None,
                                       soft_gate=name == "MEKF soft",
                                       **kwargs)
                        q = continuous(q)
                        if q[0] @ reference[0] < 0:
                            q = -q
                        tilt, full = errors(reference, q)
                        assert full[0] < 1e-5
                        for key, mask in masks.items():
                            samples.setdefault((name, key), []).append(
                                (np.mean(tilt[mask]**2), np.mean(full[mask]**2)))
                        if seed == seed_start:
                            for j in range(4):
                                axes[j].plot(t, q[:, j], lw=1, label=name)
                            axes[4].plot(t, tilt, label=name)
                            axes[5].plot(t, full, label=name)
                for (name, segment), values in samples.items():
                    tilt, full = np.sqrt(np.mean(values, axis=0))
                    rows.append([scenario, condition, mode, name, segment, tilt, full])
                for ax, label in zip(axes, ["qw", "qx", "qy", "qz", "Tilt [deg]", "SO(3) [deg]"]):
                    ax.set_ylabel(label)
                    ax.grid(alpha=0.2)
                    if singular:
                        ax.axvspan(4, 8, alpha=0.08, color="orange")
                axes[-1].set_xlabel("Time [s]")
                handles, labels = axes[0].get_legend_handles_labels()
                fig.legend(handles, labels, ncol=3, loc="lower center", fontsize=8)
                fig.tight_layout(rect=(0, .07, 1, 1))
                fig.savefig(output / f"{scenario}_{condition}_{mode}.png", dpi=140)
                plt.close(fig)
    with (output / "scores.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["scenario", "condition", "mode", "method", "segment",
                         "tilt_rmse_deg", "so3_rmse_deg"])
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--seed-start", type=int, default=0)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    run(args.output, args.seeds, args.seed_start)
