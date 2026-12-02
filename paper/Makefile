# Compila as tres versoes do artigo (template SBC). Precisa de pdflatex e bibtex (TeX Live ou MiKTeX).
#   resumo_expandido  4 paginas
#   short_paper       7 paginas
#   full_paper       10 paginas
PDFS = resumo_expandido.pdf short_paper.pdf full_paper.pdf

all: $(PDFS)

%.pdf: %.tex refs.bib $(wildcard *.tex) $(wildcard tab_*.tex) $(wildcard fig_*.pdf)
	pdflatex -interaction=nonstopmode -halt-on-error $<
	bibtex $(basename $<)
	pdflatex -interaction=nonstopmode -halt-on-error $<
	pdflatex -interaction=nonstopmode -halt-on-error $<

clean:
	rm -f *.aux *.log *.bbl *.blg *.out *.toc
