"""Reproduce the examples in kf.pdf and check the EKF derivatives with NumPy."""

import numpy as np
from numpy.testing import assert_allclose


def check_imu_examples():
    """Compare one-sided densities for the same 10 ms interval average."""
    gravity = 9.80665
    # BMI270, MTi-1, SCH16T-K01 (x), Boreas A90, in deg/s and g per sqrt(Hz).
    gyro = np.array([0.007, 0.003, 0.0004, 0.06 / 3600])
    accel = np.array([160e-6, 70e-6, 0.0008 / gravity, 30e-6])
    dt = 0.01
    q = np.deg2rad(gyro)**2 * dt / 2
    r = accel**2 / (2 * dt)
    assert_allclose(q, [7.46e-11, 1.37e-11, 2.44e-13, 4.23e-16], rtol=0.002)
    assert_allclose(r, [1.28e-6, 2.45e-7, 3.33e-7, 4.50e-8], rtol=0.002)
    assert_allclose(r[1] * gravity**2, 2.36e-5, rtol=0.002)
    assert_allclose((15 / 70)**2, 0.046, rtol=0.002)


def check_rpy():
    """Invert the mapping from ZYX angle rates to body rates."""
    def rates(alpha, beta, omega):
        sa, ca = np.sin(alpha), np.cos(alpha)
        sb, cb = np.sin(beta), np.cos(beta)
        E = np.array([[1, 0, -sb], [0, ca, sa*cb], [0, -sa, ca*cb]])
        return np.linalg.solve(E, omega)

    assert_allclose(rates(0, np.pi/3, [0, 0, 1]), [np.sqrt(3), 0, 2])
    a, b, eps = 0.4, 0.7, 1e-6
    omega = [1, 2, -3]
    diff = (rates(a, b+eps, omega) - rates(a, b-eps, omega)) / (2 * eps)
    analytic = (np.sin(a)*omega[1] + np.cos(a)*omega[2]) / np.cos(b)**2
    assert_allclose(diff[0], analytic, rtol=1e-8)


def check_roll():
    """Use matrix updates independently of the component equations in the roll example."""
    dt = 0.01
    bandwidth = 1 / (2 * dt)  # ideal non-overlapping interval averages
    F = np.array([[1, -dt], [0, 1]])
    # Xsens MTi-1 one-sided noise densities. Bias diffusion is an assumption.
    Q = np.diag([(dt * np.deg2rad(0.003))**2 * bandwidth, 1e-10 * dt])
    R = (70e-6)**2 * bandwidth
    P = np.zeros((2, 2))
    for step in range(1, 50001):
        prior = F @ P @ F.T + Q
        S = prior[0, 0] + R
        K = prior[:, 0] / S
        P = prior - S * np.outer(K, K)
        if step == 1:
            assert_allclose(K, [5.595e-5, 0], rtol=1e-4)
            assert_allclose(P, np.diag([Q[0, 0] * R / S, Q[1, 1]]))
        if step == 2:
            assert_allclose(K, [1.119e-4, -4.081e-8], rtol=2e-4)
            assert_allclose(prior[0, 1], -dt * Q[1, 1])
            assert_allclose(P[1, 1], 2 * Q[1, 1] - prior[0, 1]**2 / S)
        if step % 100 == 0 and step <= 2000:
            print(f"({step // 100},{P[0, 0]*1e9:.5f})", end=" ")
    print()
    assert_allclose(P * 1e9, [[2.39318, -0.492551], [-0.492551, 0.485874]], atol=5e-6)
    assert_allclose(K, [0.00976809, -0.00201041], rtol=2e-6)


def check_bias():
    """Distinguish bias diffusion from attenuation and initial uncertainty."""
    dt = 0.01
    for rho in (1, np.exp(-dt)):
        for qb in (0, 1e-12):
            m, p = 1.0, 0.0
            for _ in range(100):
                m, p = rho * m, rho**2 * p + qb
            assert_allclose(m, rho**100)
            assert_allclose(p, qb * sum(rho**(2*i) for i in range(100)))
            print(f"rho={rho:.7f} qb={qb:g} mean ratio={m:.4f} variance={p:.4g}")

    # For constant but unknown bias the initial uncertainty alone enables updates.
    F = np.array([[1., -dt], [0., 1.]])
    for initial, qb, first in [(0., 0., None), (0., 1e-12, 2), (1e-12, 0., 1)]:
        P = np.diag([0., initial])
        first_update = None
        for step in range(1, 101):
            prior = F @ P @ F.T + np.diag([1.371e-11, qb])
            S = prior[0, 0] + 2.45e-7
            K = prior[:, 0] / S
            if K[1] != 0 and first_update is None:
                first_update = step
            P = prior - S * np.outer(K, K)
        assert first_update == first, (initial, qb, first_update)


def jacobian(f, x, eps=1e-6):
    return np.column_stack([(f(x + dx) - f(x - dx)) / (2 * eps)
                            for dx in eps * np.eye(len(x))])


def skew(r):
    x, y, z = r
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


def check_ekf():
    """Differentiate Hamilton products directly, including the normalization."""
    dt, rho = 0.005, 1 - 0.005 / 3
    q = np.array([4., 1., -2., 3.]) / np.sqrt(30)
    state = np.r_[q, [0.02, 0.01, -0.03]]
    u = np.array([0.3, -0.2, 0.6])
    s, r = q[0], q[1:]
    w = u - state[4:]
    D = dt / 2 * np.vstack((-r, s * np.eye(3) + skew(r)))
    omega = np.block([[np.zeros((1, 1)), -w[None, :]], [w[:, None], -skew(w)]])
    F = np.block([[np.eye(4) + dt / 2 * omega, -D],
                  [np.zeros((3, 4)), rho * np.eye(3)]])

    def predict(x, gyro):
        v = gyro - x[4:]
        dq = np.r_[-x[1:4] @ v, x[0] * v + np.cross(x[1:4], v)]
        return np.r_[x[:4] + dt / 2 * dq, rho * x[4:]]

    def normalize(x):
        return np.r_[x[:4] / np.linalg.norm(x[:4]), x[4:]]

    raw = predict(state, u)
    unit = normalize(raw)[:4]
    L = np.eye(7)
    L[:4, :4] = (np.eye(4) - np.outer(unit, unit)) / np.linalg.norm(raw[:4])
    assert_allclose(jacobian(lambda x: normalize(predict(x, u)), state), L @ F, atol=1e-9)
    V = np.vstack((D, np.zeros((3, 3))))
    assert_allclose(jacobian(lambda g: predict(state, g), u), V, atol=1e-9)

    def gravity(x):
        a, b = x[0], x[1:]
        rot = (a*a - b @ b) * np.eye(3) + 2 * np.outer(b, b) + 2 * a * skew(b)
        return 9.80665 * rot[2]

    a, b, c, d = unit
    Hq = 2 * 9.80665 * np.array([[-c, d, -a, b], [b, a, d, c], [a, -b, -c, d]])
    assert_allclose(jacobian(gravity, unit), Hq, atol=1e-8)
    # Discrete noise injection before normalizing the quaternion.
    W = np.column_stack((-V, np.eye(7)))
    gyro = np.diag([0.001, 0.002, 0.004])
    system = dt * np.diag([0.001] * 4 + [0.003] * 3)
    joint = np.diag(np.r_[gyro.diagonal(), system.diagonal()])
    assert_allclose(W @ joint @ W.T, V @ gyro @ V.T + system, atol=1e-18)


if __name__ == "__main__":
    check_imu_examples()
    check_rpy()
    check_roll()
    check_bias()
    check_ekf()
    print("All checks passed.")
