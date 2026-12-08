"""Style graphique commun aux notebooks (palette lisible par les daltoniens)."""
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
GRIS = "#8a8984"
NOIR = "#0b0b0b"


def appliquer_style():
    plt.rcParams.update({
        "figure.figsize": (10, 5.5),
        "figure.facecolor": "#fcfcfb",
        "axes.facecolor": "#fcfcfb",
        "axes.prop_cycle": plt.cycler(color=PALETTE),
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#52514e",
        "axes.grid": True,
        "grid.color": "#e4e3df",
        "grid.linewidth": 0.8,
        "lines.linewidth": 2,
        "axes.titleweight": "bold",
        "axes.titlesize": 13,
        "legend.frameon": False,
    })


def pct(ax, x=False, y=True, decimales=None):
    if x:
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=decimales))
    if y:
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=decimales))
    return ax
