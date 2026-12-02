#!/usr/bin/env python3
"""Figura da arquitetura simulada (PDF/PNG). Uso: make_arch_fig.py <dir_saida>"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, FancyArrowPatch

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.size": 7})
fig, ax = plt.subplots(figsize=(6.6, 1.9))
ax.set_xlim(0, 33); ax.set_ylim(0, 12.5); ax.axis("off")


def box(x, y, w, h, text, fc="#eeeeee"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.1,rounding_size=0.3", fc=fc, ec="black", lw=0.7))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=6.5)


def arrow(x0, y0, x1, y1, text=None, dy=0.5, style="-"):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-", lw=0.8, linestyle=style))
    if text:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 + dy, text, ha="center", fontsize=5.8)


box(0.2, 7.6, 5.4, 3.2, "Servidor\nEvalVid (8 fluxos)\n+ tráfego UDP\nconcorrente", "#dde8f5")
box(8.6, 7.6, 4.8, 3.2, "Switch\nOpenFlow 1.3\n(OFSwitch13)", "#fde8c8")
box(7.2, 1.0, 7.6, 3.4, "Controlador SDN\nbaseline: learning switch\nSDN: prioridade + meter", "#fde8c8")
box(17.4, 7.6, 4.2, 3.2, "EPC / PGW\n(núcleo 5G)", "#e6e6e6")
arrow(5.6, 9.2, 8.6, 9.2, "1 Gb/s")
arrow(13.4, 9.2, 17.4, 9.2, None)
ax.text(15.4, 10.1, "gargalo\n150 Mb/s", ha="center", fontsize=5.8)
arrow(11.0, 4.4, 11.0, 7.6, "OpenFlow", dy=0)
ax.texts[-1].set_x(11.9)

# gNBs 3x2 + UEs
xs = [24.6, 28.2, 31.8]
ys = [9.8, 4.6]
k = 1
for r, y in enumerate(ys):
    for c, x in enumerate(xs):
        ax.add_patch(Circle((x, y), 1.7, fc="#f5f5f5", ec="#999999", lw=0.5, ls="--"))
        ax.plot([x], [y], marker="^", color="black", ms=5)
        ax.text(x, y + 0.45, f"gNB{k}", ha="center", fontsize=5.5)
        k += 1
arrow(21.6, 9.2, 24.0, 9.8, None)
ax.text(22.9, 11.3, "S1-U / X2", ha="center", fontsize=5.8)
# UEs e trajetorias
import numpy as np
rng = np.random.default_rng(3)
for _ in range(9):
    x0, y0 = rng.uniform(23.2, 32.8), rng.uniform(3.2, 11.0)
    ax.plot([x0], [y0], "o", color="#1f77b4", ms=2.2)
    ax.annotate("", xy=(x0 + rng.uniform(-1.2, 1.2), y0 + rng.uniform(-1, 1)), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="->", lw=0.4, color="#1f77b4"))
ax.text(28.2, 0.9, "28 GHz, UMi, 100 MHz, µ=3 — 18 UEs móveis\n(8 vídeo + 10 tráfego concorrente), handover A3 via X2",
        ha="center", fontsize=6)
ax.text(2.9, 6.2, "mp4 → st_v_low / st_v_high\n(MPEG-4, GOP I-B-B-P)", ha="center", fontsize=5.8)
fig.savefig(f"{out}/fig_arch.pdf", bbox_inches="tight")
fig.savefig(f"{out}/fig_arch.png", bbox_inches="tight", dpi=200)
