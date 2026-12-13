"""Compare baseline and norm-adaptive IMU estimators on paired trajectories."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from library_filters import LIBRARY_METHODS, replay_library
from paired_motion import INITIAL, horizontal_acceleration, replay_pll, simulate
from scipy.spatial.transform import Rotation
from sequence import DT, TIME, UP, WINDOW

METHODS = ("Complementary P", "Mahony PI", "MEKF", *LIBRARY_METHODS)
EYE = np.eye(3)


def cross_matrix(v):
    x, y, z = v
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


def replay(method, gyro, force, weights, *, initial=INITIAL, return_quaternion=False,
           calibrated=False, gate_threshold=None, freeze_bias=False,
           project_vertical=False, trace=None, soft_gate=False,
           kp=2.0, ki=1.0, initial_sigma=1e-6):
    if soft_gate and gate_threshold is None:
        raise ValueError("soft gate requires a threshold")
    if gate_threshold is not None and not calibrated:
        raise ValueError("NIS requires physically scaled covariance")
    attitude = initial
    bias = gyro[:WINDOW].mean(axis=0)
    # Continuous design r=1, kp=2, ki=1: local steady tilt/bias covariance.
    cov = np.kron([[2.0, -1.0], [-1.0, 2.0]], EYE)
    noise = np.diag([2.0, 2.0, 2.0, 1.0, 1.0, 1.0])
    measurement_intensity = 1.0
    if calibrated:
        sigma_g, sigma_a, sigma_b_rw = 0.002, 0.004, 0.0005
        qg = sigma_g**2 * DT
        qb = sigma_b_rw**2
        measurement_intensity = sigma_a**2 * DT
        noise = np.diag([qg] * 3 + [qb] * 3)
        # Known initial attitude and uncertainty of the static bias average.
        bias_var = sigma_g**2 / WINDOW + qb * DT * (WINDOW + 1) * (2 * WINDOW + 1) / (6 * WINDOW)
        cov = np.diag([initial_sigma**2] * 3 + [bias_var] * 3)
    estimates = []
    for k in range(WINDOW, len(gyro)):
        h = attitude.inv().apply(UP)
        norm = np.linalg.norm(force[k])
        valid = np.isfinite(norm) and norm > 0 and weights[k] > 0
        m = force[k] / norm if valid else h
        estimates.append(attitude.as_quat(scalar_first=True) if return_quaternion else h)
        correction = np.zeros(3)
        if method == "MEKF" and valid:
            # Orthonormal tangent basis chosen away from the parallel axis.
            e = np.cross(h, EYE[np.argmin(abs(h))])
            e /= np.linalg.norm(e)
            basis = np.array([e, np.cross(h, e)])
            H = np.column_stack([basis @ cross_matrix(h), np.zeros((2, 3))])
            V = np.eye(2) * measurement_intensity / (DT * weights[k])
            innovation = basis @ (m - h)
            S = H @ cov @ H.T + V
            nis = float(innovation @ np.linalg.solve(S, innovation))
            gain = np.linalg.solve(S, H @ cov).T
            # Two tangent coordinates: chi-square(2) 99% threshold = 9.21034.
            # Tangent residual alone also vanishes at an antipodal observation.
            accepted = gate_threshold is None or (m @ h > 0 and
                        (soft_gate or nis <= gate_threshold))
            if accepted and soft_gate and nis > gate_threshold:
                # Heuristic robust covariance inflation; not a chi-square gate.
                V *= nis / gate_threshold
                gain = np.linalg.solve(H @ cov @ H.T + V, H @ cov).T
            if not accepted:
                gain[:] = 0
            if freeze_bias and weights[k] < 0.99:
                gain[3:] = 0
            if project_vertical:
                # Diagnostic ablation, not a general observability-constrained EKF.
                gain[:3] = (EYE - np.outer(h, h)) @ gain[:3]
            dx = gain @ innovation
            if trace is not None:
                trace.append((bias.copy(), np.diag(cov).copy(), nis, accepted,
                              float(h @ dx[:3]), np.linalg.norm(gain[:3])))
            attitude = attitude * Rotation.from_rotvec(dx[:3])
            bias = bias + dx[3:]
            A = np.eye(6) - gain @ H
            cov = A @ cov @ A.T + gain @ V @ gain.T
            reset = np.eye(6)
            reset[:3, :3] -= cross_matrix(dx[:3]) / 2
            cov = reset @ cov @ reset.T
        elif method != "MEKF" and valid:
            residual = weights[k] * np.cross(m, h)
            correction = kp * residual
            if method == "Mahony PI":
                bias = bias - DT * ki * residual
        elif method == "MEKF" and trace is not None:
            trace.append((bias.copy(), np.diag(cov).copy(), np.nan, False, 0.0, 0.0))
        omega = gyro[k] - bias
        attitude = attitude * Rotation.from_rotvec(DT * (omega + correction))
        if method == "MEKF":
            phi = np.eye(6)
            phi[:3, :3] -= DT * cross_matrix(omega)
            phi[:3, 3:] = -DT * EYE
            cov = phi @ cov @ phi.T + DT * noise
    if method == "MEKF":
        assert np.linalg.eigvalsh(cov).min() > 0
    return np.array(estimates)


def roll_pitch(vertical):
    x, y, z = vertical.T
    return np.rad2deg([np.arctan2(y, z), np.arctan2(-x, np.hypot(y, z))])


def norm_weights(force):
    """Causal confidence for samples in g, calibrated on the initial rest window."""
    norms = np.linalg.norm(force, axis=1)
    length = round(0.1 / DT)
    padded = np.pad(norms, (length - 1, 0), mode="edge")
    smoothed = np.convolve(padded, np.ones(length) / length, mode="valid")
    # Independent simulated rest noise; estimate the standard error of the mean.
    sigma = max(np.std(norms[:WINDOW], ddof=1) / np.sqrt(length), 1e-9)
    excess = np.maximum(np.abs(smoothed - 1) / (3 * sigma) - 1, 0)
    return np.maximum(0.05, 1 / (1 + excess**2)), smoothed


def main():
    output = Path(__file__).resolve().parents[1] / "figures"
    output.mkdir(exist_ok=True)
    t = TIME[WINDOW:]
    names = (*METHODS, "PLL (9-axis)")
    fig, axes = plt.subplots(
        4, 2, figsize=(9, 8.0), sharex=True, height_ratios=[1, 1, 1, 0.55]
    )
    scores = np.zeros((2, 2, len(names), 3))
    fig_norm, norm_axes = plt.subplots(2, 1, figsize=(7.0, 3.4), sharex=True)
    during = (t >= 4) & (t < 8)
    after = t >= 8
    for seed in range(10):
        truth, gyro, magnetic, base, extra = simulate(seed)
        reference = truth[WINDOW:]
        for col, force in enumerate((base, base + extra)):
            measured_weights, smoothed = norm_weights(force)
            if seed == 0:
                label = ("Rotation only", "Rotation + translation")[col]
                norm_axes[0].plot(t, (smoothed[WINDOW:] - 1) * 100, label=label)
                norm_axes[1].plot(t, measured_weights[WINDOW:], label=label)
            for adaptive, weights in enumerate((np.ones(len(force)), measured_weights)):
                for i, name in enumerate(names):
                    if name == "PLL (9-axis)":
                        vertical = replay_pll(gyro, force, magnetic, weights)
                    elif name in LIBRARY_METHODS:
                        vertical = replay_library(name, gyro, force, weights)
                    else:
                        vertical = replay(name, gyro, force, weights)
                    assert np.allclose(vertical[0], reference[0], atol=1e-7)
                    assert np.allclose(np.linalg.norm(vertical, axis=1), 1, atol=1e-6)
                    err = np.rad2deg(
                        np.arctan2(
                            np.linalg.norm(np.cross(vertical, reference), axis=1),
                            np.sum(vertical * reference, axis=1),
                        )
                    )
                    scores[adaptive, col, i] += [
                        np.mean(err**2),
                        np.mean(err[during] ** 2),
                        np.mean(err[after] ** 2),
                    ]
                    if seed == 0 and adaptive:
                        for row, curve in enumerate((*roll_pitch(vertical), err)):
                            axes[row, col].plot(
                                t,
                                curve,
                                label=name,
                                lw=1.25,
                                linestyle=("-", "--", ":", "-.", "-", "--", "-.")[i],
                            )
            if seed == 0:
                for row, curve in enumerate(roll_pitch(reference)):
                    axes[row, col].plot(t, curve, "k--", label="Truth", lw=1.4)
    norm_axes[0].set_ylabel("Norm deviation [%]")
    norm_axes[1].set(ylabel="Confidence w", xlabel="Time [s]", ylim=(-0.03, 1.07))
    for ax in norm_axes:
        ax.axvspan(4, 8, color="orange", alpha=0.1)
        ax.grid(alpha=0.22)
    norm_axes[0].legend(loc="upper right", fontsize=8)
    fig_norm.tight_layout()
    fig_norm.savefig(
        output / "norm_confidence.pdf", dpi=180
    )
    for col, title in enumerate(("Rotation only", "Rotation + translation")):
        axes[0, col].set_title(title)
        for row, label in enumerate(("Roll [deg]", "Pitch [deg]", "Tilt error [deg]")):
            ax = axes[row, col]
            ax.set_ylabel(label)
            ax.grid(alpha=0.22)
            if col == 1:
                ax.axvspan(4, 8, color="orange", alpha=0.10)
        ax = axes[3, col]
        ax.plot(
            t,
            horizontal_acceleration(t) if col else np.zeros_like(t),
            color="black",
            lw=1.3,
        )
        ax.set(ylabel="World ax [g]", xlabel="Time [s]", ylim=(-0.25, 0.25))
        ax.grid(alpha=0.22)
    for row in (0, 1):
        limits = [ax.get_ylim() for ax in axes[row]]
        for ax in axes[row]:
            ax.set_ylim(min(lo for lo, hi in limits), max(hi for lo, hi in limits))
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=9)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(output / "comparison.pdf", dpi=180)
    rmse = np.sqrt(scores / 10)
    for adaptive, mode in enumerate(("baseline", "weighted")):
        print(mode, "  rotation: all/pulse/after   translation: all/pulse/after (deg)")
        for i, name in enumerate(names):
            print(name, *rmse[adaptive, :, i, :].flatten().round(4))


if __name__ == "__main__":
    main()
