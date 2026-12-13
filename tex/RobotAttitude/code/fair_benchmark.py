"""Fair six-axis benchmark: shared causal mask, native features, gyro-only control.

The shared mask is deliberately independent of every estimator. It uses an
open-loop gyro reference with the same initial attitude and static gyro bias
as each method. It is a short-window diagnostic, not a deployable long-term
gate. No truth or injected disturbance is read by the gate.
"""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial.transform import Rotation

from comparison import norm_weights, replay
from library_filters import replay_library
from paired_motion import simulate
from quaternion_audit import continuous, errors
from sequence import DT, TIME, UP, WINDOW

METHODS = ("Complementary P", "Mahony PI", "Madgwick", "Fusion", "VQF",
           "MEKF calibrated", "VQF full 0.5s", "VQF full 3s", "Fusion bias",
           "Madgwick default", "MEKF NIS", "Gyro only")
LIBRARY = {"Madgwick", "Fusion", "VQF"}
MODES = ("native", "norm", "common-1deg", "common-3deg", "common-10deg")


def gyro_reference(gyro, initial):
    bias = gyro[:WINDOW].mean(axis=0)
    q = initial
    history = []
    for sample in gyro[WINDOW:]:
        history.append(q.as_quat(scalar_first=True))
        q = q * Rotation.from_rotvec((sample - bias) * DT)
    return np.asarray(history)


def common_mask(gyro_q, force, angle_deg):
    """Reject invalid vectors, or directions too far from gyro-only prediction."""
    predicted = Rotation.from_quat(gyro_q, scalar_first=True).inv().apply(UP)
    f = force[WINDOW:]
    norm = np.linalg.norm(f, axis=1)
    valid = np.isfinite(norm) & (norm > 0)
    direction = np.zeros_like(f)
    direction[valid] = f[valid] / norm[valid, None]
    angle = np.rad2deg(np.arctan2(
        np.linalg.norm(np.cross(direction, predicted), axis=1),
        np.sum(direction * predicted, axis=1)))
    mask = valid & (angle <= angle_deg)
    return np.r_[np.ones(WINDOW), mask.astype(float)]


def dataset(seed, scenario):
    """Independent evaluation trajectories; all estimators get identical samples."""
    if scenario in ("long_drift", "long_initial_error"):
        t = np.arange(0, 62, DT)
        rng = np.random.default_rng(seed)
        age = np.maximum(t - 2, 0)
        omega = 0.35 * np.sin(age[:, None] * np.array([0.53, 0.71, 0.37]))
        omega[t < 2] = 0
        q = Rotation.identity()
        hist = []
        for w in omega:
            hist.append(q.as_quat(scalar_first=True))
            q = q * Rotation.from_rotvec(w * DT)
        truth = np.array(hist)
        drift = np.cumsum(rng.normal(0, 0.0005 * np.sqrt(DT), omega.shape), axis=0)
        # Synthetic slowly varying bias, not measured temperature data.
        drift += np.minimum(age / 40, 1)[:, None] * np.array([0.008, -0.006, 0.01])
        gyro = omega + np.array([0.012, -0.008, 0.005]) + drift + rng.normal(0, 0.002, omega.shape)
        a = np.zeros_like(omega)
        a[:, 0] = 0.2 * np.sin(np.pi * age / 2) * ((age % 12) < 4)
        force = Rotation.from_quat(truth, scalar_first=True).inv().apply(a + UP)
        force += rng.normal(0, 0.004, omega.shape)
        # Non-oracle initialization error tests failure/reacquisition of the mask.
        initial = (Rotation.from_rotvec(np.deg2rad([4, 0, 0]))
                   if scenario == "long_initial_error" else Rotation.identity())
        return t, truth, gyro, force, initial

    singular = scenario == "singularity"
    truth, gyro, _, force, extra = simulate(seed, singular=singular, return_quaternion=True)
    # Separate raw IMU, modeled nominal acceleration, and unknown acceleration.
    # The nominal model here is an idealized synthetic body-frame signal,
    # not a kinematic reconstruction from actual robot encoders.
    if scenario in ("translation", "singularity"):
        force = force + extra  # uncompensated reference
    elif scenario in ("perfect_compensation", "residual10", "unexpected"):
        raw_force = force + extra
        nominal = extra if scenario != "residual10" else 0.9 * extra
        if scenario == "unexpected":
            # Unmodeled acceleration, distinct from the nominal motion.
            # An oblique pulse followed by a horizontal-only pulse.
            unknown_w = np.zeros((len(TIME), 3))
            unknown_w[(TIME >= 5) & (TIME < 6)] = [0.08, 0.0, 0.12]
            unknown_w[(TIME >= 7) & (TIME < 8)] = [0.02, 0.0, 0.0]
            raw_force += Rotation.from_quat(truth, scalar_first=True).inv().apply(unknown_w)
        force = raw_force - nominal
    elif scenario == "norm_preserving":
        rotvec = np.zeros((len(TIME), 3))
        rotvec[:, 1] = np.deg2rad(5) * np.clip((TIME - 2) / 6, 0, 1)
        apparent = Rotation.from_rotvec(rotvec).apply(np.tile(UP, (len(TIME), 1)))
        force += Rotation.from_quat(truth, scalar_first=True).inv().apply(apparent - UP)
    initial = Rotation.from_quat(truth[WINDOW], scalar_first=True)
    return TIME, truth, gyro, force, initial


def estimate(name, gyro, force, weights, initial, shared, initial_sigma):
    kw = dict(initial=initial, return_quaternion=True)
    if name == "Gyro only":
        return gyro_reference(gyro, initial)
    if name in LIBRARY:
        return replay_library(name, gyro, force, weights, shared_gate=shared, **kw)
    if name.startswith("VQF full"):
        return replay_library("VQF", gyro, force, weights, native_bias=True,
                              tau_acc=3.0 if name.endswith("3s") else 0.5,
                              shared_gate=shared, **kw)
    if name == "Fusion bias":
        return replay_library("Fusion", gyro, force, weights, native_bias=True,
                              shared_gate=shared, **kw)
    if name == "Madgwick default":
        return replay_library("Madgwick", gyro, force, weights, beta=0.033,
                              shared_gate=shared, **kw)
    if name.startswith("MEKF"):
        return replay("MEKF", gyro, force, weights, calibrated=True,
                      gate_threshold=9.21034 if name == "MEKF NIS" else None,
                      initial_sigma=initial_sigma, **kw)
    return replay(name, gyro, force, weights, **kw)


def check_compensation():
    # Same seed and trajectory: exact subtraction must recover the clean signal.
    _, _, _, clean, _ = dataset(0, "rotation")
    _, _, _, raw, _ = dataset(0, "translation")
    _, _, _, ideal, _ = dataset(0, "perfect_compensation")
    _, _, _, residual, _ = dataset(0, "residual10")
    assert np.allclose(ideal, clean, rtol=0, atol=1e-12)
    assert np.allclose(residual - clean, 0.1 * (raw - clean), rtol=0, atol=1e-12)
    _, _, _, disturbed, _ = dataset(0, "unexpected")
    weights, _ = norm_weights(disturbed)
    # The large oblique disturbance should reduce norm confidence.
    assert np.mean(weights[(TIME >= 5.2) & (TIME < 5.8)]) < 0.2


def run(output, seeds, seed_start):
    check_compensation()
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    # Separate short and long test conditions; no tuning on these seeds.
    for scenario in ("rotation", "translation", "singularity", "perfect_compensation",
                     "residual10", "unexpected", "norm_preserving", "long_drift",
                     "long_initial_error"):
        for mode in MODES:
            # Threshold sweep is an ablation, NOT a selection of the best result.
            angle = float(mode.split("-")[1][:-3]) if mode.startswith("common-") else None
            shared = angle is not None
            scores = {}
            mask_rates = []
            for seed in range(seed_start, seed_start + seeds):
                t, truth, gyro, force, initial = dataset(seed, scenario)
                ref = continuous(truth[WINDOW:])
                t = t[WINDOW:]
                gyro_q = gyro_reference(gyro, initial)
                # Norm confidence must be evaluated AFTER nominal compensation.
                # Norm and NIS can be used together in the norm mode.
                if shared:
                    weights = common_mask(gyro_q, force, angle)
                elif mode == "norm":
                    weights, _ = norm_weights(force)
                else:
                    weights = np.ones(len(force))
                mask_rates.append(weights[WINDOW:].mean())
                masks = {"all": np.ones(len(t), dtype=bool),
                         "early": t < (20 if scenario.startswith("long_") else 8),
                         "late": t >= (40 if scenario.startswith("long_") else 8)}
                for name in METHODS:
                    # NIS is a separate native gate, never stack it in the common-mask experiment.
                    if shared and name == "MEKF NIS":
                        continue
                    initial_sigma = np.deg2rad(5) if scenario == "long_initial_error" else 1e-6
                    est = continuous(estimate(name, gyro, force, weights, initial, shared, initial_sigma))
                    tilt, full = errors(ref, est)
                    assert np.isfinite(full).all()
                    for segment, mask in masks.items():
                        scores.setdefault((name, segment), []).append(
                            (np.mean(tilt[mask]**2), np.mean(full[mask]**2)))
            for (name, segment), values in scores.items():
                tilt, full = np.sqrt(np.mean(values, axis=0))
                rows.append([scenario, mode, name, segment, tilt, full, np.mean(mask_rates)])
                if segment == "all":
                    print(f"{scenario},{mode},{name},{tilt:.4f},{full:.4f},{np.mean(mask_rates):.4f}", flush=True)
    with (output / "fair_scores.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["scenario", "mode", "method", "segment", "tilt_rmse_deg",
                         "so3_rmse_deg", "mean_external_weight"])
        writer.writerows(rows)
    for scenario in ("translation", "singularity", "long_drift", "long_initial_error"):
        fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
        for ax, mode in zip(axes, ("native", "common-3deg")):
            data = [r for r in rows if r[0] == scenario and r[1] == mode and r[3] == "all"]
            ax.barh([r[2] for r in data], [r[5] for r in data])
            ax.set_title(mode)
            ax.set_xlabel("SO(3) RMSE [deg]")
            ax.grid(axis="x", alpha=.3)
        fig.tight_layout()
        fig.savefig(output / f"{scenario}.svg", dpi=150)
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seeds", default=3, type=int)
    parser.add_argument("--seed-start", default=20, type=int)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    run(args.output, args.seeds, args.seed_start)
