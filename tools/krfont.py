# -*- coding: utf-8 -*-
r"""한글 «은행» 글꼴 만들기 (2026-12-13)

부호: 한글·특수 문자 n번 → 2바이트 [0x80 + n//96][0x80 + n%96]
  · 두 바이트 모두 0x80~0xDF — 게임 대문자 함수 0xB52BC 가 0xE0~0xFF 를 −0x20 으로 바꾸고(HUD),
    toupper(coredll 1091)는 a~z 만 바꾼다. ASCII 범위를 안 쓰므로 sprintf «%»·줄바꿈 «␊»·공백 검사와 안 부딪힌다.
  · 순서 = 게임 글(GTEXT/ITEXT) 글자(많이 쓴 순) → 무선 자막에만 나오는 글자. 은행 하나 = 96칸.
글꼴 벌(원본 글꼴마다 한글 은행 텍스처 + 0x402 B 표(원본 .tnf 와 같은 모양)):
  dci_btnfont(메뉴, 영문 대문자 잉크 4~16행) · space2(HUD, 3~12행) · space3(HUD 가는, 2~9행) · smlfont(작은, 3~7행)
산출: work/font/charmap.json · work/font/<벌>/kNN.png(텍스처) · work/font/<벌>/tables.bin(은행마다 0x402 B)
      · work/font/preview_<벌>.png(4배, 영문 원본 글자와 나란히)
  python tools/krfont.py"""
import os, sys, glob, json, collections, struct
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from bdf import Font
GAL = r'C:\claude\utils\font\Galmuri-v2.40.3'
NANUM_B = r'C:\claude\utils\font\nanum-gothic\NanumGothicBold.ttf'
BANK = 96; LEAD0 = 0x80; TRAIL0 = 0x80
SPECIAL = '·…→«»'
# 벌: 원본 tnf, 텍스처 크기, 칸 높이, 한글 잉크 윗줄(칸 안), 글꼴 종류, 형식(0x12 = VQ 4444 / 0x0A = VQ 565)
SETS = {
    'dci_btnfont': dict(tnf='DCI_BTNFONT.TNF', tex=256, cell_h=20, top=3, kind='ttf', path=NANUM_B, size=16, fmt=0x12),
    'space2':      dict(tnf='SPACE2.TNF',      tex=256, cell_h=15, top=2, kind='bdf', path=GAL + r'\Galmuri11-Bold.bdf', fmt=0x12),
    'space3':      dict(tnf='SPACE3.TNF',      tex=256, cell_h=12, top=0, kind='bdf', path=GAL + r'\Galmuri11.bdf', fmt=0x12),
    'smlfont':     dict(tnf='SMLFONT.TNF',     tex=128, cell_h=10, top=1, kind='bdf', path=GAL + r'\Galmuri9.bdf', fmt=0x0A),
}


def ko_rows():
    """(글 번역들, 무선 번역들) — 합쳐진 TSV 의 마지막 칸(KO)"""
    t, s = [], []
    for f in sorted(glob.glob(os.path.join(ROOT, 'work', 'tsv', '*.tsv'))):
        t += [l.split('\t')[-1] for l in open(f, encoding='utf-8').read().splitlines()[1:]]
    for f in sorted(glob.glob(os.path.join(ROOT, 'work', 'tsv_speech', '*.tsv'))):
        s += [l.split('\t')[-1] for l in open(f, encoding='utf-8').read().splitlines()[1:]]
    return t, s


def need(ch): return '가' <= ch <= '힣' or ch in SPECIAL


def charmap():
    t, s = ko_rows()
    ct = collections.Counter(ch for x in t for ch in x if need(ch))
    cs = collections.Counter(ch for x in s for ch in x if need(ch))
    order = [c for c, _ in sorted(ct.items(), key=lambda kv: (-kv[1], kv[0]))]
    order += [c for c, _ in sorted(cs.items(), key=lambda kv: (-kv[1], kv[0])) if c not in ct]
    for ch in SPECIAL:                                     # 안 쓰여도 자리는 둔다(번역 고칠 때 대비)
        if ch not in order: order.append(ch)
    return order, len(ct)


def code_of(n): return bytes([LEAD0 + n // BANK, TRAIL0 + n % BANK])


class Glyphs:
    """글자 → (잉크 마스크 Image 'L', 전진 폭) — 칸 높이·윗줄 기준으로 그림"""
    def __init__(self, cfg):
        self.cfg = cfg
        if cfg['kind'] == 'bdf':
            self.f = Font(cfg['path'])
            g = self.f.g[ord('가')]; w, h, xo, yo = g['bbx']
            self.ink_top = self.f.asc - (h + yo)           # «가» 잉크 윗줄(글꼴 윗선 기준)
        else:
            self.f = ImageFont.truetype(cfg['path'], cfg['size'] * 4)
            bb = self.f.getbbox('가'); self.ink_top = bb[1]

    def get(self, ch):
        c = self.cfg; H = c['cell_h']
        if c['kind'] == 'bdf':
            pts, adv = self.f.draw(ch)
            adv += 0 if ch in SPECIAL else 0
            im = Image.new('L', (max(adv, 1) + 1, H), 0)
            for x, y in pts:
                yy = y - self.ink_top + c['top']
                if 0 <= x < im.width and 0 <= yy < H: im.putpixel((x, yy), 255)
            return im, adv + 0
        S = 4; f = self.f
        bb = f.getbbox(ch); adv4 = f.getlength(ch)
        W4 = int(adv4) + 8
        big = Image.new('L', (W4, H * S), 0); d = ImageDraw.Draw(big)
        d.text((0, c['top'] * S - self.ink_top), ch, font=f, fill=255)
        adv = int(round(adv4 / S)) + 1
        im = big.resize((W4 // S, H), Image.LANCZOS).crop((0, 0, adv, H))
        return im, adv


def build_set(name, order):
    cfg = SETS[name]; T = cfg['tex']; H = cfg['cell_h']
    base = open(os.path.join(ROOT, 'work', 'disc', cfg['tnf']), 'rb').read()
    gl = Glyphs(cfg); od = os.path.join(ROOT, 'work', 'font', name); os.makedirs(od, exist_ok=True)
    nb = (len(order) + BANK - 1) // BANK; tables = b''; maxw = 0
    for b in range(nb):
        chars = order[b * BANK:(b + 1) * BANK]
        tex = Image.new('RGBA', (T, T), (255, 255, 255, 0) if cfg['fmt'] == 0x12 else (0, 0, 0, 255))
        tb = bytearray(0x402); tb[0] = base[0]; tb[1] = base[1]
        x = y = 0
        for k, ch in enumerate(chars):
            im, adv = gl.get(ch); maxw = max(maxw, adv)
            assert adv < 256 and im.width <= adv + 1
            if x + adv > T or x > 255: x = 0; y += H
            assert y + H <= T and y <= 255, (name, b, ch, '텍스처 넘침')
            if cfg['fmt'] == 0x12:
                tex.paste(Image.merge('RGBA', [Image.new('L', im.size, 255)] * 3 + [im]), (x, y))
            else:
                tex.paste(Image.merge('RGBA', [im, im, im, Image.new('L', im.size, 255)]), (x, y))
            s = TRAIL0 + k
            tb[2 + s] = H; tb[0x102 + s] = adv; tb[0x202 + s] = x; tb[0x302 + s] = y
            x += adv
        tex.save(os.path.join(od, 'k%02d.png' % b)); tables += bytes(tb)
    open(os.path.join(od, 'tables.bin'), 'wb').write(tables)
    return nb, maxw


def preview(name, order, sample):
    """원본 영문 글자 + 한글(은행 텍스처에서 표대로 잘라) 4배 — 실제 게임 찍기와 같은 규칙(윗줄 맞춤, 폭 = 전진)"""
    cfg = SETS[name]; base = open(os.path.join(ROOT, 'work', 'disc', cfg['tnf']), 'rb').read()
    src = {'dci_btnfont': 'dci_btnfont_09.png'}.get(name, name + '.png')
    btex = Image.open(os.path.join(ROOT, 'work', 'tex', src)).convert('RGBA')
    tb = open(os.path.join(ROOT, 'work', 'font', name, 'tables.bin'), 'rb').read()
    pos = {ch: n for n, ch in enumerate(order)}
    line = base[1]; lines = sample.split('\n')
    W = 4 + max(sum(9 * 2 + 20 for _ in l) for l in lines)
    out = Image.new('RGBA', (min(W, 1400), line * len(lines) + 8), (20, 30, 60, 255))
    yy = 4
    for l in lines:
        x = 4
        for ch in l:
            if ch in pos:
                n = pos[ch]; b, s = n // BANK, TRAIL0 + n % BANK; t = tb[b * 0x402:(b + 1) * 0x402]
                tex = Image.open(os.path.join(ROOT, 'work', 'font', name, 'k%02d.png' % b)).convert('RGBA')
                h, w, gx, gy = t[2 + s], t[0x102 + s], t[0x202 + s], t[0x302 + s]
            else:
                c = ord(ch.upper()) if name == 'smlfont' else ord(ch)
                tex = btex; h, w, gx, gy = base[2 + c], base[0x102 + c], base[0x202 + c], base[0x302 + c]
            g = tex.crop((gx, gy, gx + w, gy + h))
            if cfg['fmt'] == 0x0A:                             # 565 흑백 = 밝기를 알파로(덧셈 섞기 흉내)
                L = g.convert('L'); g = Image.merge('RGBA', [Image.new('L', g.size, 255)] * 3 + [L])
            col = Image.new('RGBA', g.size, (255, 200, 80, 255) if name.startswith('space') else (255, 255, 255, 255))
            col.putalpha(g.getchannel('A'))
            if x + w < out.width: out.alpha_composite(col, (x, yy))
            x += w
        yy += line
    out = out.resize((out.width * 4, out.height * 4), Image.NEAREST)
    out.save(os.path.join(ROOT, 'work', 'font', 'preview_%s.png' % name))


def main():
    order, ntext = charmap()
    json.dump({'order': order, 'bank': BANK, 'lead0': LEAD0, 'trail0': TRAIL0, 'text_chars': ntext},
              open(os.path.join(ROOT, 'work', 'font', 'charmap.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('글자', len(order), '(게임 글', ntext, ') 은행', (len(order) + BANK - 1) // BANK)
    sample = 'MISSION OBJECTIVES 임무 목표\nEscort the convoy 호송대를 호위·보호하라\n이봐,제발 실전 좀 봤으면 좋겠다…'
    for name in SETS:
        nb, mw = build_set(name, order); preview(name, order, sample)
        print(name, '은행', nb, '최대 전진 폭', mw)


if __name__ == '__main__':
    main()
