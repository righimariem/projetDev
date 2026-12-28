import re

def wrap_rows_line(line, width=34):
    tail = ''
    body = line.rstrip()
    if body.endswith('}'):
        tail = '}'
        body = body[:-1]
    rows = [r.strip() for r in body.split('\\\\')]
    out = []
    for r in rows:
        if len(r) <= width:
            out.append(r)
            continue
        # keep header/separator rows
        if r.startswith('+ '):
            # prefer split at ' | ' keeping head
            if ' | ' in r:
                if ' : ' in r:
                    head, rest = r.split(' : ', 1)
                    prefix = head + ' : '
                else:
                    prefix = '+ '
                    rest = r[2:]
                parts = rest.split(' | ')
                cur = prefix + parts[0]
                for p in parts[1:]:
                    if len(cur) + 3 + len(p) <= width:
                        cur += ' | ' + p
                    else:
                        out.append(cur)
                        cur = prefix + p
                out.append(cur)
            else:
                # split at ', ' or ' ' keeping indent
                words = r[2:].split(' ')
                cur = '+'
                for w in words:
                    if len(cur) + 1 + len(w) > width and cur != '+':
                        out.append(cur)
                        cur = '  ' + w
                    else:
                        cur = (cur + ' ' + w) if cur != '+' else '+ ' + w
                out.append(cur)
        else:
            out.append(r)
    return ' \\\\ '.join(out) + tail

for f in ['ch5_sprint3.tex', 'ch6_sprint4.tex', 'ch7_sprint5.tex', 'ch8_sprint6.tex']:
    p = 'rapport_pfe/chapters/' + f
    lines = open(p, encoding='utf-8').read().split('\n')
    res = []
    for l in lines:
        if l.startswith('+ ') and '\\\\' in l:
            l = wrap_rows_line(l, 34)
        res.append(l)
    open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(res))
print('wrapped')
