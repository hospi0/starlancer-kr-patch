# -*- coding: utf-8 -*-
r"""동영상 자막 원고 확정 — work/asr/movie_review.tsv + data/movie_fix.tsv(사람 판정) → work/asr/movie_script.tsv
(id, name, start, end, EN). 환청·«-» 는 뺀다. 판정 «다름»인데 수정 줄이 없으면 원음 채택(목록 출력)."""
import os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rev = [l.split('\t') for l in open(os.path.join(ROOT, 'work', 'asr', 'movie_review.tsv'), encoding='utf-8').read().splitlines()[1:]]
fix = {}
for l in open(os.path.join(ROOT, 'data', 'movie_fix.tsv'), encoding='utf-8').read().splitlines()[1:]:
    c = l.split('\t'); fix[c[0]] = c
import re
NORM = [(r'Ramesses|Ramses', 'Ramases'), (r'Kuloff|Kulof\b', 'Kulov'), (r'A&S ', 'ANS '), (r'Stiener', 'Steiner'), (r'Nicholai', 'Nicolai')]   # 게임 글(GTEXT) 표기로
def nm(t):
    for a, b in NORM: t = re.sub(a, b, t)
    return t
out = ['id\tname\tstart\tend\tEN']; kept = 0; plain = []
for r in rev:
    i, n, s, e, j, pick, orig = r[:7]
    if i in fix:
        f = fix[i]; en = f[3]
        if f[1]: s, e = f[1], f[2]
    elif j == '환청': continue
    else:
        en = orig
        if j == '다름': plain.append(i)
    if en == '-': continue
    out.append('\t'.join([i, n, s, e, nm(en)])); kept += 1
    extra = i + 'b'
    if extra in fix:
        f = fix[extra]; out.append('\t'.join([extra, n, f[1], f[2], nm(f[3])])); kept += 1
open(os.path.join(ROOT, 'work', 'asr', 'movie_script.tsv'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
print('자막 줄', kept, '/ 다름인데 원음 그대로', plain)
