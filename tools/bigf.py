# -*- coding: utf-8 -*-
"""StarLancer HOG(=EA BIGF) 묶음 판독 — 머리 'BIGF' + u32 묶음크기(LE) + u32 개수(BE) + u32 머리끝(BE),
항목 = u32 오프셋(BE) + u32 크기(BE) + 이름\\0. 읽기 전용(2026-12-12)."""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gdi import Disc
HOGS = {}
def _filelist():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work', 'filelist.txt')
    for l in open(p, encoding='utf8'):
        n = l.split()[0].lstrip('/'); lba = int(l.split('lba=')[1].split()[0]); sz = int(l.split('size=')[1].split()[0])
        HOGS[n] = (lba, sz)
def entries(head):
    n = struct.unpack_from('>I', head, 8)[0]; p = 16; out = []
    for _ in range(n):
        if p + 8 >= len(head) or head[p + 8] in (0, 0xCD): break   # MSSPEECH·PILOTS 개수 = 실제+1, 끝 항목은 0xCD 채움
        off, sz = struct.unpack_from('>II', head, p); p += 8
        e = head.index(b'\0', p); out.append((head[p:e].decode('latin1'), off, sz)); p = e + 1
    return out
def open_hog(name, D=None):
    if not HOGS: _filelist()
    D = D or Disc(); lba, size = HOGS[name]
    h = D.read(lba, 16); hend = struct.unpack_from('>I', h, 12)[0]
    head = D.read(lba, hend)
    def read(off, sz):
        s0 = lba + off // 2048; skip = off % 2048
        return D.read(s0, skip + sz)[skip:]
    return entries(head), read
if __name__ == '__main__':
    ents, _ = open_hog(sys.argv[1])
    for n, o, s in ents: print('%-40s %10d %9d' % (n, o, s))
