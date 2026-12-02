#!/bin/bash
# Pipeline completo dentro do container: videos -> campanha -> analise.
# Uso (no host):  docker compose exec -T ns3 bash work/tools/pipeline.sh
# Variaveis: SEEDS (padrao 5), PAR (padrao 8), CFGS (padrao "A B C")
set -e
cd /ns-3.49/ns-3.49
SEEDS=${SEEDS:-5}
PAR=${PAR:-8}

if [ ! -f work/video/v_low_hint.mp4 ] || [ ! -f work/video/v_high_hint.mp4 ]; then
  echo ">> [1/3] preparando videos"
  bash work/tools/prepare_videos.sh
fi
echo ">> [2/3] campanha: $SEEDS sementes, $PAR em paralelo"
bash work/tools/run_campaign.sh "$SEEDS" "$PAR" work/out/camp
echo ">> [3/3] analise"
python3 -I work/tools/analyze.py work/out/camp work/analysis
echo ">> concluido: resultados em work/analysis (use 'make export' para copiar)"
