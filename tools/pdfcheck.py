import pymupdf, sys, os
doc = pymupdf.open('rapport_pfe/main.pdf')
print('pages:', doc.page_count)
for i, page in enumerate(doc):
    t = page.get_text()
    first = ' | '.join([l.strip() for l in t.split('\n') if l.strip()][:3])
    print(i+1, page.rect.width, page.rect.height, first[:110])
