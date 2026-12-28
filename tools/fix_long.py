import re

def split_row(row, width=36):
    """Split a UML attribute row '+ a : b | c | d' into several rows of at most `width` chars."""
    if len(row) <= width or not row.startswith('+ '):
        return [row]
    # try split at ' | ' boundaries
    if ' | ' in row:
        head, rest = row.split(' : ', 1) if ' : ' in row else (row, '')
        parts = rest.split(' | ')
        out = []
        cur = head + ' : ' + parts[0]
        for p in parts[1:]:
            if len(cur) + 3 + len(p) <= width:
                cur += ' | ' + p
            else:
                out.append(cur)
                cur = head + ' : ' + p
        out.append(cur)
        return out
    # else split at ', ' or ' ' after a space
    words = row.split(' ')
    out = []
    cur = ''
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            out.append(cur)
            cur = '  ' + w
        else:
            cur = (cur + ' ' + w).strip()
    out.append(cur)
    return out

def fix_class_line(line, width=36):
    # line is '+ a \\ + b \\ + c}' maybe ending with '}'
    tail = ''
    body = line.strip()
    if body.endswith('}'):
        tail = '}'
        body = body[:-1]
    rows = [r.strip() for r in body.split('\\\\')]
    out = []
    for r in rows:
        out.extend(split_row(r, width))
    return ' \\\\ '.join(out) + tail

def fix_file(path):
    lines = open(path, encoding='utf-8').read().split('\n')
    res = []
    for l in lines:
        if l.startswith('+ ') and '\\\\' in l:
            l = fix_class_line(l)
        res.append(l)
    open(path, 'w', encoding='utf-8', newline='\n').write('\n'.join(res))

for f in ['ch5_sprint3.tex', 'ch6_sprint4.tex', 'ch7_sprint5.tex', 'ch8_sprint6.tex']:
    fix_file('chapters/' + f)
print('fixed')
