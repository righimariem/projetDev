import glob

n = 0
for f in sorted(glob.glob('rapport_pfe/**/*.tex', recursive=True)):
    lines = open(f, encoding='utf-8').read().split('\n')
    out = []
    changed = False
    for l in lines:
        s = l.lstrip()
        if s.startswith(r'\caption') or s.startswith(r'\subsection{') or s.startswith(r'\subsubsection{') or s.startswith(r'\paragraph{'):
            nl = l.replace('«', r'\og ').replace('»', r'\fg ')
            if nl != l:
                changed = True
                n += 1
            out.append(nl)
        else:
            out.append(l)
    if changed:
        open(f, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('changed lines:', n)
