# -*- coding: utf-8 -*-
"""MSSPEECH.HOG 음성(.ut, 'CB00') 해독 — 게임 코드를 sh4emu 로 그대로 실행 (2026-12-12).
게임 경로(GAME.EXE):
  0x2B534 재생 → 0x2BAD8 XOR 풀기(12바이트째부터 키 AB 2D 9A AA, 위치&3) → 데이터 = 버퍼+12, 표본 수 = u32[8]>>1
  0x2B934 → 0xAD16C(데이터, 상태=S+16) 초기화 · 0x2B1BC 가 432표본마다 0xAD250(상태) → 실수 출력 S+0x694[432]
  출력 = 실수 + 12582912.0(0x4B400000) 정수화 → 16비트. DirectSound 버퍼 22050Hz 모노(0x2AF7C 인자 0x5622).
  COREDLL 서수 2001(썽크 0xB69E8) = _divls(0 쪽 버림) — 0WINCEOS.BIN 내보내기 표로 확정
사용: python tools/speechdec.py 이름 [이름…]  → work/speech_wav/이름.wav
"""
import sys, os, struct, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sh4emu, bigf

KEY = bytes([0xAB, 0x2D, 0x9A, 0xAA])
FRAME = 432
def unxor(b):
    b = bytearray(b)
    if b[:3] == b'man' or b[:2] == b'CB': return bytes(b)
    for i in range(12, len(b)): b[i] ^= KEY[i & 3]
    return bytes(b)

def _div(c):
    a = sh4emu.s32(c.r[4]); d = sh4emu.s32(c.r[5])
    q = abs(a) // abs(d)
    return q if (a >= 0) == (d >= 0) else -q

def decode(raw, cpu=None):
    b = unxor(raw)
    assert b[4:8] == b'CB00', b[4:12]
    nsamp = struct.unpack_from('<I', b, 8)[0] >> 1
    c = sh4emu.CPU(); c.hooks[0xB69E8] = _div
    buf = c.alloc(len(b) + 64); c.m[buf:buf + len(b)] = b
    S = c.alloc(0x2000)
    c.w32(S, buf + 12)
    c.call(0xAD16C, (buf + 12, S + 16))
    out = []
    while len(out) < nsamp:
        c.call(0xAD250, (S + 16,))
        for k in range(FRAME):
            x = sh4emu.b2f(c.r32(S + 0x694 + 4 * k))
            v = int(round(x))                      # 게임: +12582912.0 으로 최근접 정수
            out.append(max(-32768, min(32767, v)))
    return out[:nsamp], c.steps

def write_wav(path, samples, rate=22050):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(struct.pack('<%dh' % len(samples), *samples))

if __name__ == '__main__':
    import time
    ents, rd = bigf.open_hog('MSSPEECH.HOG'); E = {n: (o, s) for n, o, s in ents}
    od = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work', 'speech_wav'); os.makedirs(od, exist_ok=True)
    for name in sys.argv[1:]:
        t = time.time(); s, steps = decode(rd(*E[name]))
        write_wav(os.path.join(od, name + '.wav'), s)
        print(name, len(s), '표본', '%.2f초' % (len(s) / 22050), '명령', steps, '%.1fs' % (time.time() - t), '최대', max(map(abs, s)))
