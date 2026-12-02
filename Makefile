# Atalhos para o experimento (precisa de Docker com Compose v2). No Windows, use WSL ou Git Bash;
# sem `make`, rode os comandos equivalentes mostrados no README.
SEEDS ?= 5
PAR   ?= 8
EXEC   = docker compose exec -T ns3

.PHONY: help build up down shell videos smoke campaign analyze analyze-reference pipeline export paper clean-paper

help:
	@echo "make build              constroi a imagem (ns-3 + patch + simulacao)"
	@echo "make up                 sobe o container ns3-pingpong"
	@echo "make videos             gera os 2 videos, hint, traces e referencias brutas"
	@echo "make smoke              1 rodada completa e comparacao com a campanha publicada (~15 min)"
	@echo "make campaign           campanha completa (SEEDS=$(SEEDS) PAR=$(PAR)); leva horas"
	@echo "make analyze            analise estatistica e figuras da campanha simulada"
	@echo "make analyze-reference  refaz a analise a partir dos dados publicados (rapido, sem simular)"
	@echo "make pipeline           videos + campanha + analise"
	@echo "make export             copia resultados do container para ./out"
	@echo "make paper              compila os tres artigos (precisa de LaTeX local)"

build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

shell:
	docker compose exec ns3 bash

videos:
	$(EXEC) bash work/tools/prepare_videos.sh

smoke:
	$(EXEC) bash work/tools/smoke.sh

campaign:
	$(EXEC) bash work/tools/run_campaign.sh $(SEEDS) $(PAR) work/out/camp

analyze:
	$(EXEC) python3 -I work/tools/analyze.py work/out/camp work/analysis

analyze-reference:
	$(EXEC) bash -c "mkdir -p work/out && tar xzf work/reference/campanha_dados.tgz -C work/out && python3 -I work/tools/analyze.py work/out/camp work/analysis"

pipeline:
	$(EXEC) env SEEDS=$(SEEDS) PAR=$(PAR) bash work/tools/pipeline.sh

export:
	mkdir -p out
	docker cp ns3-pingpong:/ns-3.49/ns-3.49/work/analysis out/
	docker cp ns3-pingpong:/ns-3.49/ns-3.49/work/video/ref_psnr_v_low.txt out/ 2>/dev/null || true
	@echo "resultados em ./out/analysis (copie figuras/tabelas para results/ e paper/ se quiser atualiza-los)"

paper:
	$(MAKE) -C paper

clean-paper:
	$(MAKE) -C paper clean
