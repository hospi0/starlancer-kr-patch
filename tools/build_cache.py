# -*- coding: utf-8 -*-
r"""DREAMCACHEHW.DAT 에 한글 은행 텍스처 덧붙이기 (2026-12-13) — work/build/ 에만 쓴다.
목록(12 + 632×92 B) 뒤 ~ 첫 데이터(92,032) 사이가 0 이라 새 항목을 그 자리에 잇고, 데이터는 파일 끝(32 B 정렬)에 붙인다.
새 항목 = 같은 형식의 원본 항목(VQ 4444 = space2, VQ 565 = smlfont)을 본떠 이름·번호·폭·높이·데이터 위치만 바꿈.
VQ 인코딩 = PyPVR(★cwd=프로젝트, 상대 경로 — 절대 경로 금지), 결과를 PyPVR 로 다시 풀어 원본 PNG 와 대조.
  python tools/build_cache.py"""
import os, sys, struct, subprocess, glob, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from krfont import SETS
from build_exe import texname
from PIL import Image
import numpy as np
PYPVR = 'C:/claude/utils/dreamcast/PyPVR/pypvr.py'
SRC = os.path.join(ROOT, 'work', 'disc', 'DREAMCACHEHW.DAT')
OUT = os.path.join(ROOT, 'work', 'build', 'DREAMCACHEHW.DAT')


def vq(png_rel, px, outdir_rel):
    r = subprocess.run([sys.executable, PYPVR, png_rel, '-vq', '-' + px, '-o', outdir_rel], cwd=ROOT, capture_output=True, text=True)
    p = os.path.join(ROOT, outdir_rel, os.path.splitext(os.path.basename(png_rel))[0] + '.PVR')
    assert os.path.exists(p), r.stdout + r.stderr
    d = open(p, 'rb').read(); assert d[:4] == b'PVRT'
    return p, d[16:]


def main():
    D = bytearray(open(SRC, 'rb').read())
    n = struct.unpack_from('<I', D, 4)[0]; E = 92
    ents = {D[12 + k * E:12 + k * E + 32].split(b'\0')[0].decode(): k for k in range(n)}
    first = min(struct.unpack_from('<I', D, 12 + k * E + 80)[0] for k in range(n))
    tmpl = {0x12: ents['space2'], 0x0A: ents['smlfont']}
    cm = json.load(open(os.path.join(ROOT, 'work', 'font', 'charmap.json'), encoding='utf-8'))
    nb = (len(cm['order']) + cm['bank'] - 1) // cm['bank']
    new = []
    for s, cfg in SETS.items():
        od = 'work/font/%s/pvr' % s; os.makedirs(os.path.join(ROOT, od), exist_ok=True)
        for b in range(nb):
            png = 'work/font/%s/k%02d.png' % (s, b)
            p, data = vq(png, '4444' if cfg['fmt'] == 0x12 else '565', od)
            T = cfg['tex']; assert len(data) == 2048 + T * T // 4, (s, b, len(data))
            # 왕복 대조
            subprocess.run([sys.executable, PYPVR, os.path.relpath(p, ROOT).replace(os.sep, '/'), '-png', '-o', od + '/dec'], cwd=ROOT, capture_output=True)
            dec = np.array(Image.open(glob.glob(os.path.join(ROOT, od, 'dec', 'k%02d*.png' % b))[0]).convert('RGBA')).astype(int)
            src = np.array(Image.open(os.path.join(ROOT, png)).convert('RGBA')).astype(int)
            ch = 3 if cfg['fmt'] == 0x12 else 0
            diff = np.abs(dec[:, :, ch] - src[:, :, ch]).mean(); assert diff < 4, (s, b, diff)
            new.append((texname(s, b), cfg['fmt'], T, data))
    assert 12 + (n + len(new)) * E <= first, '목록 자리 넘침'
    end = (len(D) + 31) & ~31; D += bytes(end - len(D))
    for k, (nm, fmt, T, data) in enumerate(new):
        o = 12 + (n + k) * E; t = 12 + tmpl[fmt] * E
        assert not any(D[o:o + E])
        D[o:o + E] = D[t:t + E]
        D[o:o + 32] = nm.encode().ljust(32, b'\0')
        struct.pack_into('<I', D, o + 32, n + k)
        struct.pack_into('<HH', D, o + 40, T, T)
        struct.pack_into('<I', D, o + 80, len(D))
        D += data + bytes((-len(data)) % 32)
    struct.pack_into('<I', D, 4, n + len(new)); struct.pack_into('<I', D, 8, len(D))
    open(OUT, 'wb').write(D)
    print('새 텍스처', len(new), '· 항목', n, '→', n + len(new), '· 크기', len(open(SRC, 'rb').read()), '→', len(D))


if __name__ == '__main__':
    main()
