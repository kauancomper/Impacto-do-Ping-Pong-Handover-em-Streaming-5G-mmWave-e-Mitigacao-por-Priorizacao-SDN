#!/usr/bin/env python3
"""
Processa UMA rodada do experimento (diretorio de saida da simulacao) e grava
<rodada>/metrics_ue.json com as metricas por UE de video e <rodada>/metrics_run.json.

Etapas por UE de video:
  1. QoS a partir dos dumps do EvalVid (sd/rd): atraso, jitter, vazao, PLR;
  2. perda por quadro (I/P/B) - um quadro e perdido se QUALQUER um dos seus pacotes se perde;
  3. associacao das perdas aos handovers (janela em torno de cada HO);
  4. QoE: etmp4 reconstroi o video recebido -> ffmpeg decodifica -> `psnr` do EvalVid calcula
     PSNR e SSIM por quadro contra o video BRUTO; MOS = mapeamento PSNR->MOS do EvalVid.

Uso: process_run.py <dir_rodada> [--video-dir DIR] [--no-qoe]
"""
import json
import math
import os
import re
import subprocess
import sys

W, H = 1280, 720
NFRAMES = 900
HO_WIN_BEFORE = 0.05   # s antes do inicio do HO
HO_WIN_AFTER = 0.20    # s depois do fim do HO
PP_WINDOWS = (1.0, 2.0, 5.0)  # janelas de ping-pong [s]


def load_dump(path):
    d = {}
    if not os.path.exists(path):
        return d
    for line in open(path):
        m = re.match(r"^\s*([0-9.]+)\s+id\s+(\d+)\s+udp\s+(\d+)", line)
        if m:
            d[int(m.group(2))] = (float(m.group(1)), int(m.group(3)))
    return d


def load_st(path):
    rows = []
    for line in open(path):
        p = line.split()
        if len(p) >= 5:
            rows.append((int(p[0]), p[1], int(p[2]), int(p[3]), float(p[4])))
    return rows


def load_meta(path):
    meta = {}
    for line in open(path):
        p = line.split()
        meta[int(p[0])] = (p[1], int(p[2]))     # decode_idx -> (tipo, idx de exibicao)
    return meta


def mos_from_psnr(p):
    # mapeamento PSNR -> MOS do EvalVid (Klaue et al.)
    if p > 37: return 5
    if p > 31: return 4
    if p > 25: return 3
    if p > 20: return 2
    return 1


def load_ho(path):
    """eventos de handover por UE: lista de (t_start, t_end, src, dst)."""
    per = {}
    starts = {}
    if not os.path.exists(path):
        return per
    for line in open(path).read().splitlines()[1:]:
        t, ue, imsi, ev, cell, target = line.split(",")
        t, ue, cell, target = float(t), int(ue), int(cell), int(target)
        if ev == "start":
            starts[ue] = (t, cell, target)
        elif ev == "end_ok":
            s = starts.pop(ue, (t, cell, cell))
            per.setdefault(ue, []).append((s[0], t, s[1], s[2]))
    return per


def pingpongs(events, window):
    n = 0
    for a, b in zip(events, events[1:]):
        # b volta para a celula de origem de a, dentro da janela
        if b[3] == a[2] and (b[0] - a[1]) <= window:
            n += 1
    return n


def pp_flags(events, window=2.0):
    """marca os dois handovers (ida e volta) de cada ping-pong; eventos ordenados por tempo."""
    flags = [False] * len(events)
    for k in range(1, len(events)):
        a, b = events[k - 1], events[k]
        if b[3] == a[2] and (b[0] - a[1]) <= window:
            flags[k - 1] = flags[k] = True
    return flags


def in_ho_window(t, events, flags=None, want=None):
    """True se t cai na janela de algum HO. `want`: None=qualquer, 'pp'=so ping-pong,
    'normal'=so HO que nao e ping-pong."""
    for k, (ts, te, _, _) in enumerate(events):
        if ts - HO_WIN_BEFORE <= t <= te + HO_WIN_AFTER:
            if want is None:
                return True
            if (want == "pp") == bool(flags[k]):
                return True
    return False


def qos_and_frames(sd, rd, st, meta, ho_events):
    """QoS por pacote + perda por quadro + associacao com HO."""
    flags = pp_flags(ho_events)
    sent = len(sd)
    rx_ids = [i for i in sd if i in rd]
    lost = sent - len(rx_ids)
    delays = {i: rd[i][0] - sd[i][0] for i in rx_ids}
    ordered = sorted(rx_ids)
    dv = [abs(delays[b] - delays[a]) for a, b in zip(ordered, ordered[1:])]
    t0 = min(v[0] for v in sd.values())
    t1 = max(v[0] for v in sd.values())
    rx_bytes = sum(rd[i][1] for i in rx_ids)
    tx_bytes = sum(v[1] for v in sd.values())
    dur = max(t1 - t0, 1e-9)

    # frames: ids de pacote sequenciais, na ordem do trace st
    frames = []
    pid = 1
    for (fi, ftype, fsize, npk, _t) in st:
        ids = list(range(pid, pid + npk))
        pid += npk
        if ids[0] not in sd:
            continue
        lost_pk = [i for i in ids if i not in rd]
        t_send = sd[ids[0]][0]
        frames.append({
            "idx": fi, "type": "I" if ftype == "H" else ftype,
            "lost": len(lost_pk) > 0, "frac_lost": len(lost_pk) / len(ids),
            "t": t_send, "ho": in_ho_window(t_send, ho_events),
            "pp": in_ho_window(t_send, ho_events, flags, "pp"),
            "hn": in_ho_window(t_send, ho_events, flags, "normal") and
                  not in_ho_window(t_send, ho_events, flags, "pp"),
            "disp": meta[fi][1] if fi in meta else fi - 1,
        })

    def rate(sel):
        sel = list(sel)
        return (sum(1 for f in sel if f["lost"]) / len(sel)) if sel else float("nan")

    out = {
        "pkts_sent": sent, "pkts_rx": len(rx_ids), "plr": lost / sent if sent else float("nan"),
        "delay_ms": 1000 * sum(delays.values()) / len(delays) if delays else float("nan"),
        "delay_p95_ms": 1000 * sorted(delays.values())[int(0.95 * (len(delays) - 1))] if delays else float("nan"),
        "jitter_ms": 1000 * sum(dv) / len(dv) if dv else float("nan"),
        "thr_mbps": rx_bytes * 8 / dur / 1e6, "offered_mbps": tx_bytes * 8 / dur / 1e6,
        "frames": len(frames),
    }
    for ft in ("I", "P", "B"):
        out[f"floss_{ft}"] = rate(f for f in frames if f["type"] == ft)
        out[f"floss_{ft}_ho"] = rate(f for f in frames if f["type"] == ft and f["ho"])
        out[f"floss_{ft}_noho"] = rate(f for f in frames if f["type"] == ft and not f["ho"])
        out[f"n_{ft}"] = sum(1 for f in frames if f["type"] == ft)
        out[f"n_{ft}_ho"] = sum(1 for f in frames if f["type"] == ft and f["ho"])
        # perdas de quadros nas janelas de handovers de ping-pong vs handovers normais
        out[f"floss_{ft}_pp"] = rate(f for f in frames if f["type"] == ft and f["pp"])
        out[f"n_{ft}_pp"] = sum(1 for f in frames if f["type"] == ft and f["pp"])
        out[f"floss_{ft}_hn"] = rate(f for f in frames if f["type"] == ft and f["hn"])
        out[f"n_{ft}_hn"] = sum(1 for f in frames if f["type"] == ft and f["hn"])
    out["floss_all"] = rate(frames)
    out["floss_all_ho"] = rate(f for f in frames if f["ho"])
    out["floss_all_noho"] = rate(f for f in frames if not f["ho"])
    # pacotes
    in_w = [i for i in sd if in_ho_window(sd[i][0], ho_events)]
    out_w = [i for i in sd if i not in set(in_w)]
    out["plr_ho"] = (sum(1 for i in in_w if i not in rd) / len(in_w)) if in_w else float("nan")
    out["plr_noho"] = (sum(1 for i in out_w if i not in rd) / len(out_w)) if out_w else float("nan")
    out["frac_pkts_in_ho"] = len(in_w) / sent if sent else float("nan")
    return out, frames


def qoe(run_dir, ue, vtype, video_dir, frames):
    """etmp4 -> ffmpeg -> psnr/ssim. Retorna dict com PSNR/SSIM/MOS medios (e por tipo)."""
    vdir = os.path.abspath(video_dir)
    orig = f"{vdir}/v_{vtype}_hint.mp4"      # mp4 com trilha de hint (exigida pelo etmp4)
    st = f"{vdir}/st_v_{vtype}"
    raw = f"{vdir}/v_{vtype}_raw.yuv"
    work = os.path.join(run_dir, "evalvid")
    os.makedirs(work, exist_ok=True)
    sd = os.path.abspath(f"{run_dir}/sd_ue{ue}")
    rd = os.path.abspath(f"{run_dir}/rd_ue{ue}")
    base = f"ue{ue}"
    subprocess.run(["etmp4", "-f", "-0", sd, rd, st, orig, base], cwd=work,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # (aborta ao sair; ver README)
    rec = f"{work}/{base}.mp4"
    if not os.path.exists(rec) or os.path.getsize(rec) < 1000:
        return {"qoe_ok": False}
    dec = f"ffmpeg -v error -i {rec} -pix_fmt yuv420p -f rawvideo -"
    res = {}
    for kind, extra in (("psnr", ""), ("ssim", " ssim")):
        cmd = f"psnr {W} {H} 420 {raw} <({dec}){extra}"
        p = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
        vals = [float(x) for x in p.stdout.split()]
        res[kind] = vals
    try:
        os.remove(rec)
    except OSError:
        pass
    ps, ss = res["psnr"], res["ssim"]
    if len(ps) < 10:
        return {"qoe_ok": False}
    # alinha: quadros decodificados faltantes no fim contam como perdidos (PSNR minimo)
    n = NFRAMES
    ps = (ps + [0.0] * n)[:n]
    ss = (ss + [0.0] * n)[:n]
    ps = [p if p > 0 else 100.0 for p in ps]          # tool imprime 0 quando MSE=0
    ps = [min(p, 100.0) for p in ps]
    out = {
        "qoe_ok": True, "decoded_frames": len(res["psnr"]),
        "psnr_db": sum(ps) / n, "ssim": sum(ss) / n,
        "mos": sum(mos_from_psnr(p) for p in ps) / n,
        "psnr_min_db": min(ps),
        "frac_mos_ge4": sum(1 for p in ps if mos_from_psnr(p) >= 4) / n,
    }
    # PSNR/SSIM por tipo de quadro (tipo pelo indice de exibicao)
    disp_type = {f["disp"]: f["type"] for f in frames}
    meta_path = st + ".meta"
    if os.path.exists(meta_path):
        meta = load_meta(meta_path)
        disp_type = {d: t for (t, d) in meta.values()}
        disp_type = {d: ("I" if t == "H" else t) for d, t in disp_type.items()}
    for ft in ("I", "P", "B"):
        idx = [d for d, t in disp_type.items() if t == ft and d < n]
        if idx:
            out[f"psnr_{ft}"] = sum(ps[d] for d in idx) / len(idx)
            out[f"ssim_{ft}"] = sum(ss[d] for d in idx) / len(idx)
    # PSNR por distancia ao ultimo I perdido nao e calculado aqui (ver analyze.py)
    out["psnr_series"] = [round(p, 2) for p in ps]
    out["ssim_series"] = [round(s, 4) for s in ss]
    return out


def radio_stats(path, n_video):
    import csv
    rows = list(csv.DictReader(open(path))) if os.path.exists(path) else []

    def mean(sel, key):
        v = [float(r[key]) for r in sel if r[key] not in ("nan", "")]
        return sum(v) / len(v) if v else float("nan")

    out = {}
    for name, sel in (("video", [r for r in rows if int(r["ue"]) < n_video]),
                      ("bg", [r for r in rows if int(r["ue"]) >= n_video])):
        out[f"sinr_{name}"] = mean(sel, "sinr_db")
        out[f"rsrp_{name}"] = mean(sel, "rsrp_dbm")
        out[f"rsrq_{name}"] = mean(sel, "rsrq_db")
        out[f"mcs_{name}"] = mean(sel, "mcs")
        sv = [float(r["sinr_db"]) for r in sel if r["sinr_db"] not in ("nan", "")]
        out[f"frac_sinr_lt0_{name}"] = (sum(1 for s in sv if s < 0) / len(sv)) if sv else float("nan")
    return out


def main():
    run_dir = sys.argv[1]
    video_dir = "work/video"
    if "--video-dir" in sys.argv:
        video_dir = sys.argv[sys.argv.index("--video-dir") + 1]
    do_qoe = "--no-qoe" not in sys.argv

    summ = dict(l.strip().split("=", 1) for l in open(f"{run_dir}/summary.txt") if "=" in l)
    n_video = int(summ["nVideo"])
    ho = load_ho(f"{run_dir}/ho.csv")

    ue_rows = []
    for ue in range(n_video):
        vtype = "low" if ue % 2 == 0 else "high"
        sd = load_dump(f"{run_dir}/sd_ue{ue}")
        rd = load_dump(f"{run_dir}/rd_ue{ue}")
        row = {"ue": ue, "video": vtype, "scenario": int(summ["scenario"]), "seed": int(summ["seed"]),
               "started": len(sd) > 0}
        evs = sorted(ho.get(ue, []))
        row["handovers"] = len(evs)
        for w in PP_WINDOWS:
            row[f"pingpong_{int(w)}s"] = pingpongs(evs, w)
        if row["started"]:
            st = load_st(f"{video_dir}/st_v_{vtype}")
            meta = load_meta(f"{video_dir}/st_v_{vtype}.meta")
            q, frames = qos_and_frames(sd, rd, st, meta, evs)
            row.update(q)
            if do_qoe:
                row.update(qoe(run_dir, ue, vtype, video_dir, frames))
        ue_rows.append(row)

    run = dict(summ)
    run.update(radio_stats(f"{run_dir}/radio.csv", n_video))
    all_ho = [(ue, e) for ue, evs in ho.items() for e in evs]
    run["ho_total"] = len(all_ho)
    for w in PP_WINDOWS:
        run[f"pingpong_total_{int(w)}s"] = sum(pingpongs(sorted(evs), w) for evs in ho.values())
    # trafego concorrente (FlowMonitor): vazao agregada dos UEs de fundo
    import csv
    bg_rx = bg_tx = 0
    dur = float(summ["simTime"]) - 3.0
    for r in csv.DictReader(open(f"{run_dir}/flows.csv")):
        if 9000 <= int(r["dport"]) < 9100 and r["proto"] == "17":
            bg_rx += int(r["rxBytes"]); bg_tx += int(r["txBytes"])
    run["bg_thr_mbps"] = bg_rx * 8 / dur / 1e6
    run["bg_offered_mbps"] = bg_tx * 8 / dur / 1e6
    run["video_sessions_started"] = sum(1 for r in ue_rows if r["started"])
    json.dump(ue_rows, open(f"{run_dir}/metrics_ue.json", "w"))
    json.dump(run, open(f"{run_dir}/metrics_run.json", "w"))
    print(f"{run_dir}: {run['video_sessions_started']}/{n_video} sessoes, HOs={run['ho_total']}, "
          f"pingpong2s={run['pingpong_total_2s']}")


if __name__ == "__main__":
    main()
