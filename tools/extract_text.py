# -*- coding: utf-8 -*-
r"""GTEXT.DAT·ITEXT.DAT 추출 (2026-12-12) — u32 0x1997 + u32 오프셋[n] + ASCII \0 문자열.
같은 오프셋을 가리키는 칸(공유)은 위치를 모두 적는다. 줄바꿈 \n → ⏎, 그 밖 제어 바이트는 {XX}.
→ work/text/master.json · work/tsv/starlancer_NNN.tsv (18 KB 단위, 번호·위치·EN·KO)
  ★이미 KO 가 든 TSV 가 있으면 덮어쓰지 않는다(번역 보호)."""
import os, sys, json, struct, glob
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPLIT = 18 * 1024

def esc(b):
    out = []
    for c in b:
        if c == 10: out.append('⏎')
        elif 32 <= c < 127: out.append(chr(c))
        else: out.append('{%02X}' % c)
    return ''.join(out)

def read_table(fname):
    b = open(os.path.join(ROOT, 'work', 'disc', fname), 'rb').read()
    first = struct.unpack_from('<I', b, 4)[0]; n = (first - 4) // 4
    offs = struct.unpack_from('<%dI' % n, b, 4)
    return [(i, o, b[o:b.index(b'\0', o)]) for i, o in enumerate(offs)]

def main():
    ents = []; seen = {}
    for f in ('GTEXT.DAT', 'ITEXT.DAT'):
        tag = f.split('.')[0]
        for i, o, s in read_table(f):
            loc = '%s:%d' % (tag, i)
            key = (tag, o)
            if key in seen: seen[key]['locs'].append(loc); continue
            e = dict(id='T%05d' % (len(ents) + 1), locs=[loc], en=esc(s), raw=s.hex())
            seen[key] = e; ents.append(e)
    os.makedirs(os.path.join(ROOT, 'work', 'text'), exist_ok=True)
    json.dump(ents, open(os.path.join(ROOT, 'work', 'text', 'master.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    td = os.path.join(ROOT, 'work', 'tsv'); os.makedirs(td, exist_ok=True)
    old = glob.glob(os.path.join(td, 'starlancer_*.tsv'))
    for p in old:
        for l in open(p, encoding='utf-8').read().splitlines()[1:]:
            c = l.split('\t')
            if len(c) > 3 and c[3].strip(): print('⛔ KO 가 든 TSV 가 있어 다시 만들지 않음:', p); return
    for p in old: os.remove(p)
    head = '번호\t위치\tEN\tKO\n'; cur = head; k = 1; rows = 0
    def flush():
        nonlocal cur, k
        open(os.path.join(td, 'starlancer_%03d.tsv' % k), 'w', encoding='utf-8').write(cur); k += 1; cur = head
    for e in ents:
        if not e['en'].strip(): continue
        loc = e['locs'][0] + (' 외%d' % (len(e['locs']) - 1) if len(e['locs']) > 1 else '')
        line = '%s\t%s\t%s\t\n' % (e['id'], loc, e['en'])
        if len((cur + line).encode('utf-8')) > SPLIT: flush()
        cur += line; rows += 1
    if cur != head: flush()
    print('항목', len(ents), 'TSV 줄', rows, '파일', k - 1)

if __name__ == '__main__':
    main()
