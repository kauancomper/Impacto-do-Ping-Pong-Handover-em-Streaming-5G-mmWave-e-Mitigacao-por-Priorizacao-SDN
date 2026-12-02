#!/usr/bin/env python3
"""
Gera o trace do emissor do EvalVid (st_*) a partir de um .mp4, sem usar o
`mp4trace` (que da segfault neste container: foi compilado contra a API antiga
do GPAC). A regra foi obtida por engenharia reversa do st_highway_cif.st que
acompanha o modulo EvalVid do ns-3 (gerado pelo mp4trace original) e validada
quadro a quadro com `--check` (ver README):

    tamanho_st   = tamanho_da_amostra + 12 * n_pacotes     (cabecalho RTP de 12 B)
    n_pacotes    = ceil(tamanho_da_amostra / 1012)         (MTU 1024 - 12)
    tipo         = 'H' para quadro I, 'P' para P, 'B' para B
    tempo        = instante de transmissao (dts, monotonico) em segundos, 3 casas
    ordem        = ordem de decodificacao (a mesma das amostras do mp4)

Formato de cada linha:  <n_quadro> <tipo> <bytes> <n_pacotes> <tempo>
Uso:  make_st.py video.mp4 st_video  [--check st_referencia]
"""
import json
import subprocess
import sys

PAYLOAD = 1012  # bytes de payload por pacote RTP (MTU 1024 - 12)
RTP = 12


def ffprobe_json(path, entries, kind):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", f"{kind}={entries}", "-of", "json", path],
        capture_output=True, text=True, check=True).stdout
    return json.loads(out)[kind + "s"]


def build(path):
    # pacotes em ordem de decodificacao: tamanho, pts, posicao no arquivo
    pk = ffprobe_json(path, "pos,size,dts_time", "packet")
    # quadros em ordem de apresentacao: posicao do pacote de origem e tipo
    fr = ffprobe_json(path, "pkt_pos,pict_type", "frame")
    ptype = {f["pkt_pos"]: f["pict_type"] for f in fr}
    # indice de EXIBICAO de cada quadro (os frames do ffprobe saem em ordem de apresentacao)
    pdisp = {f["pkt_pos"]: k for k, f in enumerate(fr)}
    # Instante de TRANSMISSAO = DTS (ordem de decodificacao, monotonico). O servidor
    # EvalVid agenda cada quadro pela diferenca entre instantes consecutivos, entao
    # o PTS (que volta no tempo com quadros B) nao serve.
    dts0 = min(float(p["dts_time"]) for p in pk)
    rows = []
    for i, p in enumerate(pk, start=1):
        pos, size, pts = p["pos"], int(p["size"]), float(p["dts_time"]) - dts0
        t = ptype.get(pos, "P")
        letter = {"I": "H", "P": "P", "B": "B"}.get(t, "P")
        n = max(1, -(-size // PAYLOAD))
        rows.append((i, letter, size + RTP * n, n, float(pts), pdisp.get(pos, i - 1)))
    return rows


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    rows = build(sys.argv[1])
    with open(sys.argv[2], "w") as f:
        for i, t, s, n, ts, _ in rows:
            f.write(f"{i}\t{t}\t{s}\t{n}\t{ts:.3f}\n")
    # metadados: n_quadro(decodificacao) tipo indice_de_exibicao  (para casar PSNR por tipo)
    with open(sys.argv[2] + ".meta", "w") as f:
        for i, t, s, n, ts, d in rows:
            f.write(f"{i}\t{t}\t{d}\n")
    kinds = {}
    for r in rows:
        kinds[r[1]] = kinds.get(r[1], 0) + 1
    print(f"{sys.argv[2]}: {len(rows)} quadros {kinds}")
    if "--check" in sys.argv:
        ref = [l.split() for l in open(sys.argv[sys.argv.index("--check") + 1])]
        bad_size = bad_pk = bad_type = 0
        for r, q in zip(rows, ref):
            bad_size += r[2] != int(q[2])
            bad_pk += r[3] != int(q[3])
            bad_type += r[1] != q[1]
        print(f"check vs referencia: {len(ref)} linhas; tamanho!= {bad_size}, "
              f"pacotes!= {bad_pk}, tipo!= {bad_type}")


if __name__ == "__main__":
    main()
