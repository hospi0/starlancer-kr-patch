# -*- coding: utf-8 -*-
r"""StarLancer (USA) GD-ROM 빌드 (2026-12-13, 쉔무 II discbuild 의 섹터·검사부호 방식).

파일은 전부 Track 5. Track 3 은 앞(LBA 45000~45022 IP·PVD·디렉터리)과 끝(176659~177004, 손대지 않음)만 차 있다.
배치 규칙(★원본만으로 정함, 빌드마다 같은 LBA):
  · 바뀐 파일이 원래 섹터 수 이하 → 제자리(남는 섹터 0)
  · 커지는 파일 → Track 3 고정 자리 SLOT(시작 LBA, 섹터 한도). 한도 넘으면 빌드 실패
디렉터리 기록(양 엔디안 LBA·크기) 갱신, 쓴 섹터는 헤더 MSF·모드1·EDC/ECC 새로 → 끝에 바뀐 파일 전부 되읽기 검산.
바꾼 파일 = work/build/<디스크 이름>(GAME.EXE·GTEXT.DAT·ITEXT.DAT·DREAMCACHEHW.DAT … · 동영상은 work/build/movie/*.SFD)

  python tools/discbuild.py                → 배치 계획만(쓰기 없음)
  python tools/discbuild.py --write OUTDIR → OUTDIR 에 Track 3·5 사본을 만들어 고쳐 쓴다(나머지 트랙·cue 도 복사) ★하스피 허락 후
"""
import os, sys, struct, shutil, argparse, hashlib, importlib.util, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from gdi import Disc, disc_dir, SEC, USER
_sp = importlib.util.spec_from_file_location('cdmode1', r'C:\claude\project\anearth-kr-patch\tools\cdmode1.py')
cdmode1 = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(cdmode1)
SYNC = b'\x00' + b'\xff' * 10 + b'\x00'
PVD_LBA = 45016
SLOT = {'/GAME.EXE': (46000, 2048), '/DREAMCACHEHW.DAT': (48100, 8192)}     # (시작 LBA, 섹터 한도) — Track 3 빈 곳(45023~176658)
T3_FREE = (45023, 176659)
def bcd(n): return (n // 10) << 4 | n % 10
def sector(lba, data):
    f = lba + 150
    s = bytearray(SYNC + bytes([bcd(f // 4500), bcd(f // 75 % 60), bcd(f % 75), 1]) + data.ljust(USER, b'\0') + bytes(SEC - 16 - USER))
    return bytes(cdmode1.fix(s))
sec = lambda n: (n + USER - 1) // USER


def dir_records(D):
    """파일마다 (디렉터리 기록이 든 LBA, 섹터 안 위치, 원래 LBA, 크기)"""
    pvd = D.read(PVD_LBA, USER)
    out = {}
    def rec(lba, size, path):
        n = sec(size)
        for k in range(n):
            data = D.read(lba + k, USER); i = 0
            while i < USER:
                ln = data[i]
                if ln == 0: break
                r = data[i:i + ln]; ext = struct.unpack_from('<I', r, 2)[0]; dl = struct.unpack_from('<I', r, 10)[0]
                fl = r[25]; nl = r[32]; nm = r[33:33 + nl]
                if not (nl == 1 and nm in (b'\0', b'\1')):
                    full = path + '/' + nm.decode('ascii').split(';')[0]
                    if fl & 2: rec(ext, dl, full)
                    else: out[full] = (lba + k, i, ext, dl)
                i += ln
    rec(struct.unpack_from('<I', pvd, 158)[0], struct.unpack_from('<I', pvd, 166)[0], '')
    return out


def changed_files():
    m = {}
    for nm in ['GAME.EXE', 'GTEXT.DAT', 'ITEXT.DAT', 'DREAMCACHEHW.DAT']:
        p = os.path.join(ROOT, 'work', 'build', nm)
        if os.path.exists(p): m['/' + nm] = p
    for p in glob.glob(os.path.join(ROOT, 'work', 'build', 'movie', '*.SFD')):
        m['/' + os.path.basename(p).upper()] = p
    return m


def plan(D, recs, ch):
    used = {}
    for full, (dl, do, lba, size) in recs.items(): used[full] = (lba, sec(size))
    out = []
    for full, p in sorted(ch.items()):
        assert full in recs, ('디스크에 없는 파일', full)
        dlba, doff, lba, size = recs[full]; n = os.path.getsize(p)
        if sec(n) <= sec(size): out.append((full, p, lba, n, '제자리'))
        else:
            assert full in SLOT, ('커졌는데 자리 없음', full, size, n)
            s, lim = SLOT[full]; assert sec(n) <= lim, ('자리 한도 넘침', full, sec(n), lim)
            assert T3_FREE[0] <= s and s + lim <= T3_FREE[1]
            out.append((full, p, s, n, 'Track3 %d' % s))
    # 겹침 검사(Track 3 자리끼리)
    sl = sorted(SLOT.values())
    for a, b in zip(sl, sl[1:]): assert a[0] + a[1] <= b[0]
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--write'); a = ap.parse_args()
    D = Disc(1); recs = dir_records(D); ch = changed_files(); pl = plan(D, recs, ch)
    for full, p, lba, n, how in pl:
        print('%-22s %9d B → LBA %7d (%s, 원래 %d B @ %d)' % (full, n, lba, how, recs[full][3], recs[full][2]))
    if not a.write: print('(계획만 — --write OUTDIR 로 쓰기)'); return
    out = a.write; os.makedirs(out, exist_ok=True)
    src = disc_dir(1)
    for p in glob.glob(os.path.join(src, '*.bin')) + glob.glob(os.path.join(src, '*.cue')):
        dst = os.path.join(out, os.path.basename(p))
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(p) or True:
            print('복사', os.path.basename(p)); shutil.copyfile(p, dst)
    tracks = {t.num: t for t in D.tracks}
    fh = {n: open(os.path.join(out, os.path.basename(t.path)), 'r+b') for n, t in tracks.items()}
    def wsec(lba, data):
        t = D.track_of(lba); f = fh[t.num]; f.seek((lba - t.start_lba + t.skip) * SEC); f.write(sector(lba, data))
    def rsec(lba):
        t = D.track_of(lba); f = fh[t.num]; f.seek((lba - t.start_lba + t.skip) * SEC); return f.read(SEC)[16:16 + USER]
    for full, p, lba, n, how in pl:
        data = open(p, 'rb').read(); dlba, doff, olba, osize = recs[full]
        span = max(sec(n), sec(osize)) if lba == olba else sec(n)
        for k in range(span): wsec(lba + k, data[k * USER:(k + 1) * USER])
        if lba != olba:                                         # 옛 자리 0 으로
            for k in range(sec(osize)): wsec(olba + k, b'')
        d = bytearray(rsec(dlba))
        struct.pack_into('<I', d, doff + 2, lba); struct.pack_into('>I', d, doff + 6, lba)
        struct.pack_into('<I', d, doff + 10, n); struct.pack_into('>I', d, doff + 14, n)
        wsec(dlba, bytes(d))
    for f in fh.values(): f.flush()
    # 되읽기 검산
    for f in fh.values(): f.close()
    class T: pass
    import gdi
    old = gdi.disc_dir; gdi.disc_dir = lambda n=1: out
    D2 = Disc(1); gdi.disc_dir = old
    r2 = dir_records(D2)
    for full, p, lba, n, how in pl:
        dl, do, l2, s2 = r2[full]; assert (l2, s2) == (lba, n), (full, l2, s2)
        assert D2.read(l2, s2) == open(p, 'rb').read(), ('되읽기 다름', full)
    for full, (dl, do, l, s) in recs.items():
        if full not in ch: assert r2[full][2:] == (l, s)
    print('되읽기 검산 OK —', len(pl), '파일')
    for p in sorted(glob.glob(os.path.join(out, '*Track*.bin'))):
        h = hashlib.md5(open(p, 'rb').read()).hexdigest(); print(os.path.basename(p), h)


if __name__ == '__main__':
    main()
