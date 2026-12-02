#!/bin/bash
# Gera os dois videos do experimento, seus traces de emissor (st_*) e as referencias.
#   v_low  : baixa/media movimentacao  (highway_cif, velocidade normal)
#   v_high : alta movimentacao         (highway_cif a 3x a velocidade)
# Ambos: 1280x720 (reescalado do CIF), 30 fps, 30 s (900 quadros), MPEG-4 Part 2,
# GOP=12 com 2 quadros B (I B B P B B P ...), quantizador fixo (qualidade constante).
# Referencia de PSNR/SSIM = video BRUTO (antes da codificacao), como no EvalVid original;
# assim o PSNR sem perdas e finito (so distorcao de codificacao).
set -e
OUT=${1:-/ns-3.49/ns-3.49/work/video}
SRC=/ns-3.49/ns-3.49/evalvid/highway_cif.mp4
TOOLS=$(dirname "$(readlink -f "$0")")
mkdir -p "$OUT" && cd "$OUT"

W=${W:-1280}; H=${H:-720}
SC="scale=$W:$H:flags=lanczos"
ENC="-c:v mpeg4 -q:v ${Q:-4} -g 12 -bf 2 -sc_threshold 0 -vtag mp4v -an"
VF_LOW="$SC,format=yuv420p"
VF_HIGH="select='not(mod(n,3))',setpts=N/(30*TB),$SC,format=yuv420p"   # 3x: 1 quadro a cada 3

ffmpeg -y -v error -i $SRC -frames:v 900 -vf "$VF_LOW" $ENC v_low.mp4
ffmpeg -y -v error -i $SRC -frames:v 900 -vf "$VF_LOW" -f rawvideo v_low_raw.yuv
# o clipe original so tem 66 s: faz loop para completar 900 quadros a 3x
ffmpeg -y -v error -stream_loop 1 -i $SRC -vf "$VF_HIGH" -frames:v 900 -r 30 $ENC v_high.mp4
ffmpeg -y -v error -stream_loop 1 -i $SRC -vf "$VF_HIGH" -frames:v 900 -r 30 -f rawvideo v_high_raw.yuv

for v in v_low v_high; do
  # etmp4 exige uma trilha de hint RTP no mp4 original (mtu 1024, como no EvalVid)
  cp $v.mp4 ${v}_hint.mp4 && MP4Box -hint -mtu 1024 -rate 30 ${v}_hint.mp4 > /dev/null 2>&1
  python3 "$TOOLS/make_st.py" $v.mp4 st_$v
  ffprobe -v error -select_streams v:0 -show_entries stream=bit_rate -of csv=p=0 $v.mp4 | \
    awk -v v=$v '{printf "%s: %.2f Mbit/s\n", v, $1/1e6}'
  # PSNR/SSIM de referencia: video codificado SEM perdas vs bruto (teto de qualidade)
  bash -c "psnr $W $H 420 ${v}_raw.yuv <(ffmpeg -v error -i $v.mp4 -pix_fmt yuv420p -f rawvideo -)" \
    > ref_psnr_$v.txt 2> /dev/null
  bash -c "psnr $W $H 420 ${v}_raw.yuv <(ffmpeg -v error -i $v.mp4 -pix_fmt yuv420p -f rawvideo -) ssim" \
    > ref_ssim_$v.txt 2> /dev/null
  awk -v v=$v '{s+=$1; n++} END{printf "  %s referencia (sem perdas): PSNR medio %.2f dB (%d quadros)\n", v, s/n, n}' ref_psnr_$v.txt
  awk -v v=$v '{s+=$1; n++} END{printf "  %s referencia (sem perdas): SSIM medio %.4f\n", v, s/n}' ref_ssim_$v.txt
done
