# -*- coding: utf-8 -*-
"""함수 호출 그래프(bsr·jsr 리터럴) — 함수 끝 = 처음 만나는 rts 뒤 지연 슬롯(분기로 넘는 rts 는 따라감)"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import cedis
def func_extent(f, limit=6000):
    """직선 훑기: 분기 대상 중 가장 먼 것보다 뒤의 rts 를 끝으로"""
    far = f; a = f
    for _ in range(limit):
        hw = cedis.rd16(a); op = hw >> 12
        tgt = None
        if op in (0xA, 0xB) and op == 0xA:
            d = hw & 0xFFF; d = d - 0x1000 if d & 0x800 else d; tgt = a + 4 + 2 * d
        if hw >> 8 in (0x89, 0x8B, 0x8D, 0x8F):
            d = hw & 0xFF; d = d - 0x100 if d & 0x80 else d; tgt = a + 4 + 2 * d
        if tgt and tgt > far and tgt - f < 0x4000: far = tgt
        if hw == 0x000B and a >= far: return a + 4
        a += 2
    return a
def callees(f):
    e = func_extent(f); out = set(); a = f
    while a < e:
        hw = cedis.rd16(a)
        if hw >> 12 == 0xB:
            d = hw & 0xFFF; d = d - 0x1000 if d & 0x800 else d; out.add(a + 4 + 2 * d)
        if hw >> 12 == 0xD:
            la = (a & ~3) + 4 + (hw & 0xFF) * 4; v = cedis.rd32(la)
            n, va, vs, ra, rs = cedis.SECS[0]
            if va <= v < va + vs and cedis.rd16(v) in (0x2F86, 0x4F22, 0x2F96, 0x2FE6, 0x7FFC) or (va <= v < va + vs and any(cedis.rd16(a2) == 0x400B for a2 in (a + 2, a + 4, a + 6))):
                if va <= v < va + vs: out.add(v)
        a += 2
    return e, out
if __name__ == '__main__':
    roots = [int(x, 16) for x in sys.argv[1:]]; seen = {}; st = list(roots)
    while st:
        f = st.pop()
        if f in seen: continue
        e, cs = callees(f); seen[f] = (e, cs); st += list(cs)
    tot = 0
    for f in sorted(seen):
        e, cs = seen[f]; tot += (e - f) // 2
        print('%08x-%08x %5d명령  부름: %s' % (f, e, (e - f) // 2, ' '.join('%x' % c for c in sorted(cs))))
    print('함수', len(seen), '명령 합', tot)
