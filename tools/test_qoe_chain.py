#!/usr/bin/env python3
"""Teste da cadeia QoE com perdas sinteticas conhecidas (sem simulacao).
Uso: test_qoe_chain.py <video_dir> <dir_tmp>
Cenarios: sem perda / perda de 1 quadro P / perda de 1 quadro I no meio / 5% aleatorio."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import process_run as pr

vdir, tmp = sys.argv[1], sys.argv[2]
os.makedirs(tmp, exist_ok=True)
st = pr.load_st(f"{vdir}/st_v_low")
meta = pr.load_meta(f"{vdir}/st_v_low.meta")

frames_pk = []
pid = 1
for (fi, ft, fs, n, t) in st:
    frames_pk.append((fi, ft, list(range(pid, pid + n)), t))
    pid += n


def make(name, lost_ids):
    d = f"{tmp}/{name}"
    os.makedirs(d, exist_ok=True)
    with open(f"{d}/sd_ue0", "w") as sd, open(f"{d}/rd_ue0", "w") as rd:
        for (fi, ft, ids, t) in frames_pk:
            for i in ids:
                sd.write(f"{2 + t:.4f}{'id ' + str(i):>16}{'udp 1014':>16}\n")
                if i not in lost_ids:
                    rd.write(f"{2 + t + 0.02:.4f}{'id ' + str(i):>16}{'udp 1014':>16}\n")
    return d


random.seed(1)
allids = [i for (_, _, ids, _) in frames_pk for i in ids]
first_I_mid = [f for f in frames_pk if f[1] == "H"][30]       # um I no meio do video
first_P = [f for f in frames_pk if f[1] == "P"][50]
cases = {
    "sem_perda": set(),
    "perda_P": set(first_P[2]),
    "perda_I": set(first_I_mid[2]),
    "perda_5pct": set(random.sample(allids, len(allids) // 20)),
}
print("I perdido = quadro", first_I_mid[0], "(exibicao", meta[first_I_mid[0]][1], ")  P perdido = quadro", first_P[0],
      "(exibicao", meta[first_P[0]][1], ")")
for name, lost in cases.items():
    d = make(name, lost)
    sd = pr.load_dump(f"{d}/sd_ue0"); rd = pr.load_dump(f"{d}/rd_ue0")
    q, frames = pr.qos_and_frames(sd, rd, st, meta, [])
    r = pr.qoe(d, 0, "low", vdir, frames)
    ps = r.get("psnr_series", [])
    bad = [k for k, p in enumerate(ps) if p < 30]
    print(f"{name:11s} plr={q['plr']:.3f} floss I/P/B={q['floss_I']:.2f}/{q['floss_P']:.2f}/{q['floss_B']:.2f} | "
          f"PSNR={r.get('psnr_db', float('nan')):.2f} SSIM={r.get('ssim', float('nan')):.4f} "
          f"MOS={r.get('mos', float('nan')):.2f} decod={r.get('decoded_frames')} | quadros <30dB: {len(bad)} "
          f"{bad[:14]}")
