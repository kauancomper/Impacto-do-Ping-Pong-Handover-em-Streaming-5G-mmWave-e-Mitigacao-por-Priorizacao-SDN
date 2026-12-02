<div align="center">

# Impacto do Ping-Pong Handover em Streaming 5G mmWave e Mitigação por Priorização SDN

**Artigo científico + código, dados e ambiente reprodutível**

![ns-3](https://img.shields.io/badge/ns--3-3.49-1f77b4)
![5G-LENA](https://img.shields.io/badge/5G--LENA-nr-2ca02c)
![OpenFlow](https://img.shields.io/badge/OpenFlow-1.3%20(OFSwitch13)-ff7f0e)
![EvalVid](https://img.shields.io/badge/EvalVid-PSNR%20%7C%20SSIM%20%7C%20MOS-9467bd)
![Docker](https://img.shields.io/badge/Docker-reprodut%C3%ADvel-2496ED?logo=docker&logoColor=white)
![Artigo](https://img.shields.io/badge/artigo-SBC%20(LaTeX)-b22222)

Kauan Comper · Andrey Guido · Josué Moura · Vitor Daniel
<br>Sistemas de Informação — IGE/FACEEL — Universidade Federal do Sul e Sudeste do Pará (UNIFESSPA)
<br>Disciplina de Gerência de Redes de Computadores · 3ª avaliação prática (Tema 1)

[**Ler o artigo**](paper/full_paper.pdf) ·
[Resultados](results/resumo.txt) ·
[Como reproduzir](#8-como-reproduzir) ·
[Documentação técnica](docs/DOCUMENTACAO.md)

</div>

---

## Sumário

1. [Sobre o artigo](#1-sobre-o-artigo)
2. [Em números](#2-em-números)
3. [Versões do artigo](#3-versões-do-artigo)
4. [O que há de novo](#4-o-que-há-de-novo)
5. [Rigor e confiabilidade](#5-rigor-e-confiabilidade)
6. [Cenário e método](#6-cenário-e-método)
7. [Estrutura do projeto](#7-estrutura-do-projeto)
8. [Como reproduzir](#8-como-reproduzir)
9. [Referência das opções e das saídas](#9-referência-das-opções-e-das-saídas)
10. [Atualizar o artigo com novos resultados](#10-atualizar-o-artigo-com-novos-resultados)
11. [Solução de problemas](#11-solução-de-problemas)
12. [Limitações](#12-limitações)
13. [Trabalhos futuros](#13-trabalhos-futuros)
14. [Como citar](#14-como-citar)
15. [Licença e créditos](#15-licença-e-créditos)

---

## 1. Sobre o artigo

Em ondas milimétricas (FR2, 28 GHz) o 5G depende de células densas, o que faz o usuário em movimento trocar de célula com frequência e favorece o **efeito ping-pong**: ir da célula *A* para a *B* e voltar a *A* em poucos segundos. Para o vídeo comprimido isso é especialmente ruim, porque o quadro **I** é a referência de todo o GoP.

Este trabalho **simula** *streaming* de vídeo em uma rede 5G NR multicélula e responde, com estatística (IC 95%, testes pareados, 5 sementes), a três perguntas:

| # | Pergunta | Resposta curta |
|---|---|---|
| **P1** | O ping-pong prejudica mais os quadros **I** do que os **P/B**? | Sim, mas **moderadamente**: I perde 1,2 a 1,3× mais que B (p < 0,01). Não é a degradação "drástica" esperada, porque as perdas vêm em rajadas que atingem qualquer quadro. |
| **P2** | Quanto uma **priorização SDN** no *backhaul* mitiga as perdas? | Melhora tudo nas 5 de 5 sementes (perda −5 a −6 p.p., atraso −4,5 a −9 ms, PSNR +1,1 a +1,6 dB), mas **só reduz 2 a 4 p.p. dentro das janelas de ping-pong**, contra 7 a 9 p.p. fora delas. |
| **P3** | Vídeos de movimentação diferente se comportam de forma diferente? | A perda é equivalente, mas o vídeo de **alta movimentação perde mais qualidade** (SSIM −0,014 a −0,017), porque seus quadros P e B são ~2× maiores. O SDN reduz essa diferença. |

> **Conclusão central:** o SDN do lado SGi mitiga o **congestionamento do *backhaul***, mas **não a interrupção da interface aérea** causada pelo handover. Quem concentra a perda restante são as janelas de ping-pong: lá a perda de quadros é de 1,7 a 1,8× a de fora.

**Palavras-chave:** 5G NR · mmWave · ping-pong handover · SDN/OpenFlow · qualidade de vídeo (QoE) · NS-3 · 5G-LENA · EvalVid.

---

## 2. Em números

<div align="center">

| Ajuste do handover A3 | Handovers/UE/min | Handovers em ping-pong | Perda de pacotes<br>baseline → **SDN** | Atraso<br>baseline → **SDN** | PSNR<br>baseline → **SDN** |
|---|:-:|:-:|:-:|:-:|:-:|
| **A** — 1 dB / 40 ms | 52 | 78% | 18,2% → **12,2%** | 32,0 → **23,0 ms** | 40,9 → **42,6 dB** |
| **B** — 3 dB / 160 ms | 35 | 71% | 16,4% → **11,2%** | 34,9 → **30,4 ms** | 41,6 → **42,7 dB** |
| **C** — 6 dB / 480 ms | 8 | 18% | 13,9% → **8,8%** | 40,0 → **33,6 ms** | 42,0 → **43,5 dB** |

</div>

**Relação entre taxa de handover e perda.** Mais handovers significam mais perda: entre as 15 rodadas de cada cenário, a perda de pacotes cresce com a taxa de handover (ρ de Spearman = **0,81** no baseline e 0,71 com SDN), cerca de +1 ponto de perda a cada +10 handovers por UE por minuto. Amortecer o handover reduz a perda, mas ao custo de maior atraso (32 → 40 ms de A para C), cuja causa não foi isolada.

<div align="center">

![QoS e QoE por ajuste de handover, cenário e vídeo](results/fig_main.png)

<sub>QoS e QoE por ajuste de handover, cenário e vídeo (barras de erro: IC 95%).</sub>

![Perda de quadros I, P e B fora de handover, em handover normal e em ping-pong](results/fig_frames.png)

<sub>Perda de quadros por tipo: fora de handover (F), em handover normal (H) e em ping-pong (PP).</sub>

![Taxa de handover e perda](results/fig_dose.png)

<sub>Dose-resposta: perda por rodada em função da taxa de handover.</sub>

</div>

---

## 3. Versões do artigo

Três versões independentes, com as mesmas conclusões e os mesmos números, no template oficial da SBC:

| Versão | Páginas | PDF | O que tem |
|---|:-:|---|---|
| **Resumo expandido** | 4 | [`resumo_expandido.pdf`](paper/resumo_expandido.pdf) | Problema, método, resultados principais e conclusão, de forma condensada; cabe no limite de 3 a 4 laudas do enunciado |
| **Short paper** | 7 | [`short_paper.pdf`](paper/short_paper.pdf) | Acrescenta arquitetura, tabela de parâmetros, QoS/QoE em tabela, testes pareados, PSNR no tempo e dose-resposta |
| **Full paper** | 10 | [`full_paper.pdf`](paper/full_paper.pdf) | Versão completa: 8 tabelas, 6 figuras, discussão detalhada e ameaças à validade |

> O enunciado da disciplina chama de *short paper* o artigo de 3 a 4 laudas; aqui essa versão se chama **resumo expandido**, e o nome *short paper* ficou com a de 7 páginas. Se a equipe preferir outra correspondência, basta renomear os arquivos.

---

## 4. O que há de novo

- **Cenário reprodutível ponta a ponta** que une quatro ferramentas que raramente aparecem juntas: 5G NR mmWave multicélula com handover A3/X2 (5G-LENA), switch OpenFlow 1.3 com filas de prioridade e *meters* (OFSwitch13), e qualidade de vídeo por quadro com PSNR, SSIM e MOS (EvalVid).
- **Classificação dos handovers em ping-pong e normais**, com a perda de quadros I, P e B medida **dentro de cada tipo de janela**, o que isola o efeito do ping-pong do efeito do congestionamento.
- **Dois vídeos de perfis distintos** (baixa e alta movimentação, GoP I-B-B-P) para responder se o resultado depende do conteúdo.
- **Análise estatística rigorosa**: comparação pareada por semente (mesma mobilidade em baseline e SDN), IC 95% de *t* de Student, teste *t* pareado e relação dose-resposta entre taxa de handover e perda.
- **Honestidade sobre o que não deu certo**: a hipótese de degradação "drástica" dos quadros I **não foi confirmada**, e o artigo diz isso, junto com as ameaças à validade.

---

## 5. Rigor e confiabilidade

- **Pareamento por semente:** a mesma semente gera a mesma mobilidade em baseline e SDN, então a comparação baseline × SDN é pareada.
- **Gerador de *traces* validado:** o `mp4trace` original dá *segfault* no container; `tools/make_st.py` o substitui e foi comparado ao `st_highway_cif.st` original do EvalVid (gerado pelo `mp4trace` verdadeiro): **0 divergências em 2000 quadros**.
- **Cadeia de QoE validada com perdas sintéticas conhecidas** (`tools/test_qoe_chain.py`): sem perda reproduz a referência (49,09 dB, SSIM 0,9932).
- **Análise reproduzível byte a byte:** refazer a análise a partir de [`results/campanha_dados.tgz`](results/campanha_dados.tgz) gera tabelas e testes idênticos aos versionados.
- **Simulação reproduzida em imagem construída do zero:** `make smoke` simulou do início a rodada A/SDN/semente 1 (593 handovers, 323 pares de ping-pong) e as 51 comparações com a campanha publicada (contagens de handover e QoS, perda de quadros I, PSNR e SSIM de cada UE) deram valores **idênticos**, com todas as casas decimais (`RESULTADO: REPRODUZIDO`).
- **14 armadilhas de modelagem documentadas** e resolvidas (enlace CSMA do ns-3 saturando em ~7 Mb/s, *meter* do OpenFlow estrangulando o tráfego, potência do UE, buffer RLC, formato do *trace* etc.), em [`docs/DOCUMENTACAO.md`](docs/DOCUMENTACAO.md).
- **Honestidade estatística:** com n = 5 o teste de Wilcoxon exato não pode ter p < 0,0625; o artigo reporta o teste *t* pareado e a contagem de sementes (5 de 5) em vez de esconder essa limitação.

---

## 6. Cenário e método

```mermaid
flowchart LR
    V["Vídeos 720p MPEG-4<br/>GoP I-B-B-P<br/>(baixa e alta movimentação)"] --> S["Servidor EvalVid<br/>+ tráfego UDP concorrente"]
    S -- "1 Gb/s" --> SW{{"Switch OpenFlow 1.3<br/>baseline: learning switch<br/>SDN: prioridade + meter"}}
    C["Controlador SDN"] -. OpenFlow .-> SW
    SW -- "gargalo 150 Mb/s" --> P["EPC / PGW"]
    P -- "S1-U / X2" --> G["6 gNBs · 28 GHz · UMi<br/>handover A3"]
    G -.-> U["18 UEs móveis<br/>8 de vídeo + 10 concorrentes"]
```

| Elemento | Configuração |
|---|---|
| Acesso (RAN) | 6 gNBs em grade 3×2, 100 m entre sítios, 10 m de altura; 28 GHz, 100 MHz, numerologia 3; painel 4×4, 30 dBm; TDD `DL\|DL\|DL\|F\|UL` repetido |
| UEs | 18 (8 de vídeo, 10 concorrentes); painel 2×2, 23 dBm; *RandomWaypoint* a 5–10 m/s |
| Canal | UMi 3GPP, LOS/NLOS atualizado a cada 100 ms (mecanismo de bloqueio), *beamforming* a cada 20 ms |
| Handover | A3 sobre X2: **A** 1 dB/40 ms · **B** 3 dB/160 ms · **C** 6 dB/480 ms |
| *Backhaul* | switch–PGW 150 Mb/s (gargalo), servidor–switch 1 Gb/s, filas de 500 pacotes, *buffer* RLC de 256 KB por UE |
| Vídeos | 30 s, 1280×720, 30 quadros/s, MPEG-4, GoP I-B-B-P de 12 quadros: `V_baixo` 1,8 Mb/s e `V_alto` 3,0 Mb/s |
| Tráfego concorrente | UDP *on/off* (exp., média 0,5 s), 20 Mb/s em ON, pacotes de 1400 B, a partir de 3 s |
| Cenário 1 (baseline) | switch como *learning switch*, fila única |
| Cenário 2 (SDN) | vídeo (UDP, portas de origem 5000–5007) na fila de prioridade 0; demais UDP na fila 1 sob *meter* de 80 Mb/s |
| Campanha | 3 ajustes × 2 cenários × 5 sementes = **30 rodadas** de 36 s simulados |

**Pipeline de uma rodada:**

1. **Vídeos** (`tools/prepare_videos.sh`): o `highway_cif.mp4` do EvalVid é ampliado para 720p e codificado em MPEG-4 com GoP I-B-B-P. `V_baixo` é o clipe original; `V_alto` é o mesmo clipe a 3× a velocidade. `tools/make_st.py` gera o *trace* do emissor a partir do mp4.
2. **Simulação** (`src/scratch/pingpong-sdn-evalvid.cc`): rede 5G com handover e switch OpenFlow; grava os registros do EvalVid (`sd`/`rd`), os fluxos, os handovers e o rádio.
3. **Processamento** (`tools/process_run.py`): QoS por pacote, perda por quadro (I/P/B), associação às janelas de handover e QoE (EvalVid `etmp4` → ffmpeg → `psnr`/SSIM contra o vídeo bruto; MOS pelo mapeamento do EvalVid).
4. **Análise** (`tools/analyze.py`): média por semente, IC 95%, testes pareados, dose-resposta, tabelas LaTeX e figuras.

---

## 7. Estrutura do projeto

```
pingpong-5g-sdn/
├── README.md                      este arquivo
├── CITATION.cff                   metadados de citação (botão "Cite this repository")
├── Dockerfile                     ambiente: imagem da disciplina + ffmpeg/GPAC/Python + patch + simulação
├── docker-compose.yml             container ns3-pingpong e volumes (video, out, analysis)
├── Makefile                       atalhos: build, up, videos, smoke, campaign, analyze, export, paper...
├── .gitattributes                 força fins de linha LF (CRLF quebra os scripts no container)
├── .gitignore  .dockerignore
│
├── src/
│   ├── scratch/
│   │   └── pingpong-sdn-evalvid.cc   simulação NS-3 (rede 5G, switch OpenFlow, EvalVid, traces)
│   └── evalvid-patch/                módulo EvalVid com 5 mudanças (GPL-2.0), ver README da pasta
│       ├── evalvid-client.{cc,h}     cliente repete o pedido de vídeo até receber dados
│       ├── evalvid-server.{cc,h}     servidor ignora pedidos repetidos
│       └── README.md
│
├── tools/                         tudo roda DENTRO do container (em work/tools)
│   ├── prepare_videos.sh          gera os 2 vídeos, trilha de hint, traces st_* e referências brutas
│   ├── make_st.py                 gera o trace do emissor (substitui o mp4trace); valida com --check
│   ├── run_campaign.sh            campanha: ajustes × cenários × sementes, em paralelo
│   ├── scheduler.sh               limita quantas simulações rodam juntas (SIGSTOP/SIGCONT)
│   ├── process_run.py             pós-processa uma rodada: QoS, quadros, ping-pong, QoE
│   ├── analyze.py                 estatística, tabelas LaTeX/CSV e figuras
│   ├── pipeline.sh                vídeos → campanha → análise
│   ├── smoke.sh                   1 rodada completa + comparação com a campanha publicada
│   ├── check_reproducibility.py   compara uma rodada nova com a de referência (campanha_dados.tgz)
│   ├── test_qoe_chain.py          valida a cadeia de QoE com perdas sintéticas conhecidas
│   └── make_arch_fig.py           figura da arquitetura
│
├── results/                       saídas da campanha publicada (5 sementes)
│   ├── resumo.txt                 tudo em texto: tabelas, testes, perdas por janela, correlações
│   ├── campanha_dados.tgz         métricas, handovers, fluxos e rádio das 30 rodadas (entrada da análise)
│   ├── tab_all.csv  tab_run.csv  tab_video.csv  tests_base_vs_sdn.csv  tests_low_vs_high.csv
│   ├── frame_loss_windows.csv  corr_pingpong.csv  dose_resposta.csv  sessions_started_fraction.csv
│   ├── tab_*.tex                  tabelas LaTeX geradas
│   └── fig_*.pdf / fig_*.png      figuras (main, frames, ho, tl, dose, psnr_ts, qos, qoe, arch)
│
├── paper/                         artigo no template da SBC
│   ├── resumo_expandido.{tex,pdf} 4 páginas  (resumo_expandido_1a3.tex, resumo_expandido_4a5.tex,
│   │                                          resumo_expandido_abstract_en.tex, resumo_expandido_resumo_pt.tex)
│   ├── short_paper.{tex,pdf}      7 páginas  (short_paper_1a3.tex, short_paper_4a5.tex)
│   ├── full_paper.{tex,pdf}       10 páginas (full_paper_1a3.tex, full_paper_4a5.tex)
│   ├── abstract_en.tex  resumo_pt.tex         resumos do short paper e do full paper
│   ├── refs.bib                   bibliografia comum às três versões
│   ├── tab_*.tex  fig_*.pdf       tabelas e figuras usadas pelos .tex (copiadas de results/)
│   ├── sbc-template.sty  sbc.bst  caption2.sty   template oficial da SBC
│   └── Makefile                   compila as três versões
│
└── docs/
    └── DOCUMENTACAO.md            problemas encontrados (14), decisões, limitações e pendências
```

---

## 8. Como reproduzir

### 8.1 Requisitos

| Item | Detalhe |
|---|---|
| Docker | com **Compose v2** (`docker compose`, não `docker-compose`) e o daemon em execução (no Windows/macOS, o Docker Desktop aberto) |
| Disco | ~25 GB livres: a imagem tem ~11 GB e os vídeos brutos em YUV ocupam ~2,5 GB no volume |
| Memória | ~200 MB por simulação em execução; 8 GB de RAM bastam para 8 em paralelo |
| CPU | uma simulação usa 1 núcleo; mais núcleos permitem mais rodadas em paralelo |
| `make` | opcional (no Windows use WSL ou os comandos "sem `make`" abaixo) |
| LaTeX | opcional, só para recompilar o artigo (`pdflatex` + `bibtex`; TeX Live ou MiKTeX) |

A imagem base `vitordrsilva/ns3-adaptado:completo` já traz o ns-3.49 compilado com `nr`, `ofswitch13` e `evalvid`; se não estiver local, o Docker a baixa do Docker Hub.

### 8.2 Passo 1 — construir a imagem e subir o container

```bash
git clone <url-do-repositorio>
cd pingpong-5g-sdn
docker compose up -d --build        # ~2 min no primeiro build
docker compose ps                   # deve listar ns3-pingpong como "Up"
```

O `Dockerfile` instala ffmpeg, GPAC e as bibliotecas Python de análise, aplica o patch do EvalVid, recompila o ns-3 com a simulação deste repositório e define `CMD ["bash"]` (o `CMD` original da imagem base só copia arquivos e termina, o que fazia o container sair na hora).

### 8.3 Passo 2 — escolher o nível de reprodução

| Nível | O que reproduz | Com `make` | Sem `make` | Tempo |
|---|---|---|---|---|
| **1** | Tabelas, testes e figuras a partir dos dados publicados | `make analyze-reference` | `docker compose exec -T ns3 bash -c "mkdir -p work/out && tar xzf work/reference/campanha_dados.tgz -C work/out && python3 -I work/tools/analyze.py work/out/camp work/analysis"` | segundos |
| **2** | Uma rodada completa, comparada com a campanha publicada | `make videos && make smoke` | `docker compose exec -T ns3 bash work/tools/prepare_videos.sh` e depois `docker compose exec -T ns3 bash work/tools/smoke.sh` | ~15 min |
| **3** | A campanha inteira (30 rodadas) e a análise | `make pipeline` | `docker compose exec -T ns3 bash work/tools/pipeline.sh` | várias horas |

**Nível 1** é o mais rápido e confirma que a estatística, as tabelas e as figuras do artigo saem dos dados versionados. **Nível 2** confirma que o simulador, o EvalVid e o processamento reproduzem os mesmos números: mesma semente e mesmo código dão exatamente os mesmos resultados, então o `smoke.sh` termina com `RESULTADO: REPRODUZIDO` (se algum valor divergir, ele lista quais); isso foi verificado na imagem deste repositório, com todas as 51 comparações idênticas. **Nível 3** refaz tudo do zero.

### 8.4 Passo 3 — campanha completa (nível 3) com controle

```bash
# vídeos (uma vez; ~10 s)
make videos
# campanha: SEEDS sementes, PAR rodadas em paralelo, CFGS ajustes de handover
docker compose exec -T ns3 env CFGS="A B C" bash work/tools/run_campaign.sh 5 8 work/out/camp
# análise
make analyze
# copiar para ./out
make export
```

- **Duração:** uma rodada de 36 s simulados leva ~20 a 35 min de CPU. Com 8 em paralelo a campanha publicada levou cerca de 2 a 3 h em um notebook de 24 threads. Mais de ~8 em paralelo não ajuda: com 20 processos cada rodada ficou ~2,4× mais lenta.
- **Retomar:** o `run_campaign.sh` pula as rodadas que já têm `metrics_ue.json`, então basta rodá-lo de novo.
- **Mais sementes:** `run_campaign.sh 10 8 work/out/camp` roda as sementes 6 a 10 (as 1 a 5 são puladas); depois rode a análise.
- **Controlar a carga:** se iniciar mais rodadas do que o desejado, `bash work/tools/scheduler.sh 8` (dentro do container) mantém só 8 ativas e congela as demais.
- **Desligar o computador mata as simulações em andamento** (o NS-3 não salva estado). Os volumes Docker preservam o que já terminou; as rodadas interrompidas recomeçam do zero.

### 8.5 Rodar uma única simulação à mão

```bash
docker compose exec ns3 bash
# dentro do container (diretório /ns-3.49/ns-3.49):
build/scratch/ns3.49-pingpong-sdn-evalvid-default \
    --RngRun=1 --scenario=1 --hyst=1 --ttt=40 --outDir=work/out/exemplo
python3 -I work/tools/process_run.py work/out/exemplo      # QoS, quadros, ping-pong, QoE
```

`--scenario=0` é o baseline e `--scenario=1` é o SDN. Todas as opções estão na [seção 9](#91-opções-da-simulação).

### 8.6 Recompilar o artigo

```bash
make paper                          # as três versões, em paper/
# ou, manualmente (troque o nome para short_paper ou resumo_expandido):
cd paper
pdflatex full_paper && bibtex full_paper && pdflatex full_paper && pdflatex full_paper
```

No TeX Live (Linux) instale `texlive-latex-extra`, `texlive-lang-portuguese` e `texlive-fonts-recommended`. No MiKTeX habilite a instalação automática de pacotes.

### 8.7 Atalhos do `make`

| Comando | O que faz |
|---|---|
| `make build` / `make up` / `make down` | constrói a imagem / sobe o container / derruba o container |
| `make shell` | abre um shell no container |
| `make videos` | gera vídeos, trilha de *hint*, *traces* e referências brutas |
| `make smoke` | uma rodada completa e comparação com a campanha publicada |
| `make campaign SEEDS=5 PAR=8` | campanha completa |
| `make analyze` / `make analyze-reference` | análise da campanha simulada / dos dados publicados |
| `make pipeline` | vídeos + campanha + análise |
| `make export` | copia a análise para `./out` |
| `make paper` / `make clean-paper` | compila / limpa os artigos |

---

## 9. Referência das opções e das saídas

### 9.1 Opções da simulação

Binário: `build/scratch/ns3.49-pingpong-sdn-evalvid-default`. O padrão de cada opção é o valor usado no artigo (a semente é a opção padrão do ns-3, `--RngRun`).

| Opção | Padrão | Significado |
|---|---|---|
| `--RngRun` | 1 | semente (mesma semente = mesma mobilidade em baseline e SDN) |
| `--scenario` | 0 | 0 = baseline (*learning switch*), 1 = SDN (prioridade + *meter*) |
| `--simTime` | 36 | duração em s (os vídeos precisam de ~33 s) |
| `--nVideo` / `--nBg` | 8 / 10 | UEs de vídeo / UEs de tráfego concorrente |
| `--frequency` / `--bandwidth` | 28e9 / 100e6 | portadora e banda em Hz |
| `--numerology` | 3 | numerologia NR (120 kHz) |
| `--txPower` / `--ueTxPower` | 30 / 23 | potência dos gNBs / UEs em dBm |
| `--isd` | 100 | distância entre gNBs em m |
| `--speedMin` / `--speedMax` | 5 / 10 | velocidade dos UEs em m/s (*RandomWaypoint*) |
| `--hyst` / `--ttt` | 1 / 40 | histerese (dB) e *time-to-trigger* (ms) do A3 |
| `--disableHo` | false | desliga o handover (controle) |
| `--bhRate` | 150 | gargalo do *backhaul* em Mb/s |
| `--bgRate` | 20 | taxa em ON de cada UE concorrente em Mb/s |
| `--bgMeter` / `--meterBurst` | 80 / 200 | *meter* do SDN (Mb/s) e seu *burst* (kb); `--bgMeter=0` deixa só a prioridade de fila |
| `--queue` | 500 | tamanho das filas do switch em pacotes |
| `--rlcBuf` | 262144 | *buffer* RLC por UE em bytes |
| `--beamPeriod` | 20 | período do *beamforming* em ms |
| `--blockage` | false | liga o modelo de bloqueio do 3GPP (não usado no artigo) |
| `--pattern` | `DL\|DL\|DL\|F\|UL\|DL\|DL\|DL\|F\|UL\|` | padrão TDD |
| `--videoDir` / `--outDir` | `work/video` / `work/out/test` | pasta dos *traces* `st_*` / pasta de saída |

### 9.2 Saídas de uma rodada

Cada rodada da campanha fica em `work/out/camp/c<ajuste>_s<cenário>_r<semente>/`, por exemplo `cA_s1_r1` (ajuste A, SDN, semente 1). `s0` é o baseline e `s1` é o SDN.

| Arquivo | Gerado por | Conteúdo |
|---|---|---|
| `sd_ue<i>`, `rd_ue<i>` | simulação | registros do EvalVid: pacotes enviados e recebidos de cada UE de vídeo |
| `flows.csv` | simulação | estatísticas por fluxo (FlowMonitor) |
| `ho.csv` | simulação | eventos de handover (início, fim, célula de origem e destino) por UE |
| `radio.csv` | simulação | série temporal por UE (a cada 100 ms): SINR, RSRP, RSRQ, MCS e célula servidora |
| `summary.txt`, `diag.txt` | simulação | parâmetros da rodada e contadores de diagnóstico dos enlaces |
| `evalvid/` | processamento | saídas do `etmp4` (perda, atraso, taxa por UE) |
| `metrics_ue.json` | processamento | métricas por UE de vídeo: QoS, perda de quadros I/P/B (total, em handover, em ping-pong), PSNR, SSIM, MOS |
| `metrics_run.json` | processamento | métricas da rodada: handovers, ping-pongs, SINR, MCS, vazão do tráfego concorrente |

A análise (`work/analysis`, ou `results/` na versão publicada) gera: `resumo.txt`, `tab_*.csv` e `tab_*.tex` (tabelas), `tests_*.csv` (testes pareados), `frame_loss_windows.csv`, `corr_pingpong.csv`, `dose_resposta.csv`, `sessions_started_fraction.csv` e as figuras `fig_*`.

---

## 10. Atualizar o artigo com novos resultados

Depois de rodar uma campanha nova (por exemplo, com mais sementes), os números e as figuras do artigo precisam ser trocados:

```bash
make export                                          # copia a análise para ./out/analysis
cp out/analysis/fig_*.pdf out/analysis/tab_*.tex paper/
cp out/analysis/* results/                           # opcional: atualiza os resultados versionados
make paper
```

**Atenção:** os `.tex` do artigo citam números **escritos no texto** (por exemplo "18,2% para 12,2%", "ρ = 0,81", "p < 0,01"), não só os das tabelas. Com uma campanha nova, confira `results/resumo.txt` e atualize esses trechos em `paper/full_paper_*.tex`, `short_paper_*.tex` e `resumo_expandido_*.tex`. O texto atual corresponde exatamente à campanha publicada em `results/`.

---

## 11. Solução de problemas

| Sintoma | Causa e solução |
|---|---|
| `failed to connect to the docker API` / `daemon is not running` | Docker Desktop fechado. Abra-o e espere o daemon subir (`docker info` deve responder). |
| `docker: 'compose' is not a docker command` | Docker Compose v1. Instale o Compose v2 (`docker compose`). |
| `make: command not found` (Windows) | Use WSL ou os comandos "sem `make`" das seções 8.3 e 8.7. |
| O container sai logo depois de subir | Estaria usando a imagem base direta: o `CMD` dela só copia arquivos. Use `docker compose up -d` deste repositório (o `CMD` é `bash`). |
| `container name "/ns3-pingpong" is already in use` | `docker compose down` e suba de novo. |
| `bash\r: No such file or directory` ou `$'\r': command not found` | Fins de linha CRLF nos scripts. O `.gitattributes` força LF no checkout; se já clonou errado, `sed -i 's/\r$//' tools/*.sh tools/*.py` e reconstrua a imagem. |
| `Couldn't find relevant video track` (etmp4) | O mp4 original precisa de trilha de *hint*. O `prepare_videos.sh` já cria `v_*_hint.mp4`; rode `make videos`. |
| `sd incomplete` (etmp4) | A simulação terminou antes do vídeo acabar. Use `--simTime` ≥ 36. |
| `Cannot RX SRS while TX` (NS-3) | Padrão TDD todo "F". Use o padrão do artigo (`--pattern` padrão), que já tem slots de UL dedicados. |
| Vídeo "não iniciou" em algumas sessões | Ocorre em ~2,9% das sessões (pedido de vídeo perdido por enlace de subida fraco em mmWave); o artigo reporta e exclui essas sessões das médias. |
| Simulações muito lentas | O padrão (buffer RLC de 256 KB, 8 em paralelo) já é o ajustado. Com o buffer RLC padrão do NR (10 MB) a simulação fica muito mais lenta, porque cada handover encaminha o buffer via X2. |
| `Missing \begin{document}` ao compilar o artigo | `.aux` corrompido por uma compilação interrompida: apague `paper/*.aux`, `*.bbl`, `*.blg` e compile de novo. |
| No PowerShell, `"$n.tex"` não funciona em laços | Escreva `"$($n).tex"`. |
| `docker cp` no Git Bash converte caminhos | Prefixe o comando com `MSYS_NO_PATHCONV=1`. |

Mais detalhes sobre cada armadilha de modelagem (enlace CSMA, *meter* OpenFlow, potência do UE, buffer RLC, formato do *trace*) em [`docs/DOCUMENTACAO.md`](docs/DOCUMENTACAO.md).

---

## 12. Limitações

Declaradas também no artigo:

- Apenas **5 sementes** e **3 ajustes** de handover; o ajuste C foi incluído depois de ver os primeiros resultados.
- **7 de 240 sessões de vídeo (2,9%)** não iniciaram em 36 s e foram excluídas das médias.
- As janelas de handover (−50/+200 ms) são uma heurística e podem atribuir ao handover perdas de outra origem.
- O bloqueio mmWave é modelado só pela transição LOS/NLOS do UMi; o tráfego concorrente é UDP; os dois vídeos vêm do mesmo conteúdo.
- O SDN atua **apenas no lado SGi**, sem acesso ao plano da rede de acesso: por isso não recupera a perda gerada no handover.
- O aumento do atraso com handover amortecido (32 → 40 ms de A para C) não teve a causa isolada.

---

## 13. Trabalhos futuros

- Controlador SDN que **reage a eventos de handover** (por exemplo, reservando banda ao fluxo do UE em transição).
- **Conectividade dupla** para reduzir a interrupção no acesso.
- **Prioridade por tipo de quadro** (marcação DSCP dos quadros I).
- Modelo de **bloqueio explícito** do 3GPP, tráfego concorrente **TCP**, mais sementes e mais vídeos.

---

## 14. Como citar

```bibtex
@misc{comper2026pingpong,
  author = {Comper, Kauan and Guido, Andrey and Moura, Josué and Daniel, Vitor},
  title  = {Impacto do Ping-Pong Handover em Streaming 5G mmWave e Mitigação por Priorização SDN},
  year   = {2026},
  note   = {Trabalho da disciplina de Gerência de Redes de Computadores, UNIFESSPA. Código, dados e artigo.}
}
```

Há também um [`CITATION.cff`](CITATION.cff) (o GitHub mostra o botão "Cite this repository").

---

## 15. Licença e créditos

**Licença: ainda não definida.** O repositório contém arquivos **GPL-2.0** de terceiros (`src/evalvid-patch/`, módulo EvalVid com 5 mudanças nossas, ver [o README da pasta](src/evalvid-patch/README.md)) e o programa em `src/scratch/` usa o ns-3, também GPL-2.0; escolha uma licença compatível (por exemplo GPL-2.0) e adicione o arquivo `LICENSE`. Os arquivos `paper/sbc-template.sty`, `paper/sbc.bst` e `paper/caption2.sty` vêm do template oficial da SBC.

**Créditos:** feito com [ns-3](https://www.nsnam.org/), [5G-LENA](https://5g-lena.cttc.es/) (CTTC), [OFSwitch13](https://github.com/ljerezchaves/ofswitch13) (L. J. Chaves), [EvalVid](http://www2.tkn.tu-berlin.de/research/evalvid/) (Klaue et al.) e a imagem `vitordrsilva/ns3-adaptado` usada pela turma.

**Pendências antes de publicar:** definir a licença e confirmar com o professor qual versão do artigo entregar.
