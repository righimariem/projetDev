import glob

n = 0
for f in sorted(glob.glob('rapport_pfe/**/*.tex', recursive=True)):
    if f.endswith('preamble.tex'):
        continue
    t = open(f, encoding='utf-8').read()
    c = t.count('«') + t.count('»')
    if c:
        t = t.replace('«', r'\og ').replace('»', r'\fg ')
        open(f, 'w', encoding='utf-8', newline='\n').write(t)
        n += c
        print(f, c)
print('total', n)
