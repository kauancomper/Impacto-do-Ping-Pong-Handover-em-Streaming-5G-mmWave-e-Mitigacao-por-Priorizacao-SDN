#!/bin/bash
# Teste de ponta a ponta: simula UMA rodada completa (ajuste A, SDN, semente 1: 36 s simulados),
# processa (QoS, QoE com EvalVid/ffmpeg/psnr) e compara com a campanha publicada.
# Leva ~10-20 min. Uso: docker compose exec -T ns3 bash work/tools/smoke.sh
set -e
cd /ns-3.49/ns-3.49
export LD_LIBRARY_PATH=$PWD/build/lib
BIN=build/scratch/ns3.49-pingpong-sdn-evalvid-default
D=work/out/smoke/cA_s1_r1

[ -f work/video/v_low_hint.mp4 ] || bash work/tools/prepare_videos.sh
rm -rf "$D"; mkdir -p work/out/smoke
echo ">> simulando (ajuste A 1 dB/40 ms, cenario SDN, semente 1)"
$BIN --RngRun=1 --scenario=1 --hyst=1 --ttt=40 --outDir="$D"
echo ">> processando"
python3 -I work/tools/process_run.py "$D"
echo ">> comparando com a campanha publicada"
python3 -I work/tools/check_reproducibility.py "$D" work/reference/campanha_dados.tgz
