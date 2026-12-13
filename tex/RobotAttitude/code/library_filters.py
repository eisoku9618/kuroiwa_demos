"""Adapters for three published 6-axis filters. Quaternions are scalar-first."""

import imufusion
import numpy as np
from ahrs.filters import Madgwick
from vqf import VQF
from scipy.spatial.transform import Rotation

from sequence import DT, TIME, UP, WINDOW

LIBRARY_METHODS = ("Madgwick", "Fusion", "VQF")


def replay_library(method, gyro, force):
    x, y, z = force[:WINDOW].mean(axis=0)
    q = Rotation.from_euler(
        "ZYX", [0, np.arctan2(-x, np.hypot(y, z)), np.arctan2(y, z)]
    ).as_quat(scalar_first=True)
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
        estimates.append(Rotation.from_quat(q, scalar_first=True).inv().apply(UP))
        omega = gyro[k] - bias
        valid = not 7 <= TIME[k] < 8.1
        acc = force[k] if valid else np.zeros(3)
        if method == "Madgwick":
            q = estimator.updateIMU(q, gyr=omega, acc=acc)
        elif method == "Fusion":
            estimator.update_no_magnetometer(np.rad2deg(omega), acc)
            q = estimator.get_quaternion()
        else:
            estimator.updateGyr(omega)
            if valid:
                estimator.updateAcc(acc * 9.80665)
            q = estimator.getQuat6D()
    return np.array(estimates)
