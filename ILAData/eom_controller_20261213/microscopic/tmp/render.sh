set -e
tectonic --only-cached microscopic.tex >tmp/pdfs/latex.log 2>&1 || { tail -30 tmp/pdfs/latex.log; exit 1; }
tail -20 tmp/pdfs/latex.log
/usr/bin/pdfinfo microscopic.pdf | grep Pages
/usr/bin/pdftotext -layout microscopic.pdf tmp/pdfs/pages.txt
python - <<'PY'
for i,x in enumerate(open('tmp/pdfs/pages.txt').read().strip().split('\f')):
 print(i+1,len(x),x[:50])
PY
/usr/bin/pdftoppm -png -scale-to 760 microscopic.pdf tmp/pdfs/p
