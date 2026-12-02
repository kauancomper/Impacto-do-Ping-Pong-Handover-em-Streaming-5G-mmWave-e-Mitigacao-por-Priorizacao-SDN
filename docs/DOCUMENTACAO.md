# Documentação do trabalho — Tema 1 (Ping-pong handover em streaming 5G mmWave)

Grupo 2 · Gerência de Redes de Computadores (UNIFESSPA) · 3ª avaliação prática.
Este documento reúne o que foi feito, o que foi descoberto e corrigido no caminho, os resultados, as limitações e o que ainda falta a equipe fechar.

---

## 1. Visão geral

**Tema 1 do enunciado:** avaliar o impacto do *ping-pong handover* em *streaming* 5G em ondas milimétricas (FR2) e como o SDN pode mitigar perdas, comparando a perda de quadros **I** com a de **P/B**.

**Pilha usada (dentro do container `vitordrsilva/ns3-adaptado:completo`):** ns-3.49 + 5G-LENA (`nr`) + OFSwitch13 (OpenFlow 1.3) + porte do EvalVid.

**Conteúdo do repositório:**

| Pasta / arquivo | Conteúdo |
|---|---|
| `Dockerfile`, `docker-compose.yml`, `Makefile` | Ambiente reprodutível (imagem da disciplina + ffmpeg/GPAC/Python + patch + simulação) e atalhos |
| `paper/resumo_expandido.pdf` | **Resumo expandido**, 4 páginas (a que cabe no "3 a 4 laudas" do enunciado) |
| `paper/short_paper.pdf` | **Short paper**, 7 páginas (mesmas conclusões, com arquitetura, tabelas de QoS/QoE, testes pareados e dose-resposta) |
| `paper/full_paper.pdf` | **Full paper**, 10 páginas (8 tabelas e 6 figuras, discussão detalhada e ameaças à validade) |
| `results/` | Tabelas (CSV/LaTeX), figuras (PDF/PNG), `resumo.txt`, `campanha_dados.tgz` (dados das 30 rodadas) |
| `src/scratch/pingpong-sdn-evalvid.cc` | Simulação NS-3 |
| `src/evalvid-patch/` | Patch no módulo EvalVid do ns-3 |
| `tools/` | Scripts: vídeos, campanha, processamento, análise, agendador, verificação |
| `docs/DOCUMENTACAO.md` | Este documento |

---

## 2. Cenário simulado

- **Acesso:** 6 gNBs em grade 3×2 (100 m entre sítios), 28 GHz, 100 MHz, numerologia 3, canal UMi 3GPP (LOS/NLOS atualizado a cada 100 ms), beamforming atualizado a cada 20 ms, handover A3 sobre X2.
- **UEs:** 18, com mobilidade *RandomWaypoint* (5–10 m/s). 8 recebem vídeo (4 de cada tipo) e 10 recebem tráfego concorrente UDP *on/off* (20 Mb/s em ON).
- **Vídeos:** 30 s, 1280×720, 30 fps, MPEG-4, GoP de 12 quadros I-B-B-P. `V_baixo` (baixa movimentação, 1,8 Mb/s) e `V_alto` (mesmo conteúdo a 3×, 3,0 Mb/s). Referência de PSNR/SSIM: vídeo **bruto** (sem perdas: 49 dB / SSIM 0,993).
- **Núcleo/SDN:** servidor → switch OpenFlow → PGW. O enlace switch–PGW é o gargalo (150 Mb/s, fila de 500 pacotes).
  - **Cenário 1 (baseline):** *learning switch*, fila única.
  - **Cenário 2 (SDN):** o vídeo (UDP, portas de origem 5000–5007) vai para a fila de prioridade 0; o demais UDP vai para a fila 1 sob um *meter* de 80 Mb/s.
- **Três ajustes do A3 (histerese/TTT):** **A** 1 dB/40 ms, **B** 3 dB/160 ms, **C** 6 dB/480 ms.
- **Campanha:** 3 ajustes × 2 cenários × **5 sementes** = 30 rodadas de 36 s simulados. Mesma semente = mesma mobilidade em baseline e SDN (comparação pareada).
- **Definição de ping-pong:** retorno à célula anterior em até 2 s (os dois handovers do par são marcados). Perdas associadas a janelas de −50/+200 ms em torno de cada handover.

---

## 3. Resultados (resumo)

Valores médios de 5 sementes; IC 95% e testes completos em `results/resumo.txt`.

| Ajuste | HO/UE/min | HOs em ping-pong | Perda de pacotes (base → SDN) | Atraso (base → SDN) | PSNR (base → SDN) |
|---|---|---|---|---|---|
| A (1 dB/40 ms) | 52 | 78% | 18,2% → 12,2% | 32,0 → 23,0 ms | 40,9 → 42,6 dB |
| B (3 dB/160 ms) | 35 | 71% | 16,4% → 11,2% | 34,9 → 30,4 ms | 41,6 → 42,7 dB |
| C (6 dB/480 ms) | 8 | 18% | 13,9% → 8,8% | 40,0 → 33,6 ms | 42,0 → 43,5 dB |

- O SDN foi melhor em **5 de 5 sementes** para perda, atraso, perda de quadros, PSNR e SSIM, em todos os ajustes (teste *t* pareado, p ≤ 0,022 para perda e atraso).
- **Quadros I perdem mais que P e B**, razão I/B de 1,22 a 1,34 (p < 0,01). Ex. ajuste A/baseline: I 28,9%, P 26,1%, B 23,3%.
- **Nas janelas de ping-pong** a perda de quadros é 1,7–1,8× a de fora de handovers (ajuste A/baseline, I: 42,5% contra 25,1%).
- **O SDN reduz 7–9 pontos** a perda fora dos handovers, mas só **2–4 pontos** dentro das janelas de ping-pong (I: 42,5% → 38,5%).
- **Custo do SDN:** a vazão do tráfego concorrente cai de ~90 para ~67 Mb/s (efeito do *meter*).
- **Questão investigativa (vídeos distintos):** perda de pacotes e de quadros equivalentes nos dois vídeos, mas `V_alto` tem pior qualidade no baseline (SSIM −0,015, PSNR −1,1 a −1,8 dB). Os quadros I têm ~25 pacotes nos dois vídeos; os P e B de `V_alto` são ~1,8× e ~2,0× maiores.

### Pontos em que o resultado **não confirmou** a hipótese do enunciado
- O enunciado fala em degradação **drástica** dos quadros I. Medimos diferença **moderada** (1,2–1,3× em relação a B). As perdas vêm em rajadas (desvanecimento e handover) que atingem qualquer tipo de quadro.
- Mesmo no ajuste C (poucos ping-pongs) resta perda de ~9–14%: o SINR fica abaixo de 0 dB em ~20% do tempo em todos os ajustes. O desvanecimento mmWave, e não só o handover, limita o enlace.
- Handover mais amortecido reduz a perda, mas **aumenta o atraso** (32 → 40 ms de A para C). **A causa não foi isolada.**
- A explicação para `V_alto` ter pior SSIM (ocultação de erro pior com mais movimento) é **interpretação**, não foi testada isoladamente. O artigo diz isso.

---

## 4. Problemas encontrados e como foram resolvidos

Cada item abaixo mudaria o resultado ou impediria a simulação se passasse despercebido.

1. **Container parava sozinho.** O `CMD` padrão da imagem é `mkdir -p /ns-3.49 && cp -a /vol/. /ns-3.49/`, que só copia arquivos e sai. Além disso, já existia um container `ns3` parado (conflito de nome). Solução: recriar com `docker run -d -it --name ns3 ... bash`.
2. **`mp4trace` dá *segfault*** (foi compilado contra a API antiga do GPAC). Solução: `make_st.py` gera o arquivo `st_*` a partir do mp4. A regra (`pacotes = ceil(amostra/1012)`, `tamanho = amostra + 12·pacotes`, tipo I → "H") foi validada contra o `st_highway_cif.st` original do módulo: **0 divergências em 2000 quadros**.
3. **Com quadros B, o tempo no `st` deve ser o de transmissão (DTS), não o de apresentação (PTS).** Com PTS o servidor EvalVid agendava com atraso negativo e a simulação abortava.
4. **`etmp4` exige trilha de *hint* no mp4** (`MP4Box -hint -mtu 1024`). Sem ela: "Couldn't find relevant video track".
5. **`etmp4` aborta ao final com `double free`**, mas já gravou os arquivos. É tratado como esperado.
6. **O `psnr` do EvalVid imprime 0 para quadros idênticos.** Por isso a referência é o vídeo **bruto** (padrão do EvalVid), tornando o PSNR finito.
7. **Canal CSMA do ns-3 é *stop-and-wait* e half-duplex.** Com atraso de 1 ms, o enlace saturava em ~7 Mb/s qualquer que fosse a taxa configurada. Solução: atraso de 1 µs. O tráfego concorrente só começa em t = 3 s, depois dos pedidos de vídeo, porque o DL saturado no CSMA atrasaria o uplink dos pedidos.
8. **O *meter* do OpenFlow estrangulava o tráfego.** O ofsoftswitch13 recarrega tokens a cada `TimeoutInterval` (100 ms) e limita o balde a `burst`. Solução: `TimeoutInterval = 1 ms` e `burst = 200 kb`. A flag `burst` exige `flags=5` no `meter-mod`.
9. **Potência padrão do UE não fecha o uplink a 28 GHz.** UEs distantes nunca conseguiam enviar o pedido de vídeo. Solução: 23 dBm.
10. **Erro fatal do 5G-LENA ("Cannot RX SRS while TX")** com o padrão TDD todo "F". Solução: padrão `DL|DL|DL|F|UL|DL|DL|DL|F|UL`. A numerologia é definida no PHY já instalado (como nos exemplos oficiais).
11. **Buffer RLC padrão (10 MB) tornava a simulação muito mais lenta** (cada handover encaminha o buffer via X2; uma rodada chegou a ~19 s simulados em mais de 25 min de relógio). Solução: 256 KB por UE. Não medimos o fator exato de lentidão com os dois buffers na mesma duração.
12. **Pedido de vídeo UDP único se perdia** (handover/uplink fraco) e o vídeo nunca começava. **Patch no EvalVid** (`src/evalvid-patch/`): o cliente repete o pedido a cada 200 ms até receber dados; o servidor ignora repetições.
13. **Fração de ping-pong saía >100%.** O cálculo contava duas vezes os handovers de cadeias A→B→A→B. Corrigido para contar cada handover uma só vez.
14. **Os ajustes A e B ficaram ambos em "tempestade" de ping-pong** (78% e 71% dos handovers). Por isso foi adicionado, depois de ver os primeiros resultados, o ajuste **C** (6 dB/480 ms), que dá um regime de poucos ping-pongs.

---

## 5. Decisões de projeto que a equipe deve conhecer

- **Só 5 sementes** (o plano era 10). Uma simulação de 36 s leva ~20–35 min de CPU; a campanha completa levou várias horas. Para 10 sementes: `bash tools/run_campaign.sh 10 20 work/out/camp` (as rodadas prontas são puladas) e rodar o `analyze.py` de novo.
- **Teste de Wilcoxon:** com n = 5 o valor mínimo possível do p exato bilateral é 0,0625, então ele não alcança significância. O artigo reporta o **teste *t* pareado** e a contagem de sementes em que o SDN melhorou (5 de 5).
- **Três versões do artigo.** O enunciado pede 3 a 4 laudas, mas a equipe decidiu que até 6–7 páginas é aceitável para dar mais riqueza (tabelas e gráficos); **confirmar com o professor** qual versão entregar. Todas dizem as mesmas conclusões e usam os mesmos números.
  - *Full paper (10 p.):* arquitetura, tabelas de parâmetros e de vídeos, 2 tabelas de QoS/QoE, testes pareados, perda por janela, comparação entre vídeos, figuras de handover, PSNR no tempo, dose-resposta e subseção de ameaças à validade.
  - *Short paper (7 p.):* sem a figura do exemplo de ping-pong e sem a tabela de perda de quadros por tipo.
  - *Resumo expandido (4 p.):* sem figura de arquitetura, sem tabelas além da de rádio/handover; a referência de conectividade dupla (Polese et al.) sai do texto.
  - *Nomes:* o enunciado chama de *short paper* o artigo de 3 a 4 laudas; aqui essa versão é o **resumo expandido** e o nome *short paper* ficou com a de 7 páginas. Para outra correspondência, basta renomear os arquivos.
- **Eixos truncados** nas figuras de PSNR, SSIM e MOS (indicado com `*` na legenda), porque as diferenças são pequenas frente ao valor absoluto.
- **O SDN só atua no lado SGi** (entre servidor e PGW). Ele não vê nem controla a interface aérea nem o X2. Por isso não consegue recuperar a perda gerada no handover. Esta é uma conclusão do trabalho, não um defeito de implementação.

---

## 6. Limitações (declaradas no artigo)

- 5 sementes e 3 ajustes de handover.
- **7 de 240 sessões de vídeo (2,9%) não iniciaram em 36 s.** São excluídas das médias de QoS/QoE e contadas à parte.
- Janelas de handover (−50/+200 ms) são heurísticas.
- O bloqueio mmWave é modelado só pela transição LOS/NLOS do UMi, sem o modelo de bloqueadores explícitos do 3GPP.
- O tráfego concorrente é UDP *on/off*, não TCP.
- Os vídeos vêm de um único conteúdo (`highway_cif`, ampliado para 720p); o "alto movimento" é o mesmo conteúdo a 3× a velocidade.

---

## 7. Pendências para a equipe

- [x] **Autores:** Kauan Comper, Andrey Guido, Josué Moura e Vitor Daniel (informados pela equipe; o enunciado lista os nomes de forma diferente, ex. "Josué Medeiros", então confirme a grafia).
- [ ] (Opcional) **E-mails** na primeira página: acrescentar `\email{...}` ao bloco `\address` de `paper/full_paper.tex`, `short_paper.tex` e `resumo_expandido.tex` (o bloco é igual nos três, alterar nos três).
- [x] **Referências:** `paper/refs.bib` foi mantido como está por decisão da equipe. Observação de transparência: as entradas foram escritas de memória, sem consulta às fontes.
- [ ] **Data de entrega:** o enunciado cita duas datas diferentes (09/12/2026 e 16/12/2026). Confirmar com o professor.
- [ ] Escolher qual das três versões entregar e confirmar com o professor se o limite de 3 a 4 laudas pode ser excedido (a versão curta de 4 páginas já inclui as referências).
- [ ] (Opcional) rodar as sementes 6 a 10 para fortalecer os intervalos de confiança.
- [ ] (Opcional) incluir a figura de arquitetura em slides de apresentação (`results/fig_arch.pdf`).

---

## 8. Como reproduzir

O fluxo completo está no `README.md` da raiz. Resumo: `docker compose up -d --build`, depois `make videos`, `make smoke` (verificação de reprodutibilidade), `make campaign` e `make analyze`. A imagem foi validada: o build leva ~90 s, os vídeos saem idênticos aos do artigo, a análise refeita a partir de `results/campanha_dados.tgz` (`make analyze-reference`) reproduz as tabelas e os testes byte a byte, e `make smoke` (rodada A/SDN/semente 1, simulada do zero) reproduziu as 51 comparações com a campanha publicada com valores idênticos (`RESULTADO: REPRODUZIDO`).

**Cuidados com o container**
- **Desligar o computador mata as simulações em andamento** (o NS-3 não salva estado). `docker pause` só preserva o progresso se a máquina for **suspensa ou hibernada**; ao desligar de verdade, as rodadas em andamento recomeçam do zero. Os volumes nomeados (`video`, `out`, `analysis`) preservam o que já terminou, e o `run_campaign.sh` pula as rodadas prontas.
- Uma rodada de 36 s simulados leva ~20–35 min de CPU. Com 8 em paralelo o desempenho por rodada foi ~2,4× melhor do que com 20 em paralelo.
- O Windows não tem Python instalado; os scripts rodam **dentro do container**. Se usar `docker cp` pelo Git Bash, prefixe com `MSYS_NO_PATHCONV=1`.

**Compilar o artigo** (`make paper`, ou manualmente; precisa de LaTeX local). Troque `full_paper` por `short_paper` ou `resumo_expandido` conforme a versão:
```
cd paper
pdflatex full_paper && bibtex full_paper && pdflatex full_paper && pdflatex full_paper
```
Se aparecer "Missing \begin{document}", apague `*.aux`, `*.bbl` e `*.blg` e compile de novo (um `.aux` de uma compilação interrompida fica corrompido). O template SBC original tem um conflito de `inputenc`; os `.tex` daqui usam só UTF-8. No PowerShell, escreva `"$($n).tex"` em vez de `"$n.tex"` dentro de laços.

---

## 9. Mapa de arquivos

```
pingpong-5g-sdn/
├── README.md  Dockerfile  docker-compose.yml  Makefile  .gitignore  .gitattributes  .dockerignore
├── docs/DOCUMENTACAO.md             este arquivo
├── src/
│   ├── scratch/pingpong-sdn-evalvid.cc   simulação NS-3
│   └── evalvid-patch/                    cliente/servidor EvalVid com retry de pedido
├── tools/
│   ├── prepare_videos.sh  make_st.py     vídeos e traces
│   ├── run_campaign.sh  scheduler.sh  pipeline.sh   execução em lote
│   ├── process_run.py                    QoS, quadros, ping-pong, QoE (etmp4→ffmpeg→psnr/SSIM)
│   ├── analyze.py                        estatística, tabelas e figuras
│   └── smoke.sh  check_reproducibility.py  test_qoe_chain.py  make_arch_fig.py   verificação e figura de arquitetura
├── results/
│   ├── resumo.txt                        tudo em texto: tabelas, testes, perdas por janela, correlações
│   ├── tab_*.csv  tests_*.csv  frame_loss_windows.csv  corr_pingpong.csv  dose_resposta.csv
│   ├── tab_*.tex                         tabelas LaTeX geradas (rádio/HO, QoS, QoE, testes, janelas, vídeos)
│   ├── fig_*.pdf / fig_*.png             figuras
│   └── campanha_dados.tgz                métricas, handovers, fluxos e rádio das 30 rodadas
└── paper/
    ├── resumo_expandido.tex / .pdf       4 páginas  (usa resumo_expandido_1a3.tex, resumo_expandido_4a5.tex, resumo_expandido_abstract_en.tex, resumo_expandido_resumo_pt.tex)
    ├── short_paper.tex / .pdf            7 páginas  (usa short_paper_1a3.tex, short_paper_4a5.tex)
    ├── full_paper.tex / .pdf             10 páginas (usa full_paper_1a3.tex, full_paper_4a5.tex)
    ├── abstract_en.tex  resumo_pt.tex  refs.bib   (resumos das versões completa e 7p; bibliografia comum)
    ├── tab_*.tex  fig_*.pdf              tabelas e figuras geradas por analyze.py
    ├── Makefile                          compila as três versões
    └── sbc-template.sty  sbc.bst  caption2.sty    (template SBC)
```
