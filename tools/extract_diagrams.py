import re, os, glob, sys, tempfile, unicodedata, shutil, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = os.path.join(ROOT, 'rapport_pfe', 'chapters')
OUT = os.path.join(ROOT, 'diagramme')
TECTONIC = os.path.join(ROOT, 'tools', 'tectonic.exe')

os.makedirs(OUT, exist_ok=True)

def strip_latex(s):
    s = s.replace('\\og', '').replace('\\fg{}', '').replace('\\fg', '')
    s = re.sub(r'\\[a-zA-Z]+\*?(\[[^\]]*\])?', ' ', s)
    s = s.replace('{', '').replace('}', '').replace('~', ' ')
    s = s.replace('--', '-').replace("'", ' ')
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    s = re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_').lower()
    return re.sub(r'_+', '_', s)[:40].strip('_')

items = []
for path in sorted(glob.glob(os.path.join(CH, '*.tex'))):
    base = os.path.basename(path)
    m = re.match(r'(ch(\d)_|introduction|conclusion)', base)
    sprint = None
    m2 = re.match(r'ch(\d)_', base)
    if m2:
        sprint = int(m2.group(1)) - 2  # ch3 -> sprint 1
    src = open(path, encoding='utf-8').read()
    for fm in re.finditer(r'\\begin\{figure\}.*?\\end\{figure\}', src, re.S):
        block = fm.group(0)
        cm = re.search(r'\\caption\{(.*)\}\s*\\label', block, re.S)
        if not cm:
            continue
        cap = cm.group(1)
        if '\\begin{tikzpicture}' not in block:
            continue
        low = cap.lower()
        kind = None
        if 'cas d' in low and 'utilisation' in low:
            kind = 'cas_utilisation'
        elif 'quence' in low and 'diagramme' in low:
            kind = 'sequence'
        elif 'classes' in low and 'diagramme' in low:
            kind = 'classes'
        elif 'tats' in low and 'diagramme' in low:
            kind = 'etats'
        if not kind:
            continue
        tm = re.search(r'\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}', block, re.S)
        if not tm:
            continue
        tikz = tm.group(0)
        if kind == 'cas_utilisation':
            name = f'cas_utilisation_sprint{sprint}'
        elif kind == 'classes':
            name = f'classes_sprint{sprint}'
        elif kind == 'etats':
            name = 'etats_transitions_' + strip_latex(cap)
        else:
            slug = strip_latex(cap)
            slug = re.sub(r'^diagramme_de_sequence_', '', slug)
            name = f'sequence_sprint{sprint}_' + slug
        items.append((name, tikz, cap))

print(len(items), 'diagrams found')
for n, _, c in items:
    print(' -', n, '|', c[:70])

build = tempfile.mkdtemp(prefix='homey_diag_')
alltex = os.path.join(build, 'all.tex')
head = (
    '\\documentclass[12pt,a4paper,oneside]{report}\n'
    '\\input{preamble}\n'
    '\\geometry{paperwidth=40cm,paperheight=40cm,left=2cm,top=2cm,textwidth=16cm,textheight=36cm}\n'
    '\\pagestyle{empty}\n'
    '\\begin{document}\n'
    '\\pagestyle{empty}\n'
)
body = []
for i, (name, tikz, cap) in enumerate(items):
    if i:
        body.append('\\clearpage\n')
    body.append(tikz + '\n')
open(alltex, 'w', encoding='utf-8').write(head + ''.join(body) + '\\end{document}\n')

# preamble lives in rapport_pfe; copy build beside it so \input{preamble} resolves
workdir = os.path.join(ROOT, 'rapport_pfe', '_diagbuild')
if os.path.isdir(workdir):
    shutil.rmtree(workdir)
os.makedirs(workdir)
shutil.copy(alltex, os.path.join(workdir, 'all.tex'))
shutil.copy(os.path.join(ROOT, 'rapport_pfe', 'preamble.tex'), os.path.join(workdir, 'preamble.tex'))
r = subprocess.run([TECTONIC, '-X', 'compile', 'all.tex'], cwd=workdir, capture_output=True, text=True)
print('tectonic exit', r.returncode)
if r.returncode != 0:
    print(r.stdout[-4000:]); print(r.stderr[-4000:]); sys.exit(1)
pdf = os.path.join(workdir, 'all.pdf')

import pymupdf
doc = pymupdf.open(pdf)
assert len(doc) == len(items), (len(doc), len(items))
for i, (name, _, _) in enumerate(items):
    page = doc[i]
    try:
        bboxlog = page.get_bboxlog()
        rects = [pymupdf.Rect(b) for _, b in bboxlog]
    except Exception:
        rects = []
        for b in page.get_text('blocks'):
            rects.append(pymupdf.Rect(b[:4]))
    if not rects:
        rects = [page.rect]
    bb = rects[0]
    for r2 in rects[1:]:
        bb |= r2
    bb = pymupdf.Rect(bb.x0 - 10, bb.y0 - 10, bb.x1 + 10, bb.y1 + 10) & page.rect
    target_w = 2600
    zoom = target_w / max(bb.width, 1)
    zoom = max(1.5, min(zoom, 14))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=bb, alpha=False)
    pix.save(os.path.join(OUT, name + '.png'))
    print('saved', name + '.png', pix.width, 'x', pix.height)

shutil.rmtree(workdir, ignore_errors=True)
