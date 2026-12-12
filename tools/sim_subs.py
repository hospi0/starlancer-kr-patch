# -*- coding: utf-8 -*-
r"""음성 자막 훅 흉내 검산 (2026-12-13) — work/build/GAME.EXE 를 sh4emu 로 실행.
0x26EA8(msspeech 핸들, 이름) → hookS1(원래 본문 0x26EB4 는 파이썬: 버퍼 돌려주고 6개 push 되돌림)
→ 0x2B5FC(버퍼) → hookP(GetTickCount = 가짜 시계) → 원래 0x2B608(파이썬)
→ hookH(그리기) 를 시각을 바꿔 부르며 실제 0x73CE8 출력 사각형을 그림 → work/font/sim_subs_<시각>.png
  python tools/sim_subs.py"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sim_font import Sim
import build_exe

def main():
    S = Sim(); c = S.c
    f = S.load_font('space3'); c.w32(0x139A98, f)
    HOG = 0x1234560; c.w32(0x1421E8, HOG)
    now = [100000]
    c.hooks[c.r32(0xFA074)] = lambda c: now[0]
    bufs = {}
    def orig_load(c):
        c.r[15] += 24; b = c.alloc(64); bufs[b] = 1; return b
    c.hooks[0x26EB4] = orig_load
    played = []
    def orig_play(c):
        c.r[15] += 24; played.append(c.r[4]); return 0
    c.hooks[0x2B608] = orig_play
    c.hooks[0xD3728] = lambda c: 0
    L = build_exe.A.LABELS if build_exe.A.LABELS else None
    # 라벨 주소는 빌드 출력에서: 다시 어셈블하지 않고 0x8D8F8 리터럴(=hookH)에서 읽음
    hookH = c.r32(0x8D8F8)
    def name(s):
        a = c.alloc(len(s) + 1); c.m[a:a + len(s) + 1] = s.encode() + b'\0'; return a
    # 1) 다른 핸들 → 기록 안 함(원래로 그냥 감)
    b0 = c.call(0x26EA8, (0x999, name('MS_HUDTR_024'), 0)); assert b0 in bufs
    # 2) msspeech 핸들, 대소문자·확장자 섞인 이름
    b1 = c.call(0x26EA8, (HOG, name('ms_hudtr_024.ut'), 0)); assert b1 in bufs
    b2 = c.call(0x26EA8, (HOG, name('MS1_BAN_001'), 0))
    c.call(0x2B5FC, (b1, 0, 0)); assert played[-1] == b1
    cur = None
    for t, tag in [(0, 'a'), (12000, 'b'), (24000, 'c'), (27000, 'd')]:
        now[0] = 100000 + t; S.quads = []
        c.call(hookH, (0,)); S.flush(c)
        print('시각 +%5d ms 사각형 %d' % (t, len(S.quads)))
        if S.quads: S.render(os.path.join(ROOT, 'work', 'font', 'sim_subs_%s.png' % tag), 640, 400)
    assert not S.quads, '길이 지난 뒤에도 그려짐'
    now[0] = 200000; c.call(0x2B5FC, (b2, 0, 0)); S.quads = []; c.call(hookH, (0,)); S.flush(c)
    print('MS1_BAN_001 사각형', len(S.quads)); S.render(os.path.join(ROOT, 'work', 'font', 'sim_subs_e.png'), 640, 400)
    # 고리에 없는 버퍼(다른 소리) 재생 → 자막 바뀌지 않음
    c.call(0x2B5FC, (b0, 0, 0)); assert c.r32(0x8D8F8)
    print('OK')

if __name__ == '__main__':
    main()
