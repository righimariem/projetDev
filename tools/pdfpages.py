import pymupdf, sys, os
doc = pymupdf.open('rapport_pfe/main.pdf')
out = 'rapport/_preview/pdf'
os.makedirs(out, exist_ok=True)
pages = [int(x) for x in sys.argv[1:]]
for p in pages:
    page = doc[p-1]
    pix = page.get_pixmap(dpi=85)
    pix.save(f'{out}/p{p:03d}.png')
print('rendered', pages)
