#!/usr/bin/env python3
"""
Agrega a campanha (diretorios c<cfg>_s<cenario>_r<semente>) e produz:
  - tabelas (CSV + LaTeX) com media e IC 95% (t de Student sobre as sementes);
  - testes pareados baseline x SDN (mesma semente = mesma mobilidade);
  - figuras (PDF e PNG) para o artigo.

Uso: analyze.py <dir_campanha> <dir_saida>
"""
import glob
import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

camp, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

CFG_NAME = {"A": "Agressiva (1 dB / 40 ms)", "B": "Conservadora (3 dB / 160 ms)",
            "C": "Amortecida (6 dB / 480 ms)"}
SCN_NAME = {0: "Baseline", 1: "SDN"}
COL = {0: "#7f7f7f", 1: "#1f77b4"}
HATCH = {"low": "", "high": "//"}

plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "legend.fontsize": 7,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "figure.dpi": 150,
    "font.family": "serif", "axes.spines.top": False, "axes.spines.right": False,
})

# ---------------------------------------------------------------- carga
ue_rows, run_rows = [], []
for d in sorted(glob.glob(f"{camp}/c*_s*_r*")):
    if not os.path.isdir(d) or not os.path.exists(f"{d}/metrics_ue.json"):
        continue
    name = os.path.basename(d)
    cfg, scn, seed = name[1], int(name[4]), int(name.split("_r")[1])
    for r in json.load(open(f"{d}/metrics_ue.json")):
        r.update(cfg=cfg, scn=scn, seed=seed, run=name)
        r.pop("psnr_series", None); r.pop("ssim_series", None)
        ue_rows.append(r)
    rr = json.load(open(f"{d}/metrics_run.json"))
    rr.update(cfg=cfg, scn=scn, seed=seed, run=name)
    run_rows.append(rr)
ue = pd.DataFrame(ue_rows)
run = pd.DataFrame(run_rows)
for c in run.columns:
    if c not in ("cfg", "run"):
        run[c] = pd.to_numeric(run[c], errors="ignore")
print(f"{len(run)} rodadas, {len(ue)} sessoes de video")
cfgs = sorted(ue.cfg.unique())
seeds = sorted(ue.seed.unique())
n_seeds = len(seeds)
tcrit = stats.t.ppf(0.975, max(n_seeds - 1, 1))


def ci(x):
    x = np.asarray([v for v in x if not (v is None or (isinstance(v, float) and math.isnan(v)))], float)
    if len(x) == 0:
        return float("nan"), float("nan")
    if len(x) == 1:
        return float(x[0]), 0.0
    return float(x.mean()), float(tcrit * x.std(ddof=1) / math.sqrt(len(x)))


# ------------------------------------------------- agregacao por semente
METRICS = ["delay_ms", "jitter_ms", "thr_mbps", "plr", "psnr_db", "ssim", "mos",
           "floss_I", "floss_P", "floss_B", "floss_all", "delay_p95_ms", "psnr_I", "psnr_P", "psnr_B"]
sess = ue[ue.started == True].copy()
agg = (sess.groupby(["cfg", "scn", "seed", "video"])[[m for m in METRICS if m in sess]]
       .mean().reset_index())
agg_all = (sess.groupby(["cfg", "scn", "seed"])[[m for m in METRICS if m in sess]]
           .mean().reset_index())


def table(df, by, metrics):
    rows = []
    for key, g in df.groupby(by):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(by, key))
        for m in metrics:
            mu, h = ci(g[m])
            row[m] = mu
            row[m + "_ci"] = h
        row["n"] = g.seed.nunique()
        rows.append(row)
    return pd.DataFrame(rows)


tab_video = table(agg, ["cfg", "scn", "video"], METRICS)
tab_all = table(agg_all, ["cfg", "scn"], METRICS)
tab_video.to_csv(f"{out}/tab_video.csv", index=False)
tab_all.to_csv(f"{out}/tab_all.csv", index=False)

# ---------------------------------------------------- testes pareados
tests = []
for cfg in cfgs:
    for m in METRICS:
        for vid in ("all", "low", "high"):
            src = agg_all if vid == "all" else agg[agg.video == vid]
            a = src[(src.cfg == cfg) & (src.scn == 0)].set_index("seed")[m]
            b = src[(src.cfg == cfg) & (src.scn == 1)].set_index("seed")[m]
            j = pd.concat([a, b], axis=1, keys=["base", "sdn"]).dropna()
            if len(j) < 2:
                continue
            d = j.sdn - j.base
            try:
                p_t = stats.ttest_rel(j.sdn, j.base).pvalue
            except Exception:
                p_t = float("nan")
            try:
                p_w = stats.wilcoxon(j.sdn, j.base).pvalue if (d != 0).any() else 1.0
            except Exception:
                p_w = float("nan")
            tests.append(dict(cfg=cfg, metric=m, video=vid, n=len(j), base=j.base.mean(), sdn=j.sdn.mean(),
                              diff=d.mean(), diff_ci=tcrit * d.std(ddof=1) / math.sqrt(len(d)),
                              p_ttest=p_t, p_wilcoxon=p_w))
tests = pd.DataFrame(tests)
tests.to_csv(f"{out}/tests_base_vs_sdn.csv", index=False)

# video baixo x alto (pareado por semente, dentro de cenario)
vt = []
for cfg in cfgs:
    for scn in (0, 1):
        for m in METRICS:
            a = agg[(agg.cfg == cfg) & (agg.scn == scn) & (agg.video == "low")].set_index("seed")[m]
            b = agg[(agg.cfg == cfg) & (agg.scn == scn) & (agg.video == "high")].set_index("seed")[m]
            j = pd.concat([a, b], axis=1, keys=["low", "high"]).dropna()
            if len(j) < 2:
                continue
            d = j.high - j.low
            vt.append(dict(cfg=cfg, scn=scn, metric=m, n=len(j), low=j.low.mean(), high=j.high.mean(),
                           diff=d.mean(), p_ttest=stats.ttest_rel(j.high, j.low).pvalue))
vt = pd.DataFrame(vt)
vt.to_csv(f"{out}/tests_low_vs_high.csv", index=False)

# ---------------------------------------- perdas de quadros I/P/B por janela
def weighted(df, ft, suffix):
    """taxa de perda de quadros do tipo ft, ponderada pelo numero de quadros, por (cfg,scn,seed)."""
    rows = []
    for (cfg, scn, seed), g in df.groupby(["cfg", "scn", "seed"]):
        n = g[f"n_{ft}{suffix}"].fillna(0)
        r = g[f"floss_{ft}{suffix}"]
        ok = n > 0
        rows.append(dict(cfg=cfg, scn=scn, seed=seed,
                         rate=(r[ok] * n[ok]).sum() / n[ok].sum() if ok.any() else float("nan"),
                         n=n.sum()))
    return pd.DataFrame(rows)


win_rows = []
for ft in ("I", "P", "B"):
    for suffix, lab in (("", "total"), ("_pp", "ping-pong"), ("_hn", "HO normal")):
        w = weighted(sess, ft, suffix)
        for (cfg, scn), g in w.groupby(["cfg", "scn"]):
            mu, h = ci(g.rate)
            win_rows.append(dict(cfg=cfg, scn=scn, type=ft, window=lab, mean=mu, ci=h, n_frames=g.n.mean()))
# fora de qualquer janela de HO
for ft in ("I", "P", "B"):
    rows = []
    for (cfg, scn, seed), g in sess.groupby(["cfg", "scn", "seed"]):
        n_tot = g[f"n_{ft}"]
        n_ho = g[f"n_{ft}_ho"].fillna(0)
        l_tot = g[f"floss_{ft}"] * n_tot
        l_ho = (g[f"floss_{ft}_ho"].fillna(0) * n_ho)
        n_out = (n_tot - n_ho).sum()
        rows.append(dict(cfg=cfg, scn=scn, seed=seed,
                         rate=(l_tot.sum() - l_ho.sum()) / n_out if n_out > 0 else float("nan"),
                         n=n_out))
    w = pd.DataFrame(rows)
    for (cfg, scn), g in w.groupby(["cfg", "scn"]):
        mu, h = ci(g.rate)
        win_rows.append(dict(cfg=cfg, scn=scn, type=ft, window="fora de HO", mean=mu, ci=h, n_frames=g.n.mean()))
frame_win = pd.DataFrame(win_rows)
frame_win.to_csv(f"{out}/frame_loss_windows.csv", index=False)

# ------------------------------------------------------ handover / radio
run_cols = ["ho_total", "pingpong_total_1s", "pingpong_total_2s", "pingpong_total_5s", "sinr_video", "rsrp_video",
            "rsrq_video", "mcs_video", "frac_sinr_lt0_video", "bg_thr_mbps", "video_sessions_started"]
run["ho_per_ue_min"] = run.ho_total / (run.nVideo + run.nBg) / (run.simTime / 60.0)
# fracao de HOs que participam de algum ping-pong (cada HO conta uma unica vez,
# mesmo em cadeias A->B->A->B)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import process_run as pr


def pp_share(run_name, window=2.0):
    ho = pr.load_ho(f"{camp}/{run_name}/ho.csv")
    tot = flagged = 0
    for ue_, evs in ho.items():
        evs = sorted(evs)
        fl = pr.pp_flags(evs, window)
        tot += len(evs)
        flagged += sum(fl)
    return flagged / tot if tot else float("nan")


run["pp_share_2s"] = [pp_share(r) for r in run.run]
run_cols += ["ho_per_ue_min", "pp_share_2s"]
tab_run = table(run.assign(video="x"), ["cfg", "scn"], run_cols)
tab_run.to_csv(f"{out}/tab_run.csv", index=False)
started = sess.groupby(["cfg", "scn"]).seed.count() / ue.groupby(["cfg", "scn"]).seed.count()
started.to_csv(f"{out}/sessions_started_fraction.csv")

# correlacao nº de ping-pongs x perda de quadros I (por UE)
corr_rows = []
for cfg in cfgs:
    for scn in (0, 1):
        g = sess[(sess.cfg == cfg) & (sess.scn == scn)].dropna(subset=["pingpong_2s", "floss_I", "psnr_db"])
        if len(g) > 5:
            r1, p1 = stats.spearmanr(g.pingpong_2s, g.floss_I)
            r2, p2 = stats.spearmanr(g.pingpong_2s, g.psnr_db)
            corr_rows.append(dict(cfg=cfg, scn=scn, n=len(g), rho_pp_vs_Iloss=r1, p1=p1, rho_pp_vs_psnr=r2, p2=p2))
pd.DataFrame(corr_rows).to_csv(f"{out}/corr_pingpong.csv", index=False)

# ---------------------------------------------------------------- figuras
def grouped_bars(ax, metric, ylabel, title=None, ylim=None):
    """barras: grupos = (cfg, cenario); 2 barras = video low/high; barras de erro = IC95%."""
    xs, labels = [], []
    pos = 0
    for cfg in cfgs:
        for scn in (0, 1):
            for k, vid in enumerate(("low", "high")):
                r = tab_video[(tab_video.cfg == cfg) & (tab_video.scn == scn) & (tab_video.video == vid)]
                if r.empty:
                    continue
                ax.bar(pos + 0.38 * (k - 0.5), r[metric].iloc[0], 0.36, yerr=r[metric + "_ci"].iloc[0],
                       color=COL[scn], hatch=HATCH[vid], edgecolor="white" if vid == "low" else "black",
                       linewidth=0.4, capsize=2, error_kw=dict(lw=0.7))
            pos += 1
        xs.append(pos - 1.5)           # um rotulo por configuracao de HO (cores = cenario)
        labels.append(f"HO {cfg}")
        pos += 0.4
    ax.set_xticks(xs)
    ax.set_xticklabels(labels)
    ax.set_ylabel(ylabel)
    if ylim is None:
        ax.set_ylim(bottom=0)   # barras de erro nunca passam de 0 (metricas nao negativas)
    if title:
        ax.set_title(title)
    if ylim:
        ax.set_ylim(*ylim)


def legend_handles():
    from matplotlib.patches import Patch
    return [Patch(facecolor=COL[0], label="Baseline"), Patch(facecolor=COL[1], label="SDN"),
            Patch(facecolor="white", edgecolor="black", label="Vídeo baixo mov."),
            Patch(facecolor="white", edgecolor="black", hatch="///", label="Vídeo alto mov.")]


# ---- figura unica 2x4 (QoS em cima; QoE + custo do SDN embaixo) para o artigo
fig, axm = plt.subplots(2, 4, figsize=(7.2, 3.1))
grouped_bars(axm[0, 0], "delay_ms", "Atraso médio (ms)")
grouped_bars(axm[0, 1], "jitter_ms", "Jitter (ms)")
grouped_bars(axm[0, 2], "thr_mbps", "Vazão (Mb/s)")
grouped_bars(axm[0, 3], "plr", "Perda pacotes")
axm[0, 3].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
grouped_bars(axm[1, 0], "psnr_db", "PSNR (dB)*", ylim=(36, 46))
grouped_bars(axm[1, 1], "ssim", "SSIM*", ylim=(0.94, 0.985))
grouped_bars(axm[1, 2], "mos", "MOS estimado*", ylim=(3.9, 4.75))
# custo do SDN: vazao agregada do trafego concorrente (meter de 80 Mb/s)
pos = 0
xs_, lab_ = [], []
for cfg in cfgs:
    for scn in (0, 1):
        r = tab_run[(tab_run.cfg == cfg) & (tab_run.scn == scn)]
        if not r.empty:
            axm[1, 3].bar(pos, r.bg_thr_mbps.iloc[0], 0.8, yerr=r.bg_thr_mbps_ci.iloc[0], color=COL[scn],
                          capsize=2, error_kw=dict(lw=0.7))
        pos += 1
    xs_.append(pos - 1.5); lab_.append(f"HO {cfg}"); pos += 0.4
axm[1, 3].set_xticks(xs_); axm[1, 3].set_xticklabels(lab_)
axm[1, 3].set_ylabel("Concorrente (Mb/s)")
axm[1, 3].set_ylim(bottom=0)
fig.legend(handles=legend_handles(), loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.03))
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(f"{out}/fig_main.pdf", bbox_inches="tight"); fig.savefig(f"{out}/fig_main.png", bbox_inches="tight", dpi=200)
plt.close(fig)

fig, axs = plt.subplots(1, 4, figsize=(7.2, 1.9))
grouped_bars(axs[0], "delay_ms", "Atraso médio (ms)")
grouped_bars(axs[1], "jitter_ms", "Jitter (ms)")
grouped_bars(axs[2], "thr_mbps", "Vazão (Mb/s)")
grouped_bars(axs[3], "plr", "Perda pacotes")
axs[3].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
fig.legend(handles=legend_handles(), loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.08))
fig.tight_layout()
fig.savefig(f"{out}/fig_qos.pdf", bbox_inches="tight"); fig.savefig(f"{out}/fig_qos.png", bbox_inches="tight", dpi=200)
plt.close(fig)

fig, axs = plt.subplots(1, 3, figsize=(7.2, 1.9))
# eixos truncados (indicado na legenda): as diferencas sao pequenas frente ao valor absoluto
grouped_bars(axs[0], "psnr_db", "PSNR (dB)", ylim=(36, 46))
grouped_bars(axs[1], "ssim", "SSIM", ylim=(0.94, 0.985))
grouped_bars(axs[2], "mos", "MOS estimado", ylim=(3.9, 4.75))
fig.legend(handles=legend_handles(), loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.08))
fig.tight_layout()
fig.savefig(f"{out}/fig_qoe.pdf", bbox_inches="tight"); fig.savefig(f"{out}/fig_qoe.png", bbox_inches="tight", dpi=200)
plt.close(fig)

# perda de quadros por tipo: total, em janelas de ping-pong e fora de HO (cfg A e B)
fig, axs = plt.subplots(1, len(cfgs), figsize=(7.2, 1.9), sharey=True)
axs = np.atleast_1d(axs)
for ax, cfg in zip(axs, cfgs):
    wins = ["fora de HO", "HO normal", "ping-pong"]
    x = 0
    ticks, tl = [], []
    for ft in ("I", "P", "B"):
        for w in wins:
            for k, scn in enumerate((0, 1)):
                r = frame_win[(frame_win.cfg == cfg) & (frame_win.scn == scn) & (frame_win.type == ft) &
                              (frame_win.window == w)]
                if r.empty:
                    continue
                ax.bar(x + 0.4 * (k - 0.5), r["mean"].iloc[0], 0.38, yerr=r["ci"].iloc[0], color=COL[scn],
                       capsize=1.5, error_kw=dict(lw=0.6))
            ticks.append(x)
            tl.append({"fora de HO": "F", "HO normal": "H", "ping-pong": "PP"}[w])
            x += 1
        x += 0.6
    ax.set_xticks(ticks)
    ax.set_xticklabels(tl, fontsize=6)
    ax.set_ylim(0, 1.0)
    for i, ft in enumerate(("I", "P", "B")):
        ax.text(1 + i * 4.6, 0.97, f"quadros {ft}", ha="center", va="top", fontsize=7)
    ax.set_title(f"HO {CFG_NAME[cfg]}", fontsize=7)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
axs[0].set_ylabel("Quadros perdidos")
from matplotlib.patches import Patch
fig.legend(handles=[Patch(facecolor=COL[0], label="Baseline"), Patch(facecolor=COL[1], label="SDN")],
           loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.07))
fig.tight_layout()
fig.savefig(f"{out}/fig_frames.pdf", bbox_inches="tight"); fig.savefig(f"{out}/fig_frames.png", bbox_inches="tight", dpi=200)
plt.close(fig)

# handovers e ping-pong por configuracao + exemplo de linha do tempo de um UE
fig, axs = plt.subplots(1, 3, figsize=(7.2, 1.9))
x = np.arange(len(cfgs))
for k, (col, lab) in enumerate((("ho_per_ue_min", "HOs / UE / min"), ("pp_share_2s", "HOs em ping-pong"))):
    for j, c in enumerate(cfgs):
        r = tab_run[(tab_run.cfg == c) & (tab_run.scn == 0)]
        if not r.empty:
            axs[k].bar(j, r[col].iloc[0], 0.5, yerr=r[col + "_ci"].iloc[0], color="#555555", capsize=2,
                       error_kw=dict(lw=0.7))
    axs[k].set_xticks(x); axs[k].set_xticklabels([f"HO {c}" for c in cfgs]); axs[k].set_ylabel(lab)
axs[1].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
# linha do tempo: SINR e celula servidora de um UE de video na config A baseline, 1a semente
ex = f"{camp}/cA_s0_r{seeds[0]}"
if os.path.exists(f"{ex}/radio.csv"):
    rad = pd.read_csv(f"{ex}/radio.csv")
    hos = pd.read_csv(f"{ex}/ho.csv")
    cnt = hos[hos.event == "end_ok"].groupby("ue").size()
    cand = [u for u in cnt.index if u < 8]
    if cand:
        u = max(cand, key=lambda k: cnt[k])
        r = rad[(rad.ue == u) & (rad.cell >= 0)]
        # janela de 8 s com mais trocas de celula para o zoom
        ends = hos[(hos.event == "end_ok") & (hos.ue == u)].time.values
        w0 = max(ends, key=lambda t0: ((ends >= t0) & (ends < t0 + 8)).sum()) if len(ends) else 0
        r = r[(r.t >= w0) & (r.t < w0 + 8)]
        ax = axs[2]
        ax.plot(r.t, r.sinr_db, lw=0.8, color="#1f77b4")
        ax.set_xlabel("Tempo (s)"); ax.set_ylabel("SINR DL (dB)", color="#1f77b4")
        ax2 = ax.twinx()
        ax2.spines["right"].set_visible(True)
        ax2.step(r.t, r.cell, where="post", lw=1.0, color="#d62728")
        ax2.set_ylabel("Célula servidora", color="#d62728")
        ax2.set_yticks(sorted(r.cell.dropna().unique()))
        ax.set_title(f"UE {u}, {int(((ends >= w0) & (ends < w0 + 8)).sum())} HOs em 8 s (cfg {cfgs[0]})", fontsize=7)
        # versao so com a linha do tempo (para o artigo: as barras repetem a tabela de HO)
        fig_t, axt = plt.subplots(figsize=(5.2, 1.7))
        axt.plot(r.t, r.sinr_db, lw=0.9, color="#1f77b4")
        axt.set_xlabel("Tempo (s)"); axt.set_ylabel("SINR DL (dB)", color="#1f77b4")
        axt2 = axt.twinx()
        axt2.spines["right"].set_visible(True)
        axt2.step(r.t, r.cell, where="post", lw=1.0, color="#d62728")
        axt2.set_ylabel("Célula servidora", color="#d62728")
        axt2.set_yticks(sorted(r.cell.dropna().unique()))
        axt.set_title(f"UE {u}: {int(((ends >= w0) & (ends < w0 + 8)).sum())} handovers em 8 s (ajuste {cfgs[0]})",
                      fontsize=7)
        fig_t.tight_layout()
        fig_t.savefig(f"{out}/fig_tl.pdf", bbox_inches="tight")
        fig_t.savefig(f"{out}/fig_tl.png", bbox_inches="tight", dpi=200)
        plt.close(fig_t)
fig.tight_layout()
fig.savefig(f"{out}/fig_ho.pdf", bbox_inches="tight"); fig.savefig(f"{out}/fig_ho.png", bbox_inches="tight", dpi=200)
plt.close(fig)

# ------------------------------------------------------- tabela LaTeX (rádio/HO)
# mobilidade e canal sao os mesmos em baseline e SDN (mesma semente): agrega os dois cenarios
tr = table(run.assign(video="x"), ["cfg"], run_cols)
with open(f"{out}/tab_ho.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{lccccc}\n\\toprule\n")
    f.write("HO (histerese/TTT) & HO/UE/min & HOs em ping-pong & SINR (dB) & MCS & SINR$<$0~dB \\\\\n\\midrule\n")
    for _, r in tr.iterrows():
        name = {"A": "A (1~dB/40~ms)", "B": "B (3~dB/160~ms)", "C": "C (6~dB/480~ms)"}[r.cfg]
        f.write(f"{name} & {r.ho_per_ue_min:.0f}$\\pm${r.ho_per_ue_min_ci:.0f} & "
                f"{100*r.pp_share_2s:.0f}\\%$\\pm${100*r.pp_share_2s_ci:.0f} & "
                f"{r.sinr_video:.1f}$\\pm${r.sinr_video_ci:.1f} & {r.mcs_video:.1f}$\\pm${r.mcs_video_ci:.1f} & "
                f"{100*r.frac_sinr_lt0_video:.0f}\\%$\\pm${100*r.frac_sinr_lt0_video_ci:.0f} \\\\\n")
    f.write("\\bottomrule\n\\end{tabular}\n")


# ------------------------------------------------ tabelas LaTeX detalhadas (artigo)
def pt(x, d=1):
    """numero com virgula decimal; negativos em modo matematico."""
    s = f"{abs(x):.{d}f}".replace(".", ",")
    return ("$-$" + s) if x < 0 and round(abs(x), d) != 0 else s


def pm(mu, h, d=1, scale=1.0):
    return f"{pt(mu * scale, d)}$\\pm${pt(h * scale, d)}"


def pval(p):
    return "$<$0,001" if p < 0.001 else pt(p, 3)


CFGN = {"A": "A", "B": "B", "C": "C"}
SCN_L = {0: "Base", 1: "SDN"}

# QoS (atraso, jitter, vazao, perda)
with open(f"{out}/tab_qos.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{llcccc}\n\\toprule\n")
    f.write("HO & Cenário & Atraso (ms) & Jitter (ms) & Vazão (Mb/s) & Perda (\\%) \\\\\n\\midrule\n")
    for cfg in cfgs:
        for scn in (0, 1):
            r = tab_all[(tab_all.cfg == cfg) & (tab_all.scn == scn)].iloc[0]
            f.write(f"{cfg if scn == 0 else ''} & {SCN_L[scn]} & {pm(r.delay_ms, r.delay_ms_ci, 1)} & "
                    f"{pm(r.jitter_ms, r.jitter_ms_ci, 2)} & {pm(r.thr_mbps, r.thr_mbps_ci, 2)} & "
                    f"{pm(r.plr, r.plr_ci, 1, 100)} \\\\\n")
        if cfg != cfgs[-1]:
            f.write("\\midrule\n")
    f.write("\\bottomrule\n\\end{tabular}\n")

# QoE (PSNR, SSIM, MOS) e perda de quadros por tipo
with open(f"{out}/tab_qoe.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{llcccccc}\n\\toprule\n")
    f.write("HO & Cenário & PSNR (dB) & SSIM & MOS & Quadros I (\\%) & P (\\%) & B (\\%) \\\\\n\\midrule\n")
    for cfg in cfgs:
        for scn in (0, 1):
            r = tab_all[(tab_all.cfg == cfg) & (tab_all.scn == scn)].iloc[0]
            f.write(f"{cfg if scn == 0 else ''} & {SCN_L[scn]} & {pm(r.psnr_db, r.psnr_db_ci, 1)} & "
                    f"{pm(r.ssim, r.ssim_ci, 3)} & {pm(r.mos, r.mos_ci, 2)} & "
                    f"{pm(r.floss_I, r.floss_I_ci, 1, 100)} & {pm(r.floss_P, r.floss_P_ci, 1, 100)} & "
                    f"{pm(r.floss_B, r.floss_B_ci, 1, 100)} \\\\\n")
        if cfg != cfgs[-1]:
            f.write("\\midrule\n")
    f.write("\\bottomrule\n\\end{tabular}\n")

# diferencas SDN - baseline (pareadas por semente) com p do teste t
TEST_ROWS = [("plr", "Perda de pacotes (p.p.)", 100, 1), ("delay_ms", "Atraso médio (ms)", 1, 1),
             ("jitter_ms", "\\emph{Jitter} (ms)", 1, 2), ("psnr_db", "PSNR (dB)", 1, 2),
             ("ssim", "SSIM", 1, 4), ("mos", "MOS", 1, 3), ("floss_I", "Quadros I perdidos (p.p.)", 100, 1),
             ("floss_P", "Quadros P perdidos (p.p.)", 100, 1), ("floss_B", "Quadros B perdidos (p.p.)", 100, 1)]
with open(f"{out}/tab_tests.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{l" + "c" * len(cfgs) + "}\n\\toprule\n")
    f.write("$\\Delta$ = SDN $-$ baseline " + "".join(f"& HO {c}" for c in cfgs) + " \\\\\n\\midrule\n")
    for m, lab, sc, d in TEST_ROWS:
        row = f"{lab}"
        for cfg in cfgs:
            t = tests[(tests.cfg == cfg) & (tests.metric == m) & (tests.video == "all")]
            if t.empty:
                row += " & --"
            else:
                t = t.iloc[0]
                row += f" & {pt(t['diff'] * sc, d)} ({pval(t.p_ttest)})"
        f.write(row + " \\\\\n")
    f.write("\\bottomrule\n\\end{tabular}\n")

# perda de quadros I/P/B: fora de handover vs janelas de ping-pong
with open(f"{out}/tab_win.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{llcccccc}\n\\toprule\n")
    f.write(" & & \\multicolumn{2}{c}{Quadros I (\\%)} & \\multicolumn{2}{c}{Quadros P (\\%)} & "
            "\\multicolumn{2}{c}{Quadros B (\\%)} \\\\\n")
    f.write("HO & Cenário & fora & PP & fora & PP & fora & PP \\\\\n\\midrule\n")
    for cfg in cfgs:
        for scn in (0, 1):
            cells = []
            for ft in ("I", "P", "B"):
                for w in ("fora de HO", "ping-pong"):
                    r = frame_win[(frame_win.cfg == cfg) & (frame_win.scn == scn) & (frame_win.type == ft) &
                                  (frame_win.window == w)]
                    cells.append(pt(100 * r["mean"].iloc[0], 1) if not r.empty else "--")
            f.write(f"{cfg if scn == 0 else ''} & {SCN_L[scn]} & " + " & ".join(cells) + " \\\\\n")
        if cfg != cfgs[-1]:
            f.write("\\midrule\n")
    f.write("\\bottomrule\n\\end{tabular}\n")

# tabela compacta unica: QoS + QoE por ajuste e cenario
with open(f"{out}/tab_qq.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{llccccccc}\n\\toprule\n")
    f.write("HO & Cen. & Atraso (ms) & \\emph{Jitter} (ms) & Vazão (Mb/s) & Perda (\\%) & PSNR (dB) & SSIM & MOS \\\\\n\\midrule\n")
    for cfg in cfgs:
        for scn in (0, 1):
            r = tab_all[(tab_all.cfg == cfg) & (tab_all.scn == scn)].iloc[0]
            f.write(f"{cfg if scn == 0 else ''} & {SCN_L[scn]} & {pm(r.delay_ms, r.delay_ms_ci, 1)} & "
                    f"{pm(r.jitter_ms, r.jitter_ms_ci, 2)} & {pm(r.thr_mbps, r.thr_mbps_ci, 2)} & "
                    f"{pm(r.plr, r.plr_ci, 1, 100)} & {pm(r.psnr_db, r.psnr_db_ci, 1)} & "
                    f"{pm(r.ssim, r.ssim_ci, 3)} & {pm(r.mos, r.mos_ci, 2)} \\\\\n")
        if cfg != cfgs[-1]:
            f.write("\\midrule\n")
    f.write("\\bottomrule\n\\end{tabular}\n")

# tabela compacta unica: perda de quadros por tipo (total, fora de HO, ping-pong)
with open(f"{out}/tab_fr.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{llccccccccc}\n\\toprule\n")
    f.write(" & & \\multicolumn{3}{c}{Quadros I (\\%)} & \\multicolumn{3}{c}{Quadros P (\\%)} & "
            "\\multicolumn{3}{c}{Quadros B (\\%)} \\\\\n")
    f.write("HO & Cen. & total & fora & PP & total & fora & PP & total & fora & PP \\\\\n\\midrule\n")
    for cfg in cfgs:
        for scn in (0, 1):
            ta = tab_all[(tab_all.cfg == cfg) & (tab_all.scn == scn)].iloc[0]
            cells = []
            for ft in ("I", "P", "B"):
                cells.append(pt(100 * ta[f"floss_{ft}"], 1))
                for w in ("fora de HO", "ping-pong"):
                    r = frame_win[(frame_win.cfg == cfg) & (frame_win.scn == scn) & (frame_win.type == ft) &
                                  (frame_win.window == w)]
                    cells.append(pt(100 * r["mean"].iloc[0], 1) if not r.empty else "--")
            f.write(f"{cfg if scn == 0 else ''} & {SCN_L[scn]} & " + " & ".join(cells) + " \\\\\n")
        if cfg != cfgs[-1]:
            f.write("\\midrule\n")
    f.write("\\bottomrule\n\\end{tabular}\n")

# V_alto - V_baixo (pareado por semente)
VT_ROWS = [("ssim", "SSIM", 1, 3), ("psnr_db", "PSNR (dB)", 1, 2), ("mos", "MOS", 1, 2),
           ("plr", "Perda (p.p.)", 100, 1), ("jitter_ms", "\\emph{Jitter} (ms)", 1, 2)]
with open(f"{out}/tab_video.tex", "w", encoding="utf-8") as f:
    f.write("\\begin{tabular}{llccccc}\n\\toprule\n")
    f.write("HO & Cenário & " + " & ".join(lab for _, lab, _, _ in VT_ROWS) + " \\\\\n\\midrule\n")
    for cfg in cfgs:
        for scn in (0, 1):
            cells = []
            for m, lab, sc, d in VT_ROWS:
                t = vt[(vt.cfg == cfg) & (vt.scn == scn) & (vt.metric == m)]
                cells.append("--" if t.empty else f"{pt(t['diff'].iloc[0] * sc, d)} ({pval(t.p_ttest.iloc[0])})")
            f.write(f"{cfg if scn == 0 else ''} & {SCN_L[scn]} & " + " & ".join(cells) + " \\\\\n")
        if cfg != cfgs[-1]:
            f.write("\\midrule\n")
    f.write("\\bottomrule\n\\end{tabular}\n")

# ------------------------------------------- dose-resposta: perda x taxa de handover
dose = agg_all.merge(run[["cfg", "scn", "seed", "ho_per_ue_min"]], on=["cfg", "scn", "seed"])
fig, axd = plt.subplots(1, 3, figsize=(7.2, 1.8))
MK = {"A": "o", "B": "s", "C": "^"}
dose_rows = []
for ax, (m, lab) in zip(axd, (("plr", "Perda de pacotes"), ("floss_I", "Quadros I perdidos"),
                              ("floss_B", "Quadros B perdidos"))):
    for scn in (0, 1):
        d = dose[dose.scn == scn]
        for cfg in cfgs:
            dc = d[d.cfg == cfg]
            ax.scatter(dc.ho_per_ue_min, dc[m], marker=MK[cfg], color=COL[scn], s=14, alpha=0.85,
                       edgecolors="black", linewidths=0.3)
        sl, ic, rr, pp_, se = stats.linregress(d.ho_per_ue_min, d[m])
        xs_ = np.linspace(d.ho_per_ue_min.min(), d.ho_per_ue_min.max(), 20)
        ax.plot(xs_, ic + sl * xs_, color=COL[scn], lw=0.9)
        rho, pr = stats.spearmanr(d.ho_per_ue_min, d[m])
        dose_rows.append(dict(metric=m, scn=scn, slope_per_ho=sl, r2=rr ** 2, p_lin=pp_, rho=rho, p_rho=pr, n=len(d)))
    ax.set_xlabel("Handovers / UE / min")
    ax.set_ylabel(lab)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
from matplotlib.lines import Line2D
fig.legend(handles=[Line2D([], [], marker="o", color=COL[0], lw=1, label="Baseline"),
                    Line2D([], [], marker="o", color=COL[1], lw=1, label="SDN")] +
                   [Line2D([], [], marker=MK[c], color="w", markerfacecolor="#999999", markeredgecolor="black",
                           label=f"HO {c}") for c in cfgs],
           loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, -0.06))
fig.tight_layout()
fig.savefig(f"{out}/fig_dose.pdf", bbox_inches="tight"); fig.savefig(f"{out}/fig_dose.png", bbox_inches="tight", dpi=200)
plt.close(fig)
pd.DataFrame(dose_rows).to_csv(f"{out}/dose_resposta.csv", index=False)

# --------------------------------- serie temporal de PSNR de um UE com os handovers
try:
    seed0 = seeds[0]
    b_dir, s_dir = f"{camp}/cA_s0_r{seed0}", f"{camp}/cA_s1_r{seed0}"
    mb = {r["ue"]: r for r in json.load(open(f"{b_dir}/metrics_ue.json"))}
    ms = {r["ue"]: r for r in json.load(open(f"{s_dir}/metrics_ue.json"))}
    hos_b = pd.read_csv(f"{b_dir}/ho.csv")
    cands = [u for u in mb if u in ms and mb[u].get("qoe_ok") and ms[u].get("qoe_ok")]
    u = max(cands, key=lambda k: ((hos_b.ue == k) & (hos_b.event == "end_ok")).sum())
    t0 = 2.1 + 0.05 * u
    t = np.arange(len(mb[u]["psnr_series"])) / 30.0 + t0
    ho_t = hos_b[(hos_b.ue == u) & (hos_b.event == "end_ok")].time.values
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 2.0), sharex=True, sharey=True)
    for a, rr_, c, lab in ((a1, mb[u], COL[0], "Baseline"), (a2, ms[u], COL[1], "SDN")):
        a.plot(t, rr_["psnr_series"], lw=0.5, color=c)
        for h in ho_t:
            a.axvline(h, color="#d62728", lw=0.4, alpha=0.5)
        a.set_ylabel(f"PSNR (dB)\n{lab}")
        a.set_ylim(15, 55)
    a2.set_xlabel("Tempo de simulação (s); linhas vermelhas: handovers do UE")
    a1.set_title(f"UE {u} ({mb[u]['video']}, HO A, semente {seed0}): "
                 f"{len(ho_t)} handovers", fontsize=7)
    fig.tight_layout()
    fig.savefig(f"{out}/fig_psnr_ts.pdf", bbox_inches="tight"); fig.savefig(f"{out}/fig_psnr_ts.png", bbox_inches="tight", dpi=200)
    plt.close(fig)
except Exception as exc:  # figura opcional
    print("fig_psnr_ts nao gerada:", exc)

# --------------------------------------------------------- resumo textual
def fmt(mu, h, d=2):
    return f"{mu:.{d}f} ± {h:.{d}f}"


with open(f"{out}/resumo.txt", "w", encoding="utf-8") as f:
    f.write(f"Rodadas: {len(run)} | sementes: {n_seeds} | t(0.975,{n_seeds-1}) = {tcrit:.3f}\n\n")
    f.write("== Sessoes de video iniciadas (fracao) ==\n" + started.to_string() + "\n\n")
    f.write("== HO / ping-pong / radio por configuracao ==\n")
    f.write(tab_run.round(3).to_string() + "\n\n")
    f.write("== QoS/QoE (media dos 8 UEs por semente; IC95%) ==\n")
    f.write(tab_all[["cfg", "scn"] + [c for m in ["delay_ms", "jitter_ms", "thr_mbps", "plr", "psnr_db", "ssim", "mos"]
                                      for c in (m, m + "_ci")]].round(3).to_string() + "\n\n")
    f.write("== Teste pareado baseline x SDN (todos os videos) ==\n")
    f.write(tests[tests.video == "all"].round(4).to_string() + "\n\n")
    f.write("== Video baixo x alto ==\n" + vt.round(4).to_string() + "\n\n")
    f.write("== Perda de quadros por tipo e janela ==\n" + frame_win.round(4).to_string() + "\n\n")
    f.write("== Spearman ping-pong x perda I / PSNR ==\n" + pd.DataFrame(corr_rows).round(4).to_string() + "\n")
print(open(f"{out}/resumo.txt", encoding="utf-8").read())
