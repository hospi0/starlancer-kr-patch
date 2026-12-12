# -*- coding: utf-8 -*-
"""GAME.EXE(윈도우 CE PE, SH4) 디스어셈블 — capstone SH4. 주소 = VA(이미지 베이스 0x10000).
  python tools/cedis.py <VA hex> [명령 수]   · 함수형: dis(va, n) / rd32(va) / off(va)"""
import sys, os, struct, capstone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = open(os.path.join(ROOT, 'work', 'disc', 'GAME.EXE'), 'rb').read()
_pe = struct.unpack_from('<I', EXE, 0x3c)[0]; IB = struct.unpack_from('<I', EXE, _pe + 24 + 28)[0]
_ns = struct.unpack_from('<H', EXE, _pe + 6)[0]; _so = _pe + 24 + struct.unpack_from('<H', EXE, _pe + 20)[0]
SECS = []
for i in range(_ns):
    n, vs, va, rs, ra = struct.unpack_from('<8sIIII', EXE, _so + 40 * i); SECS.append((n.rstrip(b'\0').decode(), IB + va, vs, ra, rs))
def off(v):
    for n, va, vs, ra, rs in SECS:
        if va <= v < va + max(vs, rs) and v - va < rs: return v - va + ra
    return None
def va_of(o):
    for n, va, vs, ra, rs in SECS:
        if ra <= o < ra + rs: return o - ra + va
def rd32(v): return struct.unpack_from('<I', EXE, off(v))[0]
def rd16(v): return struct.unpack_from('<H', EXE, off(v))[0]
MD = capstone.Cs(capstone.CS_ARCH_SH, capstone.CS_MODE_SH4 + capstone.CS_MODE_SHFPU + capstone.CS_MODE_LITTLE_ENDIAN)
def dis(v, n=60):
    out = []; o = off(v)
    for k in range(n):
        a = v + 2 * k; w = EXE[o + 2 * k:o + 2 * k + 2]
        ins = list(MD.disasm(w, a))
        t = (ins[0].mnemonic + ' ' + ins[0].op_str) if ins else '.word 0x%04x' % struct.unpack('<H', w)[0]
        # mov.l @(disp,pc) 리터럴 값 보이기
        hw = struct.unpack('<H', w)[0]
        if hw >> 12 == 0xD:
            la = (a & ~3) + 4 + (hw & 0xFF) * 4
            if off(la) is not None: t += '   ; =0x%08x' % rd32(la)
        elif hw >> 12 == 0x9:
            la = a + 4 + (hw & 0xFF) * 2
            if off(la) is not None: t += '   ; =0x%04x' % rd16(la)
        out.append('%08x  %04x  %s' % (a, hw, t))
    return out
if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    print('\n'.join(dis(int(sys.argv[1], 16), int(sys.argv[2]) if len(sys.argv) > 2 else 60)))

def xref_lit(target):
    """리터럴 풀 주소 target 을 읽는 mov.l @(disp,PC) 명령 주소들"""
    n, va, vs, ra, rs = SECS[0]; out = []
    for k in range(0, vs, 2):
        hw = struct.unpack_from('<H', EXE, ra + k)[0]
        if hw >> 12 == 0xD:
            a = va + k
            if (a & ~3) + 4 + (hw & 0xFF) * 4 == target: out.append(a)
    return out
def xref_val(val):
    """값 val 을 담은 리터럴을 읽는 명령"""
    import re
    res = []
    for m in re.finditer(re.escape(struct.pack('<I', val)), EXE):
        v = va_of(m.start())
        if v and m.start() % 2 == 0: res += xref_lit(v)
    return res
def calls_to(fn):
    """jsr 로 fn 을 부르는 곳(리터럴에 fn 주소)"""
    return xref_val(fn)

def bsr_to(fn):
    n, va, vs, ra, rs = SECS[0]; out = []
    for k in range(0, vs, 2):
        hw = struct.unpack_from('<H', EXE, ra + k)[0]
        if hw >> 12 in (0xB, 0xA):
            d = hw & 0xFFF
            if d & 0x800: d -= 0x1000
            if va + k + 4 + d * 2 == fn: out.append(('bsr' if hw >> 12 == 0xB else 'bra', hex(va + k)))
    return out
