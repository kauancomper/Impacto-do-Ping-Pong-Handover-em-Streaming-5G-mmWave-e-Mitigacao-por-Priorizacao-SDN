#!/bin/bash
# Agendador: mantem no maximo MAXRUN simulacoes ativas; as demais ficam congeladas (SIGSTOP)
# e sao liberadas (SIGCONT) quando uma termina, na ordem de semente (menor primeiro).
# Uso: scheduler.sh [MAXRUN=8]
MAXRUN=${1:-8}
while true; do
  # lista "semente cfg pid estado" das simulacoes vivas, ordenada por semente depois cfg
  mapfile -t LIST < <(
    for pid in $(pgrep -x ns3.49-pingpon 2>/dev/null; pgrep -f "^build/scratch/ns3.49-pingpong" 2>/dev/null); do
      cmd=$(tr '\0' ' ' < /proc/$pid/cmdline 2>/dev/null) || continue
      d=$(echo "$cmd" | grep -o 'outDir=[^ ]*' | cut -d= -f2)
      [ -z "$d" ] && continue
      st=$(awk '{print $3}' /proc/$pid/stat 2>/dev/null)
      seed=$(echo "$d" | sed 's/.*_r\([0-9]*\)$/\1/')
      cfg=$(basename "$d" | cut -c2)
      echo "$seed $cfg $pid $st"
    done | sort -u -k3,3n | sort -k1,1n -k2,2)
  [ ${#LIST[@]} -eq 0 ] && { echo "sem simulacoes vivas: encerrando agendador"; exit 0; }
  n=0
  for line in "${LIST[@]}"; do
    set -- $line; pid=$3
    if [ $n -lt $MAXRUN ]; then kill -CONT $pid 2>/dev/null; else kill -STOP $pid 2>/dev/null; fi
    n=$((n+1))
  done
  sleep 10
done
