"""Compare six attitude updates with identical IMU samples and missing data."""

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial.transform import Rotation
from sequence import DT, TIME, WINDOW, UP, signals

from library_filters import LIBRARY_METHODS, replay_library

METHODS = ("Complementary P", "Mahony PI", "MEKF", *LIBRARY_METHODS)
EYE = np.eye(3)


def cross_matrix(v):
    x, y, z = v
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


def replay(method, gyro, force):
    x, y, z = force[:WINDOW].mean(axis=0)
    attitude = Rotation.from_euler(
        "ZYX", [0, np.arctan2(-x, np.hypot(y, z)), np.arctan2(y, z)]
    )
    bias = gyro[:WINDOW].mean(axis=0)
    # Continuous design r=1, kp=2, ki=1: local steady tilt/bias covariance.
    cov = np.kron([[2.0, -1.0], [-1.0, 2.0]], EYE)
    noise = np.diag([2.0, 2.0, 2.0, 1.0, 1.0, 1.0])
    estimates = []
    for k in range(WINDOW, len(gyro)):
        h = attitude.inv().apply(UP)
        m = force[k] / np.linalg.norm(force[k])
        estimates.append(h)
        correction = np.zeros(3)
        if not 7 <= TIME[k] < 8.1:
            if method == "MEKF":
                # Orthonormal tangent basis chosen away from the parallel axis.
                e = np.cross(h, EYE[np.argmin(abs(h))])
                e /= np.linalg.norm(e)
                basis = np.array([e, np.cross(h, e)])
                H = np.column_stack([basis @ cross_matrix(h), np.zeros((2, 3))])
                V = np.eye(2) / DT
                gain = np.linalg.solve(H @ cov @ H.T + V, H @ cov).T
                dx = gain @ (basis @ (m - h))
                attitude = attitude * Rotation.from_rotvec(dx[:3])
                bias = bias + dx[3:]
                A = np.eye(6) - gain @ H
                cov = A @ cov @ A.T + gain @ V @ gain.T
                reset = np.eye(6)
                reset[:3, :3] -= cross_matrix(dx[:3]) / 2
                cov = reset @ cov @ reset.T
            else:
                residual = np.cross(m, h)
                correction = 2 * residual
                if method == "Mahony PI":
                    bias = bias - DT * residual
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


def main():
    t = TIME[WINDOW:]
    periods = [(2, 4), (4, 6), (6, 7), (7, 8.1), (8.1, 12)]
    scores = {key: [] for key in METHODS}
    fig, ax = plt.subplots(figsize=(7, 3.5))
    for seed in range(10):
        truth, gyro, force, _ = signals(seed)
        for name in METHODS:
            runner = replay_library if name in LIBRARY_METHODS else replay
            predicted = runner(name, gyro, force)
            tilt = np.rad2deg(
                np.arccos(np.clip(np.sum(predicted * truth[WINDOW:], axis=1), -1, 1))
            )
            assert np.isfinite(tilt).all()
            scores[name].append(
                [np.mean(tilt[(t >= a) & (t < b)] ** 2) for a, b in periods]
            )
            if seed == 0:
                ax.plot(t, tilt, label=name)
    ax.axvspan(4, 6, alpha=0.1, color="orange", label="horizontal residual")
    ax.axvspan(7, 8.1, alpha=0.12, color="grey", label="missing update")
    ax.set(xlabel="Time [s]", ylabel="Tilt error [deg]")
    ax.legend(ncol=2, fontsize=8)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(Path(__file__).resolve().parents[1] / "figures/comparison.png", dpi=160)
    for name, values in scores.items():
        print(name, np.sqrt(np.mean(values, axis=0)).round(3))


if __name__ == "__main__":
    main()
