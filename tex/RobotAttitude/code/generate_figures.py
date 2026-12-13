"""Generate all article figures and replay the analytical examples."""

from pathlib import Path
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(__file__).resolve().parents[1] / "figures"
OUT.mkdir(exist_ok=True)
plt.rcParams.update(
    {
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "svg.fonttype": "none",
        "figure.dpi": 150,
    }
)


def save(fig, name):
    fig.savefig(OUT / (name + ".pdf"), bbox_inches="tight", dpi=180)
    plt.close(fig)


# Scalar and two-state Riccati and discrete gain checks.
r = 0.3
wn = 1.0
zeta = 1.0
kp = 2 * zeta * wn
ki = wn**2
qg = r * (kp**2 - 2 * ki)
qb = r * ki**2
A = np.array([[0.0, -1], [0, 0]])
H = np.array([[1.0, 0]])
P = r * np.array([[kp, -ki], [-ki, kp * ki]])
Q = np.diag([qg, qb])
K = P @ H.T / r
res = A @ P + P @ A.T + Q - P @ H.T @ H @ P / r
assert np.allclose(res, 0, atol=1e-12)
assert np.linalg.eigvalsh(P).min() > 0
assert np.allclose(K[:, 0], [kp, -ki])
assert np.allclose(np.poly(A - K @ H), [1, kp, ki])
dt = 0.005
tau = 2.0
kd = 1 - np.exp(-dt / tau)
rd = 0.1
qd = rd * kd**2 / (1 - kd)
pminus = rd * kd / (1 - kd)
pplus = (1 - kd) * pminus
assert np.isclose(pplus + qd, pminus)
assert np.isclose(pminus / (pminus + rd), kd)


# Check right-error observation sign using Rodrigues formula.
def skew(x):
    a, b, c = x
    return np.array([[0, -c, b], [c, 0, -a], [-b, a, 0]])


def exp(x):
    t = np.linalg.norm(x)
    S = skew(x)
    if t < 1e-10:
        return np.eye(3) + S
    return np.eye(3) + np.sin(t) / t * S + (1 - np.cos(t)) / t**2 * (S @ S)


h = exp(np.array([0.3, 0.2, -0.4])).T @ np.array([0.0, 0.0, 1.0])
eps = 1e-6
Hfd = np.column_stack(
    [(exp(eps * v).T @ h - exp(-eps * v).T @ h) / (2 * eps) for v in np.eye(3)]
)
assert np.allclose(Hfd, skew(h), atol=1e-8)
print(
    "PASS: continuous two-state ARE residual, positive P, PI/KF gain and poles, discrete scalar gain, right-error gravity Jacobian"
)
print(
    f"ARE max residual: {np.max(np.abs(res)):.3g}; gains: {K.ravel()}; discrete K: {kd:.8f}"
)
# 1. Frequency-domain complementary filter
f = np.logspace(-2, 2, 800)
s = 2j * np.pi * f
fig, ax = plt.subplots(figsize=(7.1, 3.5))
for k, ls in [(2, "-"), (0.5, "--")]:
    ax.semilogx(
        f,
        20 * np.log10(abs(k / (s + k))),
        ls,
        label=f"Accel, tau={1 / k:g} s",
        color="#00766e",
    )
    ax.semilogx(
        f,
        20 * np.log10(abs(s / (s + k))),
        ls,
        label=f"Gyro, tau={1 / k:g} s",
        color="#255aa8",
    )
    assert np.max(abs(k / (s + k) + s / (s + k) - 1)) < 1e-12
ax.semilogx(
    f, np.zeros_like(f), ":", label="Ideal coherent true attitude", color="#202a35"
)
ax.set(
    xlabel="Frequency [Hz]",
    ylabel="Magnitude [dB]",
    ylim=(-55, 4),
    title="Correction bandwidth is not true-attitude bandwidth",
)
ax.grid(alpha=0.2)
ax.legend(ncol=2, fontsize=8)
save(fig, "01_complementary_frequency")
# 2. Riccati inverse design region
z = np.linspace(0.05, 1.5, 400)
ratio = 4 * z * z - 2
fig, ax = plt.subplots(figsize=(7.1, 3.3))
ax.axhline(0, color="black", lw=0.8)
ax.fill_between(z, ratio, 0, where=ratio < 0, color="#b94a32", alpha=0.2)
ax.fill_between(z, ratio, 0, where=ratio >= 0, color="#00766e", alpha=0.18)
ax.plot(z, ratio, color="#255aa8", lw=2)
ax.axvline(1 / np.sqrt(2), ls="--", color="#b94a32")
ax.text(0.12, -0.8, "Infeasible for diagonal Q", fontsize=9)
ax.text(0.83, 2.5, "Feasible", fontsize=10)
ax.set(
    xlabel="Damping ratio zeta",
    ylabel="(qg/r) / wn²",
    title="Inverse design: independent white noises, two-state continuous KF",
)
ax.grid(alpha=0.2)
save(fig, "02_riccati_feasible_region")
# 3. Horizontal residual pulse and norm gate weakness
acc = np.linspace(0, 0.7, 400)
fig, ax = plt.subplots(figsize=(7.1, 3.5))
ax.plot(acc, np.degrees(np.arctan(acc)), color="#255aa8", label="False tilt [deg]")
ax.plot(
    acc, 100 * (np.sqrt(1 + acc**2) - 1), color="#b94a32", label="Norm increase [%]"
)
ax.axvline(0.2, color="gray", ls=":")
ax.scatter(
    [0.2, 0.2],
    [np.degrees(np.arctan(0.2)), 100 * (np.sqrt(1 + 0.04) - 1)],
    color=["#255aa8", "#b94a32"],
)
ax.annotate("11.31 deg", (0.2, 11.31), xytext=(0.29, 7), arrowprops={"arrowstyle": "-"})
ax.annotate("1.98%", (0.2, 1.98), xytext=(0.32, 1), arrowprops={"arrowstyle": "-"})
ax.set(
    xlabel="Horizontal residual acceleration / g",
    ylabel="Angle [deg] or norm increase [%]",
    title="Norm alone is a weak acceleration-disturbance detector",
)
ax.grid(alpha=0.2)
ax.legend()
save(fig, "03_norm_gate")
# 4. Analytic acceleration pulse
T = np.linspace(0, 15, 3001)
duration = 2
a = np.degrees(np.arctan(0.2))
fig, ax = plt.subplots(figsize=(7.1, 3.6))
ax.axvspan(0, duration, color="#b94a32", alpha=0.1, label="Disturbance active")
for tau, c in [(0.5, "#b94a32"), (2, "#255aa8"), (5, "#00766e")]:
    y = np.where(
        T <= duration,
        a * (1 - np.exp(-T / tau)),
        a * (1 - np.exp(-duration / tau)) * np.exp(-(T - duration) / tau),
    )
    ax.plot(T, y, label=f"tau={tau:g} s", color=c)
    print(f"2s pulse: tau={tau:g} s, peak={a * (1 - np.exp(-duration / tau)):.3f} deg")
ax.set(
    xlabel="Time [s]",
    ylabel="Estimated tilt error [deg]",
    title="Ideal one-axis filter: 0.2g residual for 2 seconds",
)
ax.grid(alpha=0.2)
ax.legend()
save(fig, "04_pulse_response")
# 5. Deterministic PI bias contamination: forward Euler integration small dt.
t = np.arange(0, 18.001, 0.001)
disturbance = np.where((t >= 2) & (t < 6), np.deg2rad(11.31), 0.0)
gate = np.where((t >= 2) & (t < 6), 0.0, 1.0)
b = 0.003
fig, axes = plt.subplots(2, 1, figsize=(7.1, 5.1), sharex=True)
for label, wp, wi, c in [
    ("PI always", np.ones_like(t), np.ones_like(t), "#b94a32"),
    ("Freeze bias only", np.ones_like(t), gate, "#255aa8"),
    ("Gate both (oracle)", gate, gate, "#00766e"),
]:
    th = np.zeros_like(t)
    bh = np.full_like(t, b)
    for i in range(1, len(t)):
        e = disturbance[i - 1] - th[i - 1]
        th[i] = th[i - 1] + 0.001 * (b - bh[i - 1] + wp[i - 1] * kp * e)
        bh[i] = bh[i - 1] - 0.001 * wi[i - 1] * ki * e
    axes[0].plot(t, np.rad2deg(th), label=label, color=c)
    axes[1].plot(t, np.rad2deg(bh - b), color=c)
for ax in axes:
    ax.axvspan(2, 6, color="#b94a32", alpha=0.09)
    ax.grid(alpha=0.2)
axes[0].set(
    ylabel="Tilt error [deg]",
    title="PI observer: disturbance can contaminate bias estimation",
)
axes[0].legend(fontsize=8)
axes[1].set(xlabel="Time [s]", ylabel="Bias error [deg/s]")
save(fig, "05_bias_contamination")
# 6. Architecture diagram
fig, ax = plt.subplots(figsize=(8, 4.3))
ax.set(xlim=(0, 10), ylim=(0, 5))
ax.axis("off")


def box(x, y, w, h, txt, c="#255aa8"):
    ax.add_patch(
        FancyBboxPatch((x, y), w, h, boxstyle="round,pad=.06", fc="white", ec=c, lw=1.5)
    )
    ax.text(
        x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=9, color="#202a35"
    )


def arrow(a, b):
    ax.annotate(
        "",
        xy=b,
        xytext=a,
        arrowprops={"arrowstyle": "->", "lw": 1.4, "color": "#536478"},
    )


box(0.25, 4.05, 2.7, 0.6, "Encoders + contact")
box(3.65, 4.05, 2.7, 0.6, "Foot force / contact")
box(7.05, 4.05, 2.7, 0.6, "IMU: gyro + accel")
box(0.25, 2.65, 2.7, 0.8, "Kinematic acceleration\n(body frame)")
box(3.65, 2.65, 2.7, 0.8, "Contact confidence\n+ residual checks", "#b94a32")
box(7.05, 2.65, 2.7, 0.8, "Calibrated specific force")
arrow((1.6, 4.05), (1.6, 3.45))
arrow((5, 4.05), (5, 3.45))
arrow((8.4, 4.05), (8.4, 3.45))
box(0.25, 1.25, 2.7, 0.75, "Subtract predicted\nacceleration")
arrow((1.6, 2.65), (1.6, 2))
ax.plot([8.4, 8.4, 2.95], [2.65, 2.25, 2.25], color="#536478", lw=1.4)
arrow((2.95, 2.25), (2.95, 1.8))
box(
    3.65,
    0.25,
    6.1,
    0.85,
    "Attitude estimator\nFeedback: w, wb  |  MEKF: R, missing updates",
    "#00766e",
)
arrow((1.6, 1.25), (3.65, 0.65))
arrow((5, 2.65), (5, 1.1))
ax.plot([9.75, 9.93, 9.93], [4.35, 4.35, 0.65], color="#536478", lw=1.4)
arrow((9.93, 0.65), (9.75, 0.65))
ax.text(9.87, 1.9, "gyro", rotation=90, va="center", ha="right", fontsize=8)
ax.set_title(
    "Robot-specific compensation and confidence are separate inputs",
    loc="left",
    fontsize=12,
)
save(fig, "06_robot_pipeline")
print("PASS: analytical vector figures written")


def generate_diagrams():
    def arrow(ax, start, end, color="#154566"):
        ax.add_patch(
            FancyArrowPatch(
                start, end, arrowstyle="-|>", mutation_scale=15, linewidth=1.8, color=color
            )
        )


    fig, ax = plt.subplots(figsize=(7, 3))
    ax.set(xlim=(-1, 9), ylim=(-0.7, 3.5), aspect="equal")
    ax.axis("off")
    for start, end, label in [
        ((0, 0), (0, 2), "world up"),
        ((0, 0), (1.5, 0), "world x"),
        ((2.5, 2.3), (1.6, 0.1), "foot"),
        ((2.5, 2.3), (3.6, 2.6), "body x"),
        ((6, 0), (6, 2.5), "g up"),
        ((6, 0), (7.2, 0), "accel"),
        ((6, 0), (7.2, 2.5), "specific force"),
    ]:
        arrow(ax, start, end)
        ax.text(*end, label, va="bottom", ha="center")
    ax.text(2.4, 2.55, "IMU")
    fig.savefig(OUT / "frames.pdf", bbox_inches="tight", dpi=160)
    plt.close(fig)


    def flow(name, steps, fallback, target):
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.set(xlim=(-2, 4.7), ylim=(-0.5, 4.5))
        ax.axis("off")
        for i, step in enumerate(steps):
            y = 4 - i
            ax.text(
                0,
                y,
                step,
                ha="center",
                va="center",
                bbox=dict(boxstyle="round,pad=.35", fc="#edf7f6", ec="#22645d"),
            )
            if i:
                arrow(ax, (0, y + 0.76), (0, y + 0.24))
        ax.text(
            3,
            3,
            fallback,
            va="center",
            ha="center",
            bbox=dict(boxstyle="round,pad=.35", fc="#fff2e9", ec="#974a20"),
        )
        arrow(ax, (1.35, 3), (2, 3))
        ax.plot([1.35, 3], [2, 2], color="#154566")
        arrow(ax, (3, 2), (3, 2.75))
        ax.plot([3, 3, 1.35], [3.23, target, target], color="#154566")
        arrow(ax, (1.6, target), (1.28, target))
        fig.savefig(OUT / (name + ".pdf"), bbox_inches="tight", dpi=160)
        plt.close(fig)


    flow(
        "startup",
        [
            "Collect 2 s window",
            "Quiet gyro + stable force?",
            "Support and joints still?",
            "Align tilt; set yaw origin",
            "Average stationary gyro",
        ],
        "Fail: reset window",
        4,
    )
    flow(
        "gate",
        [
            "Propagate with gyro",
            "Contact + force reliable?",
            "Sustained agreement?",
            "Ramp tilt correction",
            "Longer dwell: enable bias",
        ],
        "Reject: freeze both",
        4,
    )


if __name__ == "__main__":
    from sequence import main as replay_sequence
    from comparison import main as replay_comparison

    generate_diagrams()
    replay_sequence()
    replay_comparison()
