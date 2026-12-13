"""Paired, fully observed IMU trajectories; accelerations are in units of g."""

import numpy as np
from scipy.spatial.transform import Rotation
from sequence import BIAS, DT, TIME, UP, WINDOW

INITIAL = Rotation.from_euler("ZYX", [0.0, 0.2, -0.1])
FIELD = np.array([0.8, 0.0, -0.6])  # Normalized, constant world magnetic field.


def horizontal_acceleration(t):
    """World x-axis acceleration in g; a positive pulse followed by braking."""
    return np.where((t >= 4) & (t < 8), 0.2 * np.sin((t - 4) * np.pi / 2), 0.0)


def simulate(seed, *, singular=False, return_quaternion=False):
    rng = np.random.default_rng(seed)
    age = np.maximum(TIME - TIME[WINDOW], 0)
    omega = 0.22 * np.sin(age[:, None] * np.array([1.0, 1.3, 0.8]))
    q = INITIAL
    if singular:
        # Pitch 90 degrees, turn around the body's longitudinal axis,
        # then pitch back; integrate body rates, not Euler angles.
        q = Rotation.identity()
        omega[:] = 0
        omega[(TIME >= 2) & (TIME < 4), 1] = np.pi / 4
        omega[(TIME >= 4) & (TIME < 8), 0] = np.pi / 2
        omega[(TIME >= 8) & (TIME < 10), 1] = -np.pi / 4
    attitudes = []
    for w in omega:
        attitudes.append(q.as_quat())
        q = q * Rotation.from_rotvec(w * DT)
    truth = Rotation.from_quat(attitudes)
    drift = np.cumsum(rng.normal(0, 0.0005 * np.sqrt(DT), omega.shape), axis=0)
    gyro = omega + BIAS + drift + rng.normal(0, 0.002, omega.shape)
    gravity = truth.inv().apply(UP)
    force = gravity + rng.normal(0, 0.004, omega.shape)
    magnetic = truth.inv().apply(FIELD) + rng.normal(0, 0.003, omega.shape)
    # Smooth start and stop: positive acceleration followed by braking.
    acceleration = np.zeros_like(omega)
    acceleration[:, 0] = horizontal_acceleration(TIME)
    extra_force = truth.inv().apply(acceleration)
    return (truth.as_quat(scalar_first=True) if return_quaternion else gravity), gyro, magnetic, force, extra_force


def replay_pll(gyro, force, magnetic, weights, *, initial=INITIAL, return_quaternion=False):
    """9-axis reference: Yamato feedback law with binary vector rejection."""
    q = initial
    bias = gyro[:WINDOW].mean(axis=0)
    integral = np.zeros(3)
    references = np.stack([UP, FIELD])
    estimates = []
    for w, a, m, confidence in zip(
        gyro[WINDOW:], force[WINDOW:], magnetic[WINDOW:], weights[WINDOW:]
    ):
        expected = q.inv().apply(references)
        estimates.append(q.as_quat(scalar_first=True) if return_quaternion else expected[0])
        measured = np.stack([a, m])
        norms = np.linalg.norm(measured, axis=1)
        accepted = (abs(norms - 1) <= 0.06) & (
            np.linalg.norm(measured - expected, axis=1) <= 0.08
        )
        directions = np.where(accepted[:, None], measured / norms[:, None], expected)
        if accepted[0] and confidence < 1:
            # Blend only the accepted gravity direction. Keep magnetometer data intact.
            direction = expected[0] + confidence * (directions[0] - expected[0])
            directions[0] = direction / np.linalg.norm(direction)
        observed, _ = Rotation.align_vectors(references, directions)
        error = (q.inv() * observed).as_quat(canonical=True)[:3]
        q = q * Rotation.from_rotvec((w - bias + integral + 5 * error) * DT)
        integral += error * DT
    return np.array(estimates)
