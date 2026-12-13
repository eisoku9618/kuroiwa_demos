"""Adapters for three published 6-axis filters. Quaternions are scalar-first."""

import imufusion
import numpy as np
from ahrs.filters import Madgwick
from paired_motion import INITIAL
from scipy.spatial.transform import Rotation
from sequence import DT, UP, WINDOW
from vqf import VQF

LIBRARY_METHODS = ("Madgwick", "Fusion", "VQF")


def replay_library(method, gyro, force, weights, *, initial=INITIAL, return_quaternion=False):
    q = initial.as_quat(scalar_first=True)
    bias = gyro[:WINDOW].mean(axis=0)
    if method == "Madgwick":
        estimator = Madgwick(frequency=1 / DT, gain=0.05)
    elif method == "Fusion":
        estimator = imufusion.Ahrs()
        estimator.set_settings(
            imufusion.AhrsSettings(
                sample_rate=1 / DT,
                gain=1.0,
                acceleration_rejection=10,
                rejection_timeout=5,
            )
        )
        estimator.set_quaternion(q)
        estimator.skip_startup()
    elif method == "VQF":
        estimator = VQF(
            DT, tauAcc=0.5, motionBiasEstEnabled=False, restBiasEstEnabled=False
        )
        state = estimator.state
        state["gyrQuat"] = q.copy()
        estimator.state = state
    else:
        raise ValueError(method)
    estimates = []
    for k in range(WINDOW, len(gyro)):
        estimates.append(q.copy() if return_quaternion else Rotation.from_quat(q, scalar_first=True).inv().apply(UP))
        omega = gyro[k] - bias
        acc = force[k]
        w = weights[k]
        if method == "Madgwick":
            estimator.gain = 0.05 * w
            q = estimator.updateIMU(q, gyr=omega, acc=acc)
        elif method == "Fusion":
            estimator.update_no_magnetometer(np.rad2deg(omega), acc)
            updated = estimator.get_quaternion()
            if w < 1:
                # Fusion uses normalized Euler integration. Reproduce its gyro-only
                # step, then scale only the rotation accepted by its native gate.
                prior = Rotation.from_quat(q, scalar_first=True)
                predicted = prior * Rotation.from_quat(np.r_[omega * DT / 2, 1.0])
                full = Rotation.from_quat(updated, scalar_first=True)
                delta = (predicted.inv() * full).as_rotvec()
                updated = (predicted * Rotation.from_rotvec(w * delta)).as_quat(
                    scalar_first=True
                )
                estimator.set_quaternion(updated)
            q = updated
        else:
            estimator.setTauAcc(0.5 / np.sqrt(w))
            estimator.updateGyr(omega)
            estimator.updateAcc(acc * 9.80665)
            q = estimator.getQuat6D()
    return np.array(estimates)
