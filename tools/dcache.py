# -*- coding: utf-8 -*-
"""DREAMCACHEHW.DAT(텍스처 캐시) 판독 — 머리 u32×3(?, 항목 수 632, 파일 크기), 0xC 부터 항목 92 B:
이름[32] · u32 번호 · u16 형식(0x0A/0x10/0x12…) · u16 1 · u16 폭 · u16 높이 · 색 마스크들 … · +80 u32 데이터 오프셋.
데이터 = VQ(코드북 2048 B + 색인 w*h/4). 565(마스크 0xF800) / 4444(0x0F00). PVR 로 감싸 PyPVR 로 푼다. (2026-12-12)
  python tools/dcache.py 이름…  → work/tex/<이름>.pvr/.png"""
import struct, sys, os, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = open(os.path.join(ROOT, 'work', 'disc', 'DREAMCACHEHW.DAT'), 'rb').read()
N = struct.unpack_from('<I', D, 4)[0]; BASE = 12; E = 92
def entries():
    out = []
    for k in range(N):
        o = BASE + k * E; nm = D[o:o + 32].split(b'\0')[0].decode('latin1')
        idx, fmt, one, w, h = struct.unpack_from('<IHHHH', D, o + 32)
        rmask = struct.unpack_from('<I', D, o + 44)[0]
        off = struct.unpack_from('<I', D, o + 80)[0]
        out.append(dict(name=nm, idx=idx, fmt=fmt, w=w, h=h, rmask=rmask, off=off, ent=o))
    offs = sorted(set(e['off'] for e in out)) + [len(D)]
    for e in out: e['size'] = offs[offs.index(e['off']) + 1] - e['off']
    return out
def to_pvr(e):
    px = 0x01 if e['rmask'] == 0xF800 else 0x02 if e['rmask'] == 0x0F00 else None
    assert px is not None, e
    vq = e['size'] < e['w'] * e['h'] * 2          # 형식 0x0A·0x12 = VQ, 0x10 = 트위들 무압축(크기로 판정)
    n = 2048 + e['w'] * e['h'] // 4 if vq else e['w'] * e['h'] * 2
    data = D[e['off']:e['off'] + n]
    return b'PVRT' + struct.pack('<IBBHHH', len(data) + 8, px, 0x03 if vq else 0x01, 0, e['w'], e['h']) + data
if __name__ == '__main__':
    od = os.path.join(ROOT, 'work', 'tex'); os.makedirs(od, exist_ok=True)
    E2 = {e['name']: e for e in entries()}
    for nm in sys.argv[1:]:
        e = E2[nm]; p = os.path.join(od, nm + '.pvr'); open(p, 'wb').write(to_pvr(e))
        print(nm, e['fmt'], e['w'], e['h'], hex(e['rmask']), hex(e['off']), e['size'])
        subprocess.run([sys.executable, 'C:/claude/utils/dreamcast/PyPVR/pypvr.py', os.path.relpath(p, ROOT).replace(os.sep, '/'), '-png', '-o', 'work/tex'], check=True, capture_output=True, cwd=ROOT)
