import glob

n = 0
for f in sorted(glob.glob('rapport_pfe/**/*.tex', recursive=True)):
    if f.endswith('preamble.tex'):
        continue
    t = open(f, encoding='utf-8').read()
    o = t
    # normalise the spacing around guillemets macros: \og <space> text, text \fg
    t = t.replace('\\og  ', '\\og ')
    t = t.replace(' \\fg ', '\\fg{} ')
    t = t.replace(' \\fg}', '\\fg}')
    t = t.replace(' \\fg,', '\\fg,')
    t = t.replace(' \\fg.', '\\fg.')
    t = t.replace(' \\fg:', '\\fg:')
    t = t.replace('\\fg{}  ', '\\fg{} ')
    if t != o:
        n += 1
        open(f, 'w', encoding='utf-8', newline='\n').write(t)
print('files changed:', n)
