"""Synthetic residual replay; scipy rotations map body axes to the world."""

from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from scipy.spatial.transform import Rotation

DT = 0.005
TIME = np.arange(0, 12, DT)
UP = np.array([0.0, 0.0, 1.0])
BIAS = np.array([0.012, -0.008, 0.005])
WINDOW = 400


def signals(seed):
    rng = np.random.default_rng(seed)
    truth = Rotation.from_euler("zyx", [0, 0.2, -0.1])
    gravity, gyros, forces, loads = [], [], [], []
    for t in TIME:
        omega = (
            np.zeros(3) if t < 2 else 0.22 * np.sin((t - 2) * np.array([1, 1.3, 0.8]))
        )
        vertical = truth.inv().apply(UP)
        residual = np.array(
            [0.2 * (4 <= t < 6), 0.12 * (7 <= t < 8), 1.5 * (8 <= t < 8.035)]
        )
        gravity.append(vertical)
        gyros.append(omega + BIAS + rng.normal(0, 0.002, 3))
        forces.append(vertical + residual + rng.normal(0, 0.004, 3))
        loads.append(float(not 7 <= t < 8) + rng.normal(0, 0.02))
        truth = truth * Rotation.from_rotvec(omega * DT)
    return tuple(map(np.array, (gravity, gyros, forces, loads)))


def estimate(gyros, forces, loads, gated):
    initial = forces[:WINDOW].mean(axis=0)
    assert (
        np.linalg.norm(gyros[:WINDOW], axis=1).max() < 0.04
        and np.max(forces[:WINDOW].std(axis=0)) < 0.01
        and abs(np.linalg.norm(initial) - 1) < 0.025
        and loads[:WINDOW].min() > 0.7
    )
    x, y, z = initial
    attitude = Rotation.from_euler(
        "ZYX", [0, np.arctan2(-x, np.hypot(y, z)), np.arctan2(y, z)]
    )
    bias = gyros[:WINDOW].mean(axis=0)
    vertical, biases, weights = [], [], []
    dwell = 1.0
    for gyro, force, load in zip(gyros[WINDOW:], forces[WINDOW:], loads[WINDOW:]):
        h = attitude.inv().apply(UP)
        magnitude = np.linalg.norm(force)
        usable = np.isfinite(magnitude) and magnitude > 1e-9
        m = force / magnitude if usable else h
        reliable = (
            usable and load > 0.7 and abs(magnitude - 1) < 0.06 and m @ h > np.cos(np.deg2rad(6))
        )
        dwell = dwell + DT if reliable else 0.0
        weight = np.clip((dwell - 0.15) / 0.35, 0, 1) if gated else float(usable)
        bias_weight = float(dwell > 0.8) if gated else float(usable)
        error = np.cross(m, h)
        vertical.append(h)
        biases.append(bias.copy())
        weights.append(weight)
        attitude = attitude * Rotation.from_rotvec(
            (gyro - bias + 2 * weight * error) * DT
        )
        bias = bias - bias_weight * error * DT
    return np.array(vertical), np.array(biases), weights


def main():
    output = Path(__file__).resolve().parents[1] / "figures"
    output.mkdir(exist_ok=True)
    fig, axes = plt.subplots(3, 1, figsize=(7, 5), sharex=True)
    results = []
    for seed in range(10):
        gravity, gyro, force, load = signals(seed)
        t = TIME[WINDOW:]
        if seed == 0:
            axes[0].plot(t, load[WINDOW:], color=".7", label="load proxy")
        for gated in (False, True):
            vertical, bias, weights = estimate(gyro, force, load, gated)
            tilt = np.rad2deg(
                np.arccos(np.clip(np.sum(vertical * gravity[WINDOW:], axis=1), -1, 1))
            )
            assert np.isfinite(tilt).all()
            results.append((seed, gated, np.sqrt(np.mean(tilt**2)), tilt.max()))
            if seed == 0:
                label = "gated PI" if gated else "fixed PI"
                if gated:
                    axes[0].plot(t, weights, label="tilt weight")
                axes[1].plot(t, tilt, label=label)
                axes[2].plot(
                    t, np.rad2deg(np.linalg.norm(bias - BIAS, axis=1)), label=label
                )
    for ax, unit in zip(axes, ["load / weight", "tilt [deg]", "bias error [deg/s]"]):
        ax.set_ylabel(unit)
        ax.legend(fontsize=8)
        ax.grid(alpha=0.2)
    axes[-1].set_xlabel("time [s]")
    fig.tight_layout()
    fig.savefig(output / "sequence.pdf", dpi=160)
    print("seed gated tilt_RMSE_deg peak_deg")
    for row in results:
        print("%d %d %.4f %.4f" % row)


if __name__ == "__main__":
    main()
