"""Adapters for three published 6-axis filters. Quaternions are scalar-first."""

import imufusion
import numpy as np
from ahrs.filters import Madgwick
from paired_motion import INITIAL
from scipy.spatial.transform import Rotation
from sequence import DT, UP, WINDOW
from vqf import VQF

LIBRARY_METHODS = ("Madgwick", "Fusion", "VQF")


def replay_library(method, gyro, force, weights, *, initial=INITIAL,
                   return_quaternion=False, native_bias=False, shared_gate=False,
                   beta=0.05, fusion_gain=1.0, tau_acc=0.5):
    q = initial.as_quat(scalar_first=True)
    bias = gyro[:WINDOW].mean(axis=0)
    offset = None
    if method == "Madgwick":
        estimator = Madgwick(frequency=1 / DT, gain=beta)
    elif method == "Fusion":
        estimator = imufusion.Ahrs()
        estimator.set_settings(
            imufusion.AhrsSettings(
                sample_rate=1 / DT,
                gain=fusion_gain,
                acceleration_rejection=0 if shared_gate else 10,
                rejection_timeout=5,
            )
        )
        estimator.set_quaternion(q)
        estimator.skip_startup()
        if native_bias:
            offset = imufusion.Bias()
            offset.set_settings(imufusion.BiasSettings(sample_rate=1 / DT))
            for sample in gyro[:WINDOW]:
                offset.update(np.rad2deg(sample - bias))
    elif method == "VQF":
        estimator = VQF(
            DT, tauAcc=tau_acc, motionBiasEstEnabled=native_bias, restBiasEstEnabled=native_bias
        )
        state = estimator.state
        state["gyrQuat"] = q.copy()
        estimator.state = state
        if native_bias:
            # Learn residual bias after the same static calibration as the others.
            # The library's default bias uncertainty remains in force.
            estimator.setBiasEstimate(np.zeros(3))
    else:
        raise ValueError(method)
    estimates = []
    for k in range(WINDOW, len(gyro)):
        estimates.append(q.copy() if return_quaternion else Rotation.from_quat(q, scalar_first=True).inv().apply(UP))
        omega = gyro[k] - bias
        if offset is not None:
            omega = np.deg2rad(offset.update(np.rad2deg(omega)))
        acc = force[k]
        w = weights[k]
        if not np.isfinite(acc).all() or np.linalg.norm(acc) == 0:
            w = 0.0
        if method == "Madgwick":
            estimator.gain = beta * w
            q = estimator.updateIMU(q, gyr=omega, acc=acc if w > 0 else np.zeros(3))
        elif method == "Fusion":
            estimator.update_no_magnetometer(np.rad2deg(omega), acc if w > 0 else np.zeros(3))
            updated = estimator.get_quaternion()
            if 0 < w < 1:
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
            estimator.updateGyr(omega)
            if w > 0:
                estimator.setTauAcc(tau_acc / np.sqrt(w))
                estimator.updateAcc(acc * 9.80665)
            q = estimator.getQuat6D()
    return np.array(estimates)
