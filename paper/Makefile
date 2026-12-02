# Compila as tres versoes do artigo (template SBC). Precisa de pdflatex e bibtex (TeX Live ou MiKTeX).
VERSIONS = completo 7p 4p
PDFS = $(addprefix artigo_,$(addsuffix .pdf,$(VERSIONS)))

all: $(PDFS)

artigo_%.pdf: artigo_%.tex refs.bib $(wildcard *.tex) $(wildcard tab_*.tex) $(wildcard fig_*.pdf)
	pdflatex -interaction=nonstopmode -halt-on-error $<
	bibtex $(basename $<)
	pdflatex -interaction=nonstopmode -halt-on-error $<
	pdflatex -interaction=nonstopmode -halt-on-error $<

clean:
	rm -f *.aux *.log *.bbl *.blg *.out *.toc
