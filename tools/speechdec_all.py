# -*- coding: utf-8 -*-
"""MSSPEECH.HOG 4,368개 전부 해독 → work/speech_wav/*.wav (이미 있으면 건너뜀). 병렬 16."""
import sys, os, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OD = os.path.join(ROOT, 'work', 'speech_wav')
def job(a):
    name, raw = a
    import speechdec
    p = os.path.join(OD, name + '.wav')
    try:
        s, _ = speechdec.decode(raw); speechdec.write_wav(p + '.tmp', s); os.replace(p + '.tmp', p)
        return name, len(s), ''
    except Exception as e:
        return name, 0, repr(e)
if __name__ == '__main__':
    import bigf
    os.makedirs(OD, exist_ok=True)
    ents, rd = bigf.open_hog('MSSPEECH.HOG')
    todo = [(n, rd(o, s)) for n, o, s in ents if not os.path.exists(os.path.join(OD, n + '.wav'))]
    print('할 것', len(todo), flush=True)
    bad = []
    with mp.Pool(16) as pool:
        for k, (n, ln, err) in enumerate(pool.imap_unordered(job, todo, chunksize=4)):
            if err: bad.append((n, err)); print('오류', n, err, flush=True)
            if k % 200 == 0: print(k, n, flush=True)
    print('끝 오류', len(bad), flush=True)
