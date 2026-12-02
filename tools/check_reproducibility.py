#!/usr/bin/env python3
"""
Compara uma rodada recem-simulada com a mesma rodada da campanha publicada neste repositorio
(dados em work/reference/campanha_dados.tgz). Mesma semente + mesmo codigo => mesmos numeros.

Uso: check_reproducibility.py <dir_da_rodada> <tgz_de_referencia>
     ex.: check_reproducibility.py work/out/smoke/cA_s1_r1 work/reference/campanha_dados.tgz
"""
import json
import math
import os
import sys
import tarfile

run_dir, tgz = sys.argv[1], sys.argv[2]
name = os.path.basename(run_dir.rstrip("/"))

with tarfile.open(tgz) as t:
    ref_run = json.load(t.extractfile(f"camp/{name}/metrics_run.json"))
    ref_ue = json.load(t.extractfile(f"camp/{name}/metrics_ue.json"))
new_run = json.load(open(f"{run_dir}/metrics_run.json"))
new_ue = json.load(open(f"{run_dir}/metrics_ue.json"))

bad = 0


def cmp(label, a, b, tol=1e-6):
    global bad
    ok = (a == b) or (isinstance(a, float) and isinstance(b, float) and
                      (math.isclose(a, b, rel_tol=tol, abs_tol=tol) or (math.isnan(a) and math.isnan(b))))
    if not ok:
        bad += 1
    print(f"  [{'OK' if ok else 'DIFERE'}] {label}: nova={a} referencia={b}")


print(f"rodada {name}")
for k in ("ho_total", "pingpong_total_2s", "video_sessions_started"):
    cmp(k, new_run[k], ref_run[k])
for r_new, r_ref in zip(new_ue, ref_ue):
    if r_new["started"] != r_ref["started"]:
        cmp(f"ue{r_new['ue']}.started", r_new["started"], r_ref["started"])
        continue
    if not r_new["started"]:
        continue
    for k in ("plr", "delay_ms", "jitter_ms", "floss_I", "psnr_db", "ssim"):
        if k in r_ref:
            cmp(f"ue{r_new['ue']}.{k}", float(r_new[k]), float(r_ref[k]))
print("RESULTADO:", "REPRODUZIDO" if bad == 0 else f"{bad} diferencas")
sys.exit(0 if bad == 0 else 1)
