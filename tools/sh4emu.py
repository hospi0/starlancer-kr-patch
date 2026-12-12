# -*- coding: utf-8 -*-
"""GAME.EXE 의 SH4 코드를 그대로 실행하는 작은 해석기 (2026-12-12, 음성 코덱 0xAD16C·0xAD250 용).
- 정수 기본 명령 + FPU 단정도(FPSCR PR=0, SZ=0). 모르는 명령을 만나면 예외로 멈춘다(조용히 넘기지 않음).
- 메모리 = 평면 bytearray, 실행 파일 구역을 VA 그대로 올리고, 0x180000~ 를 힙·스택으로 쓴다.
- COREDLL 가져오기 썽크는 HOOKS 에 파이썬 함수로 대체(없는 썽크로 가면 예외).
"""
import struct, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cedis

MEM_SIZE = 0x400000
RET_MAGIC = 0x3FFFF0
_f = struct.Struct('<f'); _I = struct.Struct('<I')
def f32(x):
    return _f.unpack(_f.pack(x))[0]
def b2f(u): return _f.unpack(_I.pack(u & 0xFFFFFFFF))[0]
def f2b(x): return _I.unpack(_f.pack(x))[0]

class CPU:
    def __init__(self):
        self.m = bytearray(MEM_SIZE)
        for name, va, vs, ra, rs in cedis.SECS:
            n = min(rs, vs if vs else rs)
            self.m[va:va + n] = cedis.EXE[ra:ra + n]
        self.r = [0] * 16; self.fr = [0.0] * 16
        self.T = 0; self.pr = 0; self.macl = 0; self.mach = 0; self.fpul = 0; self.gbr = 0
        self.pc = 0; self.hooks = {}; self.cache = {}; self.steps = 0
        self.heap = 0x180000
    # 메모리
    def r8(self, a): return self.m[a]
    def r16(self, a): return self.m[a] | (self.m[a + 1] << 8)
    def r32(self, a): return _I.unpack_from(self.m, a)[0]
    def w8(self, a, v): self.m[a] = v & 0xFF
    def w16(self, a, v): self.m[a] = v & 0xFF; self.m[a + 1] = (v >> 8) & 0xFF
    def w32(self, a, v): _I.pack_into(self.m, a, v & 0xFFFFFFFF)
    def alloc(self, n):
        a = (self.heap + 15) & ~15; self.heap = a + n
        assert self.heap < 0x3F0000, '힙 넘침'
        return a
    # 호출
    def call(self, fn, args=(), sp=0x3FF000, limit=50_000_000):
        for i, v in enumerate(args): self.r[4 + i] = v & 0xFFFFFFFF
        self.r[15] = sp; self.pr = RET_MAGIC; self.pc = fn
        start = self.steps
        while self.pc != RET_MAGIC:
            self.step()
            if self.steps - start > limit: raise RuntimeError('명령 수 한도 초과 pc=%x' % self.pc)
        return self.r[0]
    def step(self):
        pc = self.pc
        if pc in self.hooks:
            self.r[0] = self.hooks[pc](self) & 0xFFFFFFFF; self.pc = self.pr; return
        op = self.cache.get(pc)
        if op is None:
            op = self.cache[pc] = decode(self.r16(pc), pc)
        self.steps += 1
        nxt = op(self)
        if nxt is None: self.pc = pc + 2
        elif isinstance(nxt, tuple):           # 지연 분기: (대상,)
            tgt = nxt[0]; self.pc = pc + 2
            dop = self.cache.get(pc + 2)
            if dop is None: dop = self.cache[pc + 2] = decode(self.r16(pc + 2), pc + 2)
            self.steps += 1
            r = dop(self)
            assert r is None, '지연 슬롯에 분기 pc=%x' % (pc + 2)
            self.pc = tgt
        else: self.pc = nxt

def s8(v): return v - 0x100 if v & 0x80 else v
def s12(v): return v - 0x1000 if v & 0x800 else v
def s32(v): v &= 0xFFFFFFFF; return v - 0x100000000 if v & 0x80000000 else v
M = 0xFFFFFFFF

def decode(w, pc):
    n = (w >> 8) & 15; m = (w >> 4) & 15; i8 = w & 0xFF; d4 = w & 15; top = w >> 12
    def bad(c): raise RuntimeError('모르는 명령 %04x @ %x' % (w, pc))
    if top == 0x6:
        k = d4
        if k == 3:
            def f(c): c.r[n] = c.r[m]
        elif k == 0:
            def f(c): v = c.m[c.r[m]]; c.r[n] = (v - 0x100 if v & 0x80 else v) & M
        elif k == 1:
            def f(c): v = c.r16(c.r[m]); c.r[n] = (v - 0x10000 if v & 0x8000 else v) & M
        elif k == 2:
            def f(c): c.r[n] = c.r32(c.r[m])
        elif k == 4:
            def f(c): a = c.r[m]; v = c.m[a]; c.r[m] = (a + 1) & M if n != m else c.r[m]; c.r[n] = (v - 0x100 if v & 0x80 else v) & M
        elif k == 5:
            def f(c): a = c.r[m]; v = c.r16(a); c.r[m] = (a + 2) & M; c.r[n] = (v - 0x10000 if v & 0x8000 else v) & M
        elif k == 6:
            def f(c): a = c.r[m]; v = c.r32(a); c.r[m] = (a + 4) & M; c.r[n] = v
        elif k == 7:
            def f(c): c.r[n] = (~c.r[m]) & M
        elif k == 8:
            def f(c): v = c.r[m]; c.r[n] = (v & 0xFFFF0000) | ((v & 0xFF) << 8) | ((v >> 8) & 0xFF)
        elif k == 9:
            def f(c): v = c.r[m]; c.r[n] = ((v >> 16) | (v << 16)) & M
        elif k == 0xA:
            def f(c): v = (0 - c.r[m] - c.T); c.T = 1 if (c.r[m] or c.T) else 0; c.r[n] = v & M   # negc
        elif k == 0xB:
            def f(c): c.r[n] = (-c.r[m]) & M
        elif k == 0xC:
            def f(c): c.r[n] = c.r[m] & 0xFF
        elif k == 0xD:
            def f(c): c.r[n] = c.r[m] & 0xFFFF
        elif k == 0xE:
            def f(c): v = c.r[m] & 0xFF; c.r[n] = (v - 0x100 if v & 0x80 else v) & M
        elif k == 0xF:
            def f(c): v = c.r[m] & 0xFFFF; c.r[n] = (v - 0x10000 if v & 0x8000 else v) & M
        else: return bad
        return f
    if top == 0xE:
        imm = s8(i8) & M
        def f(c): c.r[n] = imm
        return f
    if top == 0x9:
        la = pc + 4 + i8 * 2
        def f(c): v = c.r16(la); c.r[n] = (v - 0x10000 if v & 0x8000 else v) & M
        return f
    if top == 0xD:
        la = (pc & ~3) + 4 + i8 * 4
        def f(c): c.r[n] = c.r32(la)
        return f
    if top == 0x7:
        imm = s8(i8)
        def f(c): c.r[n] = (c.r[n] + imm) & M
        return f
    if top == 0x3:
        k = d4
        if k == 0xC:
            def f(c): c.r[n] = (c.r[n] + c.r[m]) & M
        elif k == 8:
            def f(c): c.r[n] = (c.r[n] - c.r[m]) & M
        elif k == 0:
            def f(c): c.T = int(c.r[n] == c.r[m])
        elif k == 2:
            def f(c): c.T = int(c.r[n] >= c.r[m])
        elif k == 3:
            def f(c): c.T = int(s32(c.r[n]) >= s32(c.r[m]))
        elif k == 6:
            def f(c): c.T = int(c.r[n] > c.r[m])
        elif k == 7:
            def f(c): c.T = int(s32(c.r[n]) > s32(c.r[m]))
        elif k == 5:
            def f(c): p = c.r[n] * c.r[m]; c.macl = p & M; c.mach = (p >> 32) & M
        elif k == 0xD:
            def f(c): p = s32(c.r[n]) * s32(c.r[m]); c.macl = p & M; c.mach = (p >> 32) & M
        else: return bad
        return f
    if top == 0x2:
        k = d4
        if k == 0:
            def f(c): c.m[c.r[n]] = c.r[m] & 0xFF
        elif k == 1:
            def f(c): c.w16(c.r[n], c.r[m])
        elif k == 2:
            def f(c): c.w32(c.r[n], c.r[m])
        elif k == 4:
            def f(c): v = c.r[m]; c.r[n] = (c.r[n] - 1) & M; c.m[c.r[n]] = v & 0xFF
        elif k == 5:
            def f(c): v = c.r[m]; c.r[n] = (c.r[n] - 2) & M; c.w16(c.r[n], v)
        elif k == 6:
            def f(c): v = c.r[m]; c.r[n] = (c.r[n] - 4) & M; c.w32(c.r[n], v)
        elif k == 8:
            def f(c): c.T = int((c.r[n] & c.r[m]) == 0)
        elif k == 9:
            def f(c): c.r[n] &= c.r[m]
        elif k == 0xA:
            def f(c): c.r[n] ^= c.r[m]
        elif k == 0xB:
            def f(c): c.r[n] |= c.r[m]
        elif k == 0xC:
            def f(c):
                x = c.r[n] ^ c.r[m]
                c.T = int(any(((x >> s) & 0xFF) == 0 for s in (0, 8, 16, 24)))
        elif k == 0xE:
            def f(c): c.macl = ((c.r[n] & 0xFFFF) * (c.r[m] & 0xFFFF)) & M
        elif k == 0xF:
            def f(c):
                a = c.r[n] & 0xFFFF; b = c.r[m] & 0xFFFF
                a = a - 0x10000 if a & 0x8000 else a; b = b - 0x10000 if b & 0x8000 else b
                c.macl = (a * b) & M
        else: return bad
        return f
    if top == 0x1:
        d = d4 * 4
        def f(c): c.w32((c.r[n] + d) & M, c.r[m])
        return f
    if top == 0x5:
        d = d4 * 4
        def f(c): c.r[n] = c.r32((c.r[m] + d) & M)
        return f
    if top == 0x0:
        k = d4
        if w == 0x0009:
            def f(c): pass
            return f
        if w == 0x000B:
            def f(c): return (c.pr,)
            return f
        if w == 0x0008:
            def f(c): c.T = 0
            return f
        if w == 0x0018:
            def f(c): c.T = 1
            return f
        if k == 4:
            def f(c): c.m[(c.r[0] + c.r[n]) & M] = c.r[m] & 0xFF
        elif k == 5:
            def f(c): c.w16((c.r[0] + c.r[n]) & M, c.r[m])
        elif k == 6:
            def f(c): c.w32((c.r[0] + c.r[n]) & M, c.r[m])
        elif k == 0xC:
            def f(c): v = c.m[(c.r[0] + c.r[m]) & M]; c.r[n] = (v - 0x100 if v & 0x80 else v) & M
        elif k == 0xD:
            def f(c): v = c.r16((c.r[0] + c.r[m]) & M); c.r[n] = (v - 0x10000 if v & 0x8000 else v) & M
        elif k == 0xE:
            def f(c): c.r[n] = c.r32((c.r[0] + c.r[m]) & M)
        elif k == 7:
            def f(c): c.macl = (c.r[n] * c.r[m]) & M
        elif w & 0xF0FF == 0x0029:
            def f(c): c.r[n] = c.T
        elif w & 0xF0FF == 0x001A:
            def f(c): c.r[n] = c.macl
        elif w & 0xF0FF == 0x000A:
            def f(c): c.r[n] = c.mach
        elif w & 0xF0FF == 0x002A:
            def f(c): c.r[n] = c.pr
        elif w & 0xF0FF == 0x005A:
            def f(c): c.r[n] = c.fpul
        elif w & 0xF0FF == 0x0003:
            def f(c): c.pr = (pc + 4) & M; return ((pc + 4 + c.r[n]) & M,)
        elif w & 0xF0FF == 0x0023:
            def f(c): return ((pc + 4 + c.r[n]) & M,)
        else: return bad
        return f
    if top == 0x4:
        lo = i8
        if d4 == 0xD:
            def f(c):
                s = s32(c.r[m]); v = c.r[n]
                if s >= 0: c.r[n] = (v << (s & 31)) & M
                else:
                    sh = (-s) & 31
                    c.r[n] = 0 if sh == 0 else (v >> sh)
            return f
        if d4 == 0xC:
            def f(c):
                s = s32(c.r[m]); v = s32(c.r[n])
                if s >= 0: c.r[n] = (v << (s & 31)) & M
                else:
                    sh = (-s) & 31
                    c.r[n] = ((-1 if v < 0 else 0) if sh == 0 else (v >> sh)) & M
            return f
        tbl = {
            0x00: lambda c: (setattr(c, 'T', c.r[n] >> 31), c.r.__setitem__(n, (c.r[n] << 1) & M)),
            0x20: lambda c: (setattr(c, 'T', c.r[n] >> 31), c.r.__setitem__(n, (c.r[n] << 1) & M)),
            0x01: lambda c: (setattr(c, 'T', c.r[n] & 1), c.r.__setitem__(n, c.r[n] >> 1)),
            0x21: lambda c: (setattr(c, 'T', c.r[n] & 1), c.r.__setitem__(n, (s32(c.r[n]) >> 1) & M)),
            0x08: lambda c: c.r.__setitem__(n, (c.r[n] << 2) & M),
            0x09: lambda c: c.r.__setitem__(n, c.r[n] >> 2),
            0x18: lambda c: c.r.__setitem__(n, (c.r[n] << 8) & M),
            0x19: lambda c: c.r.__setitem__(n, c.r[n] >> 8),
            0x28: lambda c: c.r.__setitem__(n, (c.r[n] << 16) & M),
            0x29: lambda c: c.r.__setitem__(n, c.r[n] >> 16),
            0x15: lambda c: setattr(c, 'T', int(s32(c.r[n]) > 0)),
            0x11: lambda c: setattr(c, 'T', int(s32(c.r[n]) >= 0)),
            0x10: lambda c: (c.r.__setitem__(n, (c.r[n] - 1) & M), setattr(c, 'T', int(c.r[n] == 0))),
            0x24: lambda c: (lambda t: (c.r.__setitem__(n, ((c.r[n] << 1) | c.T) & M), setattr(c, 'T', t)))(c.r[n] >> 31),
            0x25: lambda c: (lambda t: (c.r.__setitem__(n, (c.r[n] >> 1) | (c.T << 31)), setattr(c, 'T', t)))(c.r[n] & 1),
            0x04: lambda c: (lambda t: (c.r.__setitem__(n, ((c.r[n] << 1) | t) & M), setattr(c, 'T', t)))(c.r[n] >> 31),
            0x05: lambda c: (lambda t: (c.r.__setitem__(n, (c.r[n] >> 1) | (t << 31)), setattr(c, 'T', t)))(c.r[n] & 1),
            0x22: lambda c: (c.r.__setitem__(n, (c.r[n] - 4) & M), c.w32(c.r[n], c.pr)),
            0x26: lambda c: (setattr(c, 'pr', c.r32(c.r[n])), c.r.__setitem__(n, (c.r[n] + 4) & M)),
            0x5A: lambda c: setattr(c, 'fpul', c.r[n]),
            0x1E: lambda c: setattr(c, 'gbr', c.r[n]),
            0x2A: lambda c: setattr(c, 'pr', c.r[n]),
            0x16: lambda c: (setattr(c, 'macl', c.r32(c.r[n])), c.r.__setitem__(n, (c.r[n] + 4) & M)),
        }
        if lo in tbl:
            g = tbl[lo]
            def f(c): g(c)
            return f
        if lo == 0x0B:
            def f(c): c.pr = (pc + 4) & M; return (c.r[n],)
            return f
        if lo == 0x2B:
            def f(c): return (c.r[n],)
            return f
        if lo == 0x6A or lo == 0x66:     # lds Rm,fpscr / lds.l @Rm+,fpscr — PR·SZ 0 만 허용
            def f(c):
                v = c.r[n] if lo == 0x6A else c.r32(c.r[n])
                if lo == 0x66: c.r[n] = (c.r[n] + 4) & M
                assert v & 0x180000 == 0, 'FPSCR PR/SZ 켜짐'
            return f
        return bad
    if top == 0x8:
        k = n
        if k == 0x8:
            imm = s8(i8) & M
            def f(c): c.T = int(c.r[0] == imm)
            return f
        if k in (0x9, 0xB, 0xD, 0xF):
            tgt = pc + 4 + s8(i8) * 2
            if k == 0x9:
                def f(c): return tgt if c.T else None
            elif k == 0xB:
                def f(c): return tgt if not c.T else None
            elif k == 0xD:
                def f(c): return (tgt,) if c.T else (pc + 4,)
            else:
                def f(c): return (tgt,) if not c.T else (pc + 4,)
            return f
        if k == 0x0:
            rn = m; d = d4
            def f(c): c.m[(c.r[rn] + d) & M] = c.r[0] & 0xFF
            return f
        if k == 0x1:
            rn = m; d = d4 * 2
            def f(c): c.w16((c.r[rn] + d) & M, c.r[0])
            return f
        if k == 0x4:
            rm = m; d = d4
            def f(c): v = c.m[(c.r[rm] + d) & M]; c.r[0] = (v - 0x100 if v & 0x80 else v) & M
            return f
        if k == 0x5:
            rm = m; d = d4 * 2
            def f(c): v = c.r16((c.r[rm] + d) & M); c.r[0] = (v - 0x10000 if v & 0x8000 else v) & M
            return f
        return bad
    if top == 0xA:
        tgt = pc + 4 + s12(w & 0xFFF) * 2
        def f(c): return (tgt,)
        return f
    if top == 0xB:
        tgt = pc + 4 + s12(w & 0xFFF) * 2
        def f(c): c.pr = (pc + 4) & M; return (tgt,)
        return f
    if top == 0xC:
        k = n
        if k == 0x7:
            la = (pc & ~3) + 4 + i8 * 4
            def f(c): c.r[0] = la
            return f
        if k == 0x9:
            def f(c): c.r[0] &= i8
            return f
        if k == 0xB:
            def f(c): c.r[0] |= i8
            return f
        if k == 0xA:
            def f(c): c.r[0] ^= i8
            return f
        if k == 0x8:
            def f(c): c.T = int((c.r[0] & i8) == 0)
            return f
        return bad
    if top == 0xF:
        k = d4
        if k == 0:
            def f(c): c.fr[n] = f32(c.fr[n] + c.fr[m])
        elif k == 1:
            def f(c): c.fr[n] = f32(c.fr[n] - c.fr[m])
        elif k == 2:
            def f(c): c.fr[n] = f32(c.fr[n] * c.fr[m])
        elif k == 3:
            def f(c): c.fr[n] = f32(c.fr[n] / c.fr[m])
        elif k == 4:
            def f(c): c.T = int(c.fr[n] == c.fr[m])
        elif k == 5:
            def f(c): c.T = int(c.fr[n] > c.fr[m])
        elif k == 6:
            def f(c): c.fr[n] = b2f(c.r32((c.r[0] + c.r[m]) & M))
        elif k == 7:
            def f(c): c.w32((c.r[0] + c.r[n]) & M, f2b(c.fr[m]))
        elif k == 8:
            def f(c): c.fr[n] = b2f(c.r32(c.r[m]))
        elif k == 9:
            def f(c): c.fr[n] = b2f(c.r32(c.r[m])); c.r[m] = (c.r[m] + 4) & M
        elif k == 0xA:
            def f(c): c.w32(c.r[n], f2b(c.fr[m]))
        elif k == 0xB:
            def f(c): c.r[n] = (c.r[n] - 4) & M; c.w32(c.r[n], f2b(c.fr[m]))
        elif k == 0xC:
            def f(c): c.fr[n] = c.fr[m]
        elif k == 0xE:
            def f(c): c.fr[n] = f32(c.fr[0] * c.fr[m] + c.fr[n])
        elif k == 0xD:
            sub = m
            if sub == 0x2:
                def f(c): c.fr[n] = f32(float(s32(c.fpul)))
            elif sub == 0x3:
                def f(c):
                    x = c.fr[n]
                    if x != x: v = 0x80000000
                    elif x >= 2147483647.0: v = 0x7FFFFFFF
                    elif x <= -2147483648.0: v = 0x80000000
                    else: v = int(x) & M
                    c.fpul = v
            elif sub == 0x4:
                def f(c): c.fr[n] = -c.fr[n]
            elif sub == 0x5:
                def f(c): c.fr[n] = abs(c.fr[n])
            elif sub == 0x6:
                def f(c): c.fr[n] = f32(c.fr[n] ** 0.5)
            elif sub == 0x8:
                def f(c): c.fr[n] = 0.0
            elif sub == 0x9:
                def f(c): c.fr[n] = 1.0
            elif sub == 0x0:
                def f(c): c.fr[n] = b2f(c.fpul)
            elif sub == 0x1:
                def f(c): c.fpul = f2b(c.fr[n])
            else: return bad
        else: return bad
        return f
    return bad
