# Ambiente do experimento: ns-3.49 + 5G-LENA (nr) + OFSwitch13 + EvalVid.
#
# Parte da imagem da disciplina (ns-3 ja compilado com nr, ofswitch13 e evalvid) e acrescenta:
#   - ffmpeg, GPAC (MP4Box) e bibliotecas Python de analise;
#   - o patch do cliente/servidor EvalVid (repeticao do pedido de video);
#   - o programa de simulacao e os scripts deste repositorio.
#
# NOTA: o CMD padrao da imagem base e "mkdir -p /ns-3.49 && cp -a /vol/. /ns-3.49/", que so copia
# arquivos e termina. Por isso o CMD abaixo e "bash".
FROM vitordrsilva/ns3-adaptado:completo

ENV DEBIAN_FRONTEND=noninteractive \
    NS3=/ns-3.49/ns-3.49 \
    LD_LIBRARY_PATH=/ns-3.49/ns-3.49/build/lib

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        ffmpeg gpac time \
        python3-numpy python3-scipy python3-matplotlib python3-pandas \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /ns-3.49/ns-3.49

# patch do EvalVid + programa de simulacao, e recompilacao
COPY src/evalvid-patch/ /tmp/evalvid-patch/
COPY src/scratch/pingpong-sdn-evalvid.cc scratch/pingpong-sdn-evalvid.cc
RUN cp /tmp/evalvid-patch/*.cc /tmp/evalvid-patch/*.h evalvid/model/ \
 && ./ns3 build \
 && test -x build/scratch/ns3.49-pingpong-sdn-evalvid-default

# scripts do experimento e dados de referencia (para a verificacao de reprodutibilidade)
COPY tools/ work/tools/
COPY results/campanha_dados.tgz work/reference/campanha_dados.tgz
RUN sed -i 's/\r$//' work/tools/*.sh work/tools/*.py && chmod +x work/tools/*.sh

CMD ["bash"]
