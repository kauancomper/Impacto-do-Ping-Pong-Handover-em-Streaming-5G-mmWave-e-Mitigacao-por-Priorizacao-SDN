#!/bin/bash
# Campanha completa: 3 configuracoes de handover x 2 cenarios (baseline / SDN) x N sementes.
# (o artigo usa N = 5 => 30 rodadas)
#   cfg A (agressiva)   : histerese A3 = 1 dB, TTT = 40 ms  -> propensa a ping-pong
#   cfg B (conservadora): histerese A3 = 3 dB, TTT = 160 ms -> mitiga ping-pong na origem (RAN)
#   cfg C (amortecida)  : histerese A3 = 6 dB, TTT = 480 ms -> regime de poucos ping-pongs
# Mesma semente => mesma mobilidade/trafego em baseline e SDN (comparacao pareada).
# Uso: bash run_campaign.sh [N_SEMENTES=5] [PARALELO=8] [DIR_SAIDA=work/out/camp]
#      CFGS="A B C" (padrao) escolhe os ajustes de handover.
# Uma simulacao leva ~20-35 min de CPU; 8 em paralelo foi ~2,4x mais rapido por rodada que 20.
set -u
NSEEDS=${1:-5}
PAR=${2:-8}
OUT=${3:-work/out/camp}
cd /ns-3.49/ns-3.49
export LD_LIBRARY_PATH=/ns-3.49/ns-3.49/build/lib
BIN=build/scratch/ns3.49-pingpong-sdn-evalvid-default
mkdir -p "$OUT"

jobs_file=$(mktemp)
CFGS=${CFGS:-"A B C"}   # ex.: CFGS="C" roda so a configuracao C
for seed in $(seq 1 "$NSEEDS"); do
  for cfg in $CFGS; do
    for scn in 0 1; do
      case $cfg in
        A) HO="--hyst=1 --ttt=40" ;;
        B) HO="--hyst=3 --ttt=160" ;;
        C) HO="--hyst=6 --ttt=480" ;;   # muito amortecida: poucos ping-pongs
      esac
      d="$OUT/c${cfg}_s${scn}_r${seed}"
      echo "$d|$BIN --RngRun=$seed --scenario=$scn $HO --outDir=$d" >> "$jobs_file"
    done
  done
done

run_one() {
  d="${1%%|*}"; cmd="${1#*|}"
  if [ -f "$d/metrics_ue.json" ]; then echo "skip $d"; return; fi
  rm -rf "$d"
  # mkdir em dois niveis: a simulacao cria so o ultimo nivel
  mkdir -p "$(dirname "$d")"
  $cmd > "$d.log" 2>&1 || { echo "FALHOU $d"; return; }
  python3 -I work/tools/process_run.py "$d" > "$d.proc.log" 2>&1
  echo "ok $d: $(tail -1 "$d.proc.log")"
}
export -f run_one
export BIN LD_LIBRARY_PATH
cat "$jobs_file" | xargs -P "$PAR" -I{} bash -c 'run_one "{}"'
rm -f "$jobs_file"
echo "CAMPANHA CONCLUIDA"
