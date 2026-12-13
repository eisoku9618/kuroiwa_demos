"""Generate the coordinate sketch and two decision diagrams."""

from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch

OUT = Path(__file__).resolve().parents[1] / "figures"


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
fig.savefig(OUT / "frames.png", bbox_inches="tight", dpi=160)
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
    fig.savefig(OUT / (name + ".png"), bbox_inches="tight", dpi=160)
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
