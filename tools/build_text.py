# -*- coding: utf-8 -*-
r"""GTEXT.DAT·ITEXT.DAT 한글 빌드 (2026-12-13) — work/build/ 에만 쓴다(디스크 쓰기 없음).
형식: u32 0x1997 + u32 오프셋[n] + \0 문자열. 칸 수·칸 순서·«같은 오프셋 공유»는 원본 그대로, 문자열만 다시 깐다.
번역 = work/tsv/*.tsv KO 칸(merge_ko.py 가 채움, 빈 칸 = 원문 유지: 스태프 롤·법률 고지 등).
글자 → 바이트: ASCII 그대로 · ⏎ → 0x0A · {XX} → 그 바이트 · 한글/·…→«» → 2바이트(work/font/charmap.json)
⛔ 글꼴에 없는 글자 = 빌드 실패.
  python tools/build_text.py"""
import os, sys, json, struct, glob, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
CM = json.load(open(os.path.join(ROOT, 'work', 'font', 'charmap.json'), encoding='utf-8'))
POS = {ch: n for n, ch in enumerate(CM['order'])}


def encode(s, where=''):
    out = bytearray(); i = 0
    while i < len(s):
        ch = s[i]
        m = re.match(r'\{([0-9A-F]{2})\}', s[i:])
        if m: out.append(int(m.group(1), 16)); i += 4; continue
        if ch in ('⏎', '\n'): out.append(10)
        elif ch in POS:
            n = POS[ch]; out += bytes([CM['lead0'] + n // CM['bank'], CM['trail0'] + n % CM['bank']])
        elif 32 <= ord(ch) < 127: out.append(ord(ch))
        else: raise SystemExit('⛔ 글꼴에 없는 글자 %r (%s): %s' % (ch, where, s))
        i += 1
    for b in out: assert b != 0
    return bytes(out)


def main():
    ko = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'work', 'tsv', '*.tsv'))):
        for l in open(f, encoding='utf-8').read().splitlines()[1:]:
            c = l.split('\t')
            if len(c) >= 4 and c[3]: ko[c[0]] = c[3]
    ents = json.load(open(os.path.join(ROOT, 'work', 'text', 'master.json'), encoding='utf-8'))
    byloc = {}
    for e in ents:
        new = encode(ko[e['id']], e['id']) if e['id'] in ko else bytes.fromhex(e['raw'])
        for loc in e['locs']: byloc[loc] = (e['id'], new)
    od = os.path.join(ROOT, 'work', 'build'); os.makedirs(od, exist_ok=True)
    grow = []
    for f in ('GTEXT.DAT', 'ITEXT.DAT'):
        tag = f.split('.')[0]
        src = open(os.path.join(ROOT, 'work', 'disc', f), 'rb').read()
        first = struct.unpack_from('<I', src, 4)[0]; n = (first - 4) // 4
        offs = struct.unpack_from('<%dI' % n, src, 4)
        body = bytearray(); placed = {}; table = []
        hdr = 4 + 4 * n
        for i, o in enumerate(offs):
            eid, s = byloc['%s:%d' % (tag, i)]
            if eid not in placed:
                placed[eid] = hdr + len(body); body += s + b'\0'
                old = src[o:src.index(b'\0', o)]
                if len(s) > len(old): grow.append((eid, len(old), len(s)))
            table.append(placed[eid])
        out = src[:4] + struct.pack('<%dI' % n, *table) + bytes(body)
        # 공유 구조 검산: 원본에서 같은 오프셋 ↔ 새것도 같은 오프셋
        for i in range(n):
            for j in (i + 1,):
                if j < n: assert (offs[i] == offs[j]) == (table[i] == table[j])
        open(os.path.join(od, f), 'wb').write(out)
        print(f, '칸', n, '크기', len(src), '→', len(out))
    grow.sort(key=lambda x: -(x[2] - x[1]))
    print('원문보다 길어진 문자열', len(grow), '· 가장 큰 것', grow[:5])
    json.dump(grow, open(os.path.join(od, 'text_grow.json'), 'w'), indent=0)


if __name__ == '__main__':
    main()
