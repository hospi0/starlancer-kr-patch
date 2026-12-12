# -*- coding: utf-8 -*-
r"""한글 글꼴 훅 흉내 검산 (2026-12-13) — work/build/GAME.EXE 를 sh4emu 로 그대로 실행.
  1) 진짜 글꼴 적재 0x73984(이름) → hookL·bankload 가 은행을 붙이는지(텍스처 찾기·fopen·fread 만 파이썬)
  2) 진짜 출력 0x73CE8 → 꼭짓점 버퍼(*(0x14DBCC+28), 40 B/꼭짓점)를 재질(0xD7408) 바뀔 때마다 모아
     텍스처(원본 글꼴 PNG / 한글 은행 PNG)로 다시 그림 → work/font/sim_<글꼴>.png (4배)
  3) 폭 함수 0x74934(=kwidth) 값 = 파이썬 계산 값
  python tools/sim_font.py"""
import os, sys, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import sh4emu
from PIL import Image
EXE = open(os.path.join(ROOT, 'work', 'build', 'GAME.EXE'), 'rb').read()
CM = json.load(open(os.path.join(ROOT, 'work', 'font', 'charmap.json'), encoding='utf-8'))
POS = {ch: n for n, ch in enumerate(CM['order'])}


def enc(s):
    out = bytearray()
    for ch in s:
        if ch in POS: n = POS[ch]; out += bytes([0x80 + n // 96, 0x80 + n % 96])
        elif ch == '\n': out += b'\n'
        else: assert ord(ch) < 0x80, ch; out += ch.encode()
    return bytes(out)


class Sim:
    def __init__(self):
        c = self.c = sh4emu.CPU(); c.heap = 0x200000
        pe = struct.unpack_from('<I', EXE, 0x3c)[0]; ib = struct.unpack_from('<I', EXE, pe + 52)[0]
        ns = struct.unpack_from('<H', EXE, pe + 6)[0]; so = pe + 24 + struct.unpack_from('<H', EXE, pe + 20)[0]
        for i in range(ns):
            n, vs, va, rs, ra = struct.unpack_from('<8sIIII', EXE, so + 40 * i)
            k = min(rs, vs); c.m[ib + va:ib + va + k] = EXE[ra:ra + k]
            if vs > k: c.m[ib + va + k:ib + va + vs] = bytes(vs - k)
        self.tex = {}; self.files = {}; self.mat = None; self.quads = []
        self.vb = c.alloc(40 * 4 * 300); c.w32(0x14DBCC + 28, self.vb); c.w32(0x14DBCC + 32, 0)
        H = c.hooks
        H[0x91990] = self.find_tex
        H[c.r32(0xFA020)] = self.sprintf
        H[0xD5FA4] = self.fopen; H[0xD6090] = self.fread; H[0xD61AC] = lambda c: 0
        H[0xD4020] = lambda c: c.alloc(c.r[4]); H[0xD4108] = lambda c: 0; H[0xD50D4] = lambda c: 0
        H[0xB69AC] = lambda c: self.cstr(c.r[4]).__len__()
        H[0xB6988] = self.utos
        H[c.r32(0xFA0B4)] = lambda c: (c.r[4] - 32) if 97 <= c.r[4] <= 122 else c.r[4]
        H[0xD7408] = self.setmat; H[0xD7228] = self.flush
        self.tex_ok = True

    def cstr(self, a):
        e = self.c.m.index(0, a); return bytes(self.c.m[a:e])

    def find_tex(self, c):
        nm = self.cstr(c.r[4]).decode()
        if nm.startswith('kr'):
            b, s = nm[2:4], nm[5:]; p = os.path.join(ROOT, 'work', 'font', s, 'k%s.png' % b)
            if not self.tex_ok or not os.path.exists(p): return 0
        else:
            p = os.path.join(ROOT, 'work', 'tex', {'dci_btnfont': 'dci_btnfont_09'}.get(nm, nm) + '.png')
        im = Image.open(p).convert('RGBA'); t = c.alloc(64)
        c.w16(t + 40, im.width); c.w16(t + 42, im.height); self.tex[t] = (nm, im); return t

    def sprintf(self, c):
        fmt = self.cstr(c.r[5]).decode(); assert fmt == '%s.tnf', fmt
        s = (self.cstr(c.r[6]).decode() + '.tnf').encode() + b'\0'; c.m[c.r[4]:c.r[4] + len(s)] = s; return len(s) - 1

    def fopen(self, c):
        nm = self.cstr(c.r[4]).decode().upper(); p = os.path.join(ROOT, 'work', 'disc', nm)
        if not os.path.exists(p): return 0
        h = c.alloc(4); self.files[h] = open(p, 'rb').read(); return h

    def fread(self, c):
        buf, sz, cnt, h = c.r[4], c.r[5], c.r[6], c.r[7]; d = self.files[h][:sz * cnt]
        c.m[buf:buf + len(d)] = d; return cnt

    def utos(self, c):
        c.fr[0] = sh4emu.f32(float(c.r[4] & 0xFFFFFFFF)); return 0

    def setmat(self, c):
        m = c.r[4]
        if m != self.mat: self.flush(c)
        self.mat = m; return 0

    def flush(self, c):
        cur = c.r32(0x14DBCC + 28); n = (cur - self.vb) // 40
        if n and self.mat:
            tex = c.r32(self.mat + 8)
            for q in range(n // 4):
                vs = []
                for k in range(4):
                    a = self.vb + 40 * (4 * q + k)
                    vs.append(tuple(sh4emu.b2f(c.r32(a + o)) for o in (0, 4, 24, 28)))
                self.quads.append((tex, vs))
        c.w32(0x14DBCC + 28, self.vb); c.w32(0x14DBCC + 32, 0); return 0

    def load_font(self, name):
        a = self.c.alloc(32); self.c.m[a:a + len(name) + 1] = name.encode() + b'\0'
        return self.c.call(0x73984, (a,))

    def print(self, font, s, x, y, flags=0x40, rect=None):
        c = self.c; b = enc(s) + b'\0'; a = c.alloc(len(b) + 4); c.m[a:a + len(b)] = b
        sp = 0x3FF000; r = 0
        if rect:
            r = c.alloc(8); c.w16(r, rect[0]); c.w16(r + 2, rect[1]); c.w16(r + 4, rect[2]); c.w16(r + 6, rect[3])
        c.w32(sp + 16, r); c.w32(sp + 20, 0); c.w32(sp + 24, flags)
        c.call(0x73CE8, (a, x, y, font), sp=sp); self.flush(c)

    def width(self, font, s):
        c = self.c; b = enc(s) + b'\0'; a = c.alloc(len(b) + 4); c.m[a:a + len(b)] = b
        return c.call(0x74934, (a, font))

    def render(self, path, W=640, H=200):
        out = Image.new('RGBA', (W, H), (20, 30, 60, 255))
        for tex, vs in self.quads:
            nm, im = self.tex[tex]
            xs = [v[0] for v in vs]; ys = [v[1] for v in vs]; us = [v[2] for v in vs]; vv = [v[3] for v in vs]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            u0, u1, v0, v1 = min(us) * im.width, max(us) * im.width, min(vv) * im.height, max(vv) * im.height
            g = im.crop((round(u0), round(v0), round(u1), round(v1)))
            if g.width <= 0 or g.height <= 0: continue
            g = g.resize((max(1, round(x1 - x0)), max(1, round(y1 - y0))), Image.NEAREST)
            if nm.endswith('smlfont'):
                L = g.convert('L'); g = Image.merge('RGBA', [Image.new('L', g.size, 255)] * 3 + [L])
            col = Image.new('RGBA', g.size, (255, 210, 90, 255)); col.putalpha(g.getchannel('A'))
            out.alpha_composite(col, (round(x0), round(y0)))
        out.crop((0, 0, W, H)).resize((W * 2, H * 2), Image.NEAREST).save(path)


def main():
    S = Sim()
    fonts = {}
    for nm in ['space2', 'space3', 'smlfont', 'dci_btnfont']:
        f = S.load_font(nm); assert f, nm
        nb = S.c.r32(f + 0x490); banks = [S.c.r32(f + 0x450 + 4 * k) for k in range(nb)]
        assert nb == 10 and all(banks), (nm, nb, banks)
        assert all(S.c.r32(b + 0x44C) == f for b in banks)
        assert all(S.c.m[b + 1] == S.c.m[f + 1] for b in banks)
        fonts[nm] = f
        print(nm, '적재 OK · 은행', nb, '· 줄 높이', S.c.m[f + 1])
    # 폭 대조
    for nm, f in fonts.items():
        tb = open(os.path.join(ROOT, 'work', 'font', nm, 'tables.bin'), 'rb').read()
        base = bytes(S.c.m[f:f + 0x402])
        for s in ['MISSION 임무 목표', '호송대를 호위·보호하라!', 'A가B', '이봐,제발…']:
            want = 0
            for ch in s:
                if ch in POS: n = POS[ch]; want += tb[(n // 96) * 0x402 + 0x102 + 0x80 + n % 96]
                else: want += base[0x102 + ord(ch)]
            got = S.width(f, s); assert got == want, (nm, s, got, want)
    print('폭 함수 대조 OK')
    lines = [('space2', 'MISSION OBJECTIVES 임무 목표', 10, 10, 0x40), ('space2', '가운데 정렬 CENTER 맞게', 320, 32, 0x44),
             ('space3', '여기는 레인저 2,제45 의용대,적 전투기가 따라붙었다.', 10, 56, 0x40),
             ('smlfont', 'TARGET 목표 거리 1200', 10, 76, 0x140),
             ('dci_btnfont', 'New Game 새 게임 · 설정', 10, 92, 0x40),
             ('space2', '줄1 첫 줄\n둘째 줄 LINE 2', 10, 120, 0x40)]
    for nm, s, x, y, fl in lines: S.print(fonts[nm], s, x, y, fl)
    S.print(fonts['space3'], '레이더 왼쪽에 자신의 기체가 표시됩니다.기체 그림을 두 겹의 분할 고리가 둘러싸고,앞·뒤·옆 구역으로 나뉩니다.', 330, 120, 0x42, rect=(0, 620, 0, 480))
    S.print(fonts['space3'], '레이더 왼쪽에 자신의 기체가 표시됩니다.기체 그림을 두 겹의 분할 고리가 둘러싸고,앞·뒤·옆 구역으로 나뉩니다.', 10, 160, 0x42, rect=(0, 300, 0, 480))
    p = os.path.join(ROOT, 'work', 'font', 'sim_print.png'); S.render(p, 640, 230)
    print('사각형', len(S.quads), '→', p)
    # 은행 텍스처가 없을 때(VRAM 부족 등) 죽지 않고 건너뛰는지
    S2 = Sim(); S2.tex_ok = False; f = S2.load_font('space2')
    assert f and all(S2.c.r32(f + 0x450 + 4 * k) == 0 for k in range(10))
    S2.print(f, 'AB 한글 CD', 10, 10, 0x40); print('은행 없음: 사각형', len(S2.quads), '(영문 4자+공백 2 = 6)'); assert len(S2.quads) == 6


if __name__ == '__main__':
    main()
