# -*- coding: utf-8 -*-
r"""SFD 동영상 자막 굽기 (2026-12-13, 블랙 매트릭스 tools/moviesub.py 를 스타랜서용으로 고침)
블랙 매트릭스와 다른 점:
  · 스타랜서 원본 GOP 는 «IPPBPB…/IBPB…(B 1장, 열린 GOP)·장면 전환마다 GOP 안 I» 라 ffmpeg 가 같은 구조를 못 낸다.
    → 그림 «개수»만 같으면 된다: 코딩 순서 j번째 그림의 해독 시각은 종류와 무관하게 (j+1)×주기이므로
      새 그림 j 를 «원래 그림 j 가 시작하던 패킷 첫 바이트» 이후에 놓으면 도착 시각이 원본과 같거나 늦지 않다(늦음 한도 LATE_MAX).
  · 영상 «전체»를 다시 인코딩(자막이 처음부터 끝까지 있음) — 앞부분만 바꾸는 이음 없음 → 열린 GOP 참조 문제 없음.
  · PTS = (새 GOP 첫 표시 번호 + 시간 참조)×주기, DTS = (코딩 순서+1)×주기 (원본에서 같은 규칙인지 먼저 검산)
  · 파일 크기·소리(ADX) 패킷·팩 위치 그대로. 원본 = work/disc/sfd/*.SFD, 결과 = work/build/movie/*.SFD (discbuild 가 집어감)
    볼 용도 mp4 = work/movie_kr/preview/*.mp4
자막 원고 = work/asr/movie_cues.tsv (id, name, start, end, KO — tools/movie_retime.py 가 낱말 시각으로 맞춤)
  python tools/moviesub.py [이름 …]"""
import bisect, csv, os, re, struct, subprocess, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
exec(open(os.path.join(HERE, 'sfd.py'), encoding='utf-8').read().split("if __name__")[0])     # packets()
FF = r'C:\claude\utils\ffmpeg-9.0.1-essentials_build\bin\ffmpeg.exe'
FONT = r'C:\claude\utils\font\nanum-gothic\NanumGothicBold.ttf'
CUES = os.path.join(ROOT, 'work', 'asr', 'movie_cues.tsv')
PUNCT = ',.!?…~:;'
LATE_MAX = 8192
RATE = {2: 3750, 3: 3600, 4: 3003, 5: 3000}                               # 원본은 GOP 마다 몇 틱 어긋남(3006 증가) — 허용 TOL                               # 프레임율 부호 → 90 kHz 주기
RSTR = {2: '24', 3: '25', 4: '30000/1001', 5: '30'}                       # 그림 수 보존: setpts=N/율 + -r
FPS = {2: 24, 3: 25, 4: 30000 / 1001, 5: 30}
TOL = 400                                                                # 90 kHz 틱(4.4 ms) — 원본 타임스탬프와 «정확한 시각»의 차 한도
QS = (2, 3, 4, 5, 6, 7, 8, 10, 12, 14, 16, 20, 24, 31)


def cues():
    out = collections.defaultdict(list)
    for r in csv.DictReader(open(CUES, encoding='utf-8'), delimiter='\t'):
        ko = (r['KO'] or '').strip()
        if not ko or ko == '-': continue
        ko = re.sub('([%s]) +' % re.escape(PUNCT), r'\1', ko)
        out[r['name']].append((float(r['start']), float(r['end']), ko))
    return out


def scodes(es):
    k = 0
    while True:
        k = es.find(b'\x00\x00\x01', k)
        if k < 0: return
        yield k, es[k + 3]; k += 3


def units(es):
    """그림마다 (단위 시작 = 앞 머리(B3/B8) 포함, 종류, 시간 참조) — 단위 경계 = 조각(01~AF) 뒤 첫 머리/그림 시작 코드"""
    out = []; prev_slice = True; start = None
    for k, c in scodes(es):
        if c in (0xB3, 0xB8, 0x00):
            if prev_slice: start = k
            prev_slice = False
            if c == 0x00:
                v = struct.unpack_from('>H', es, k + 4)[0]; out.append((start, (v >> 3) & 7, v >> 6, k))
        elif 1 <= c <= 0xAF: prev_slice = True
    out[0] = (0,) + out[0][1:]
    return out


def gop_first(es):
    """코딩 순서 j → 그 그림이 든 GOP 의 첫 표시 번호(= 앞 GOP 들의 그림 수 합)"""
    out = []; first = 0; j = 0
    for k, c in scodes(es):
        if c == 0xB8: first = j
        elif c == 0x00: out.append(first); j += 1
    return out


def get_ts(b, o):
    return ((b[o] >> 1) & 7) << 30 | b[o + 1] << 22 | (b[o + 2] >> 1) << 15 | b[o + 3] << 7 | b[o + 4] >> 1


def put_ts(b, o, mark, v):
    b[o] = mark | ((v >> 29) & 0xE) | 1
    b[o + 1] = (v >> 22) & 0xFF; b[o + 2] = ((v >> 14) & 0xFE) | 1
    b[o + 3] = (v >> 7) & 0xFF; b[o + 4] = ((v << 1) & 0xFE) | 1


def vwalk(b, P):
    """영상 패킷마다 (ES 위치, 타임스탬프 머리 위치 q, 종류 0x20/0x30/0, 길이, 패킷 머리 시작 st)"""
    pos = 0; out = []
    for i, sid, st, p, en in P:
        if sid != 0xE0: continue
        q = st
        while b[q] == 0xFF: q += 1
        if b[q] & 0xC0 == 0x40: q += 2
        out.append((pos, q, b[q] & 0xF0, en - p, st)); pos += en - p
    return out


def check_rule(b, P, es, per):
    U = units(es); starts = [u[3] for u in U]; gf = gop_first(es); bad = n = 0; sbad = []
    for pos, q, kind, ln, st in vwalk(b, P):
        if kind not in (0x20, 0x30): continue
        j = bisect.bisect_left(starts, pos)
        if j >= len(U) or starts[j] >= pos + ln: continue
        n += 1; want = (gf[j] + U[j][2]) * per
        if abs(get_ts(b, q) - want) > TOL: bad += 1; sbad.append((j, get_ts(b, q), want))
        if kind == 0x30 and abs(get_ts(b, q + 5) - (j + 1) * per) > TOL: bad += 1; sbad.append(('dts', j, get_ts(b, q + 5), (j + 1) * per))
    return n, bad, sbad[:5]


def text_w(s, fs):
    from PIL import ImageFont
    return ImageFont.truetype(FONT, fs).getlength(s) + 4


def wrap(t, maxw, fs):
    w = t.split(' '); lines = []; cur = ''
    for x in w:
        c = x if not cur else cur + ' ' + x
        if text_w(c, fs) <= maxw or not cur: cur = c
        else: lines.append(cur); cur = x
    if cur: lines.append(cur)
    for l in lines:
        if text_w(l, fs) > maxw: sys.exit('⛔ 한 낱말이 화면 폭 넘음 %r' % l)
    # 줄 길이 고르게: 마지막 줄이 너무 짧으면 앞에서 낱말 넘김
    return lines


def esc(t):
    return t.replace('\\', '\\\\').replace("'", '\u2019').replace(':', '\\:').replace(',', '\\,')


def filter_text(subs, W, H, fs, line):
    bot = 26 if (W, H) == (352, 304) else 6               # 브리핑 영상(352×304)은 아래 가장자리가 노란 투명 테 — 자막이 잘림(12-13 하스피)
    pages = []
    for a, b, t in subs:
        ls = wrap(t, W - 16, fs)
        pg = [ls[i:i + 2] for i in range(0, len(ls), 2)]
        tot = sum(len(''.join(x)) for x in pg); s = a
        for x in pg:
            e = b if x is pg[-1] else s + (b - a) * len(''.join(x)) / tot
            pages.append((s, e, x)); s = e
    out = []
    for a, b, ls in pages:
        for i, l in enumerate(ls):
            y = 'h-%d' % (bot + line * (len(ls) - i))
            out.append("drawtext=fontfile='%s':text='%s':fontsize=%d:expansion=none:fontcolor=white:borderw=2:bordercolor=0x101010:"
                       "x=(w-text_w)/2:y=%s:enable='between(t,%.3f,%.3f)'" % (FONT.replace('\\', '/').replace(':', '\\:'), esc(l), fs, y, a, b))
    return ',\n'.join(out), len(pages)


def burn(mv, subs):
    src_p = os.path.join(ROOT, 'work', 'disc', 'sfd', mv + '.SFD')
    src = open(src_p, 'rb').read(); P = packets(src)
    es = b''.join(src[p:e] for _, s, _, p, e in P if s == 0xE0)
    k = es.find(b'\x00\x00\x01\xb3'); fr = es[k + 7] & 15; per = RATE[fr]; fps = FPS[fr]
    W = (es[k + 4] << 4) | (es[k + 5] >> 4); H = ((es[k + 5] & 15) << 8) | es[k + 6]
    fs = 15 if W <= 320 else 16; line = fs + 3
    n_rule, bad, sb = check_rule(src, P, es, per)
    assert bad * 50 <= n_rule, ('원본 타임스탬프 규칙 다름', mv, n_rule, bad, sb)          # 장면 전환 GOP 안 I 몇 곳만 어긋남(원본 인코더 버릇)
    U = units(es); NP = len(U)
    ou = [u[0] for u in U]; oe = ou[1:] + [len(es)]
    gidx = []; g = -1; pics_seen = 0
    G = [kk for kk, c in scodes(es) if c == 0xB8]
    for u in U: gidx.append(bisect.bisect_right(G, u[3]) - 1)
    vst = [x[0] for x in vwalk(src, P)]
    flt_txt, npg = filter_text(subs, W, H, fs, line)
    od = os.path.join(ROOT, 'work', 'movie_kr'); os.makedirs(od, exist_ok=True)
    flt = os.path.join(od, '_filter_%s.txt' % mv); open(flt, 'w', encoding='utf-8').write('setpts=N/(%s)/TB,\n' % RSTR[fr] + flt_txt)
    head = os.path.join(od, '_%s.m1v' % mv)
    enc = {}
    def chunks(q):
        if q not in enc:
            cmd = [FF, '-v', 'error', '-y', '-i', src_p, '-an', '-r', RSTR[fr], '-/filter:v', flt, '-c:v', 'mpeg1video', '-g', '30', '-bf', '1',
                   '-sc_threshold', '1000000000', '-q:v', str(q), '-f', 'mpeg1video', head]
            subprocess.run(cmd, check=True)
            he = open(head, 'rb').read(); NU = units(he)
            assert len(NU) == NP, ('그림 수 다름', mv, q, NP, len(NU))
            st = [u[0] for u in NU] + [len(he)]
            enc[q] = [he[st[j]:st[j + 1]] for j in range(NP)]
        return enc[q]
    worst_c = chunks(QS[-1]); minrest = [0] * (NP + 1)
    for x in range(NP - 1, -1, -1): minrest[x] = minrest[x + 1] + len(worst_c[x])
    cut = len(es)
    if minrest[0] > cut: raise SystemExit('⛔ 최저 화질로도 자리 넘침 %s' % mv)
    buf = bytearray(); late = 0; used = []; j = 0
    while j < NP:
        g = gidx[j]; js = [x for x in range(j, NP) if gidx[x] == g]; nxt = js[-1] + 1
        for q in QS:
            c = chunks(q); tb = bytearray(); pos = len(buf); worst = 0
            for x in js:
                tgt = vst[bisect.bisect_right(vst, ou[x]) - 1] if x else 0
                tgt = min(tgt, cut - minrest[x])
                if pos + len(tb) < tgt: tb += bytes(tgt - pos - len(tb))
                tb += c[x]; worst = max(worst, pos + len(tb) - oe[x])
            if pos + len(tb) + minrest[nxt] <= cut and (worst <= LATE_MAX or q == QS[-1]): break
        else:
            raise SystemExit('⛔ GOP %d 자리 없음 %s' % (g, mv))
        buf += tb; late = max(late, worst); used.append(q); j = nxt
    assert len(buf) <= cut
    new_es = bytes(buf) + bytes(cut - len(buf))
    NU = units(new_es[:len(buf)]); assert len(NU) == NP
    starts = [u[3] for u in NU]; gf = gop_first(new_es[:len(buf)])
    out = bytearray(src); pos = 0; fixed = stuffed = 0
    for (i, sid, st, p, en) in P:
        if sid != 0xE0: continue
        ln = en - p; out[p:en] = new_es[pos:pos + ln]
        q0 = st
        while out[q0] == 0xFF: q0 += 1
        if out[q0] & 0xC0 == 0x40: q0 += 2
        kind = out[q0] & 0xF0
        if kind in (0x20, 0x30):
            jj = bisect.bisect_left(starts, pos)
            if jj < NP and starts[jj] < pos + ln:
                pts = (gf[jj] + NU[jj][2]) * per
                if kind == 0x30: put_ts(out, q0, 0x30, pts); put_ts(out, q0 + 5, 0x10, (jj + 1) * per)
                else: put_ts(out, q0, 0x20, pts)
                fixed += 1
            else:
                nn = 5 if kind == 0x20 else 10
                std = bytes(out[q0 - 2:q0]) if q0 - 2 >= st and out[q0 - 2] & 0xC0 == 0x40 else b''
                hl = q0 + nn - st
                out[st:q0 + nn] = b'\xff' * (hl - len(std) - 1) + std + b'\x0f'; stuffed += 1
        pos += ln
    assert len(out) == len(src)
    # 되읽기: 새 SFD 의 패킷·ES 가 우리가 만든 것과 같은지, 타임스탬프 규칙이 지켜지는지
    P2 = packets(bytes(out)); es2 = b''.join(out[p:e] for _, s, _, p, e in P2 if s == 0xE0)
    assert es2 == new_es and len(P2) == len(P)
    n2, bad2, sb2 = check_rule(bytes(out), P2, es2[:len(buf)], per)
    assert bad2 == 0, ('새 타임스탬프 규칙 어긋남', mv, sb2)
    bd = os.path.join(ROOT, 'work', 'build', 'movie'); os.makedirs(bd, exist_ok=True)
    dst = os.path.join(bd, mv + '.SFD'); open(dst, 'wb').write(out)
    vd = os.path.join(od, 'preview'); os.makedirs(vd, exist_ok=True)
    subprocess.run([FF, '-v', 'error', '-y', '-i', dst, '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k',
                    os.path.join(vd, mv + '.mp4')], check=True)
    qd = dict(sorted(collections.Counter(used).items()))
    print('%-22s %dx%d 자막 %2d(쪽 %d) · 그림 %d · GOP별 q %s · 자리 %d%% · 끝 늦음 %dB · 타임스탬프 %d 고침/%d 지움'
          % (mv, W, H, len(subs), npg, NP, qd, 100 * len(buf) // cut, late, fixed, stuffed), flush=True)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    C = cues(); want = sys.argv[1:] or sorted(C)
    for mv in want: burn(mv, C[mv])


if __name__ == '__main__':
    main()
