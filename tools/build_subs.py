# -*- coding: utf-8 -*-
r"""음성 자막 자료 (2026-12-13) — build_exe.py 가 .kr 구역에 넣는다.
표 SUBTAB = u32 개수 + (u32 이름 해시, u32 항목)×개수   · 이름 해시 = 소문자 FNV-1a(32)
항목 = u32 길이 ms, u32 쪽 수, 쪽×(u32 시작 ms, u32 y, u32 글 포인터)
쪽 나누기(12-13 고침 «거야.»만 남는 쪽): 문장 단위로 두 줄(한 줄 ≤ 430 px)에 들어가는 만큼 한 쪽, 두 줄 넘는 한 문장은
           쪽마다 비슷한 길이로 고르게, 두 줄은 긴 줄이 가장 짧게 꺾음. 쪽 시간 = 글자 수 비례. y = 화면 640×480 에서 조준 고리 아래·레이더 위(줄 수에 따라 가운데 맞춤).
번역 «-» = 자막 없음. 길이 = work/speech_wav/<이름>.wav.
  python tools/build_subs.py  → 쪽 나눔 미리보기 work/build/subs_preview.tsv"""
import os, sys, json, glob, wave, struct, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from build_text import encode, POS, CM
LINE_W = 430; LINES = 2; LINE_H = 14; Y_MID = 341
TB = open(os.path.join(ROOT, 'work', 'font', 'space3', 'tables.bin'), 'rb').read()
BASE = open(os.path.join(ROOT, 'work', 'disc', 'SPACE3.TNF'), 'rb').read()


def fnv(name):
    h = 0x811c9dc5
    for c in name.lower().encode():
        h ^= c; h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def width(s):
    w = 0
    for ch in s:
        if ch in POS: n = POS[ch]; w += TB[(n // 96) * 0x402 + 0x102 + 0x80 + n % 96]
        else: w += BASE[0x102 + ord(ch)]
    return w


def balance(words):
    """낱말들을 한 줄 또는 두 줄로 — 두 줄이면 긴 줄이 가장 짧게 되는 곳에서 꺾음"""
    t = ' '.join(words)
    if width(t) <= LINE_W: return [t]
    best = None
    for k in range(1, len(words)):
        a, b = ' '.join(words[:k]), ' '.join(words[k:])
        m = max(width(a), width(b))
        if m <= LINE_W and (best is None or m < best[0]): best = (m, [a, b])
    return best[1] if best else None


def split_even(words):
    """두 줄에 안 들어가는 한 문장 → 쪽 수를 최소로, 쪽마다 비슷한 길이로 나눔"""
    tot = width(' '.join(words))
    for n in range(2, 20):
        out = []; i = 0; ok = True
        for p in range(n):
            if i >= len(words): ok = False; break
            target = tot * (p + 1) / n; j = i + 1
            while j < len(words) and width(' '.join(words[:j + 1])) <= target + 8: j += 1
            if p == n - 1: j = len(words)
            ls = balance(words[i:j])
            if ls is None: ok = False; break
            out.append(ls); i = j
        if ok and i == len(words): return out
    raise SystemExit('⛔ 쪽 나누기 실패: ' + ' '.join(words))


def sentences(text):
    return [x for x in re.split(r'(?<=[.!?…])(?=[^.!?…\s"”’»)])', text.strip()) if x]


def pages_of_text(text):
    pages = []; cur = []
    for snt in sentences(text):
        cand = cur + snt.split(' ') if not cur else cur[:-1] + [cur[-1] + snt.split(' ')[0]] + snt.split(' ')[1:] if False else None
        trial = (' '.join(cur) + snt) if cur else snt
        if balance(trial.split(' ')) is not None:
            cur = trial.split(' ')
            continue
        if cur: pages.append(balance(cur)); cur = []
        if balance(snt.split(' ')) is not None: cur = snt.split(' ')
        else: pages += split_even(snt.split(' '))
    if cur: pages.append(balance(cur))
    return pages


def pages_of(text, dur):
    pg = ['\n'.join(ls) for ls in pages_of_text(text)]
    tot = sum(len(p.replace(' ', '').replace('\n', '')) for p in pg); t = 0; out = []
    for p in pg:
        n = p.count('\n') + 1
        out.append((int(t), Y_MID - n * LINE_H // 2, p))
        t += dur * len(p.replace(' ', '').replace('\n', '')) / tot
    return out


def load():
    ko = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'work', 'tsv_speech', '*.tsv'))):
        for l in open(f, encoding='utf-8').read().splitlines()[1:]:
            c = l.split('\t'); ko[c[0]] = c[-1]
    ms = json.load(open(os.path.join(ROOT, 'work', 'text', 'speech_master.json'), encoding='utf-8'))
    items = []
    for e in ms:
        k = ko[e['id']].replace('⏎', ' ')
        if k.strip() == '-' or not k.strip(): continue
        for nm in e['names']:
            w = wave.open(os.path.join(ROOT, 'work', 'speech_wav', nm + '.wav'))
            dur = int(w.getnframes() * 1000 / w.getframerate()) + 300           # 끝에 0.3초 여유
            items.append((nm, e['id'], k, dur))
    return items


def build(base):
    items = load(); hs = {}
    for nm, sid, k, dur in items:
        h = fnv(nm)
        if h in hs: assert hs[h][0].lower() == nm.lower(), ('해시 충돌', nm, hs[h][0])
        hs[h] = (nm, sid, k, dur)
    d = bytearray(); lab = {}
    lab['RING'] = len(d); d += bytes(72)                       # 8×(버퍼, 항목) + 쓸 자리
    lab['CUR'] = len(d); d += bytes(8)                         # 항목, 시작 tick
    lab['SHADOW'] = len(d); d += struct.pack('<3f', 0, 0, 0)
    lab['TEXTCOL'] = len(d); d += struct.pack('<3f', 255, 240, 200)
    keys = sorted(hs); lab['SUBTAB'] = len(d); d += struct.pack('<I', len(keys)); tab_at = len(d); d += bytes(8 * len(keys))
    text_at = {}; ent_at = {}; prev = []
    for h in keys:
        nm, sid, k, dur = hs[h]
        if (sid, dur) not in ent_at:
            pg = pages_of(k, dur); at = len(d)
            d += struct.pack('<II', dur, len(pg))
            fix = []
            for st, y, t in pg:
                fix.append(len(d) + 8); d += struct.pack('<III', st, y, 0)
            for (st, y, t), fo in zip(pg, fix):
                b = encode(t, sid)
                if b not in text_at: text_at[b] = len(d); d += b + b'\0'; d += bytes((-len(d)) % 4)
                struct.pack_into('<I', d, fo, base + text_at[b])
            ent_at[(sid, dur)] = at; prev.append((nm, sid, dur, pg))
        struct.pack_into('<II', d, tab_at + 8 * keys.index(h), h, base + ent_at[(sid, dur)])
    return bytes(d), {k: base + v for k, v in lab.items()}, prev


if __name__ == '__main__':
    d, lab, prev = build(0x200000)
    with open(os.path.join(ROOT, 'work', 'build', 'subs_preview.tsv'), 'w', encoding='utf-8') as f:
        for nm, sid, dur, pg in prev:
            for st, y, t in pg: f.write('%s\t%s\t%d\t%d\t%d\t%s\n' % (nm, sid, dur, st, y, t.replace('\n', '⏎')))
    print('자막 항목', len(prev), '· 자료', len(d), 'B · 쪽 최다', max(len(p[3]) for p in prev))
