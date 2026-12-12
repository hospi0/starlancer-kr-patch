# -*- coding: utf-8 -*-
r"""흐린 동영상 구간 재확인 — 지정 id 구간을 앞뒤 0.6초 여유로 잘라, 원음·목소리 × 프롬프트 없음/있음 × large-v3/medium.en
→ work/asr/movie_recheck.tsv (id, name, start, end, 모델, 소스, 프롬프트, en)
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/movie_recheck.py M0105 M0113 …"""
import os, sys, wave
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = ('StarLancer. Alliance, Coalition, Reliant, Captain Foster, Admiral Kulov, Nicolai Petrov, Kiev, Yevstafiy, Victorious, '
          'torpedo, salvo, Commander, Enriquez, Delta-9, Recruits.')
def wav16(n):
    w = wave.open(os.path.join(ROOT, 'work', 'movie_wav', n + '.wav')); sr = w.getframerate(); ch = w.getnchannels()
    a = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
    if ch > 1: a = a.reshape(-1, ch).mean(1)
    return np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)
def main():
    rows = {l.split('\t')[0]: l.split('\t') for l in open(os.path.join(ROOT, 'work', 'asr', 'movie_review.tsv'), encoding='utf-8').read().splitlines()[1:]}
    models = [('large-v3', WhisperModel('large-v3', device='cuda', compute_type='float16')),
              ('medium.en', WhisperModel('medium.en', device='cuda', compute_type='float16'))]
    fo = open(os.path.join(ROOT, 'work', 'asr', 'movie_recheck.tsv'), 'w', encoding='utf-8')
    fo.write('id\tname\tstart\tend\t모델\t소스\t프롬프트\ten\n'); cache = {}
    for i in sys.argv[1:]:
        r = rows[i]; n, s, e = r[1], float(r[2]), float(r[3])
        if n not in cache:
            vp = os.path.join(ROOT, 'work', 'vocals', n + '.npy')
            cache[n] = (('원음', wav16(n)), ('목소리', np.load(vp) if os.path.exists(vp) else None))
        for mn, m in models:
            for src, a in cache[n]:
                if a is None: continue
                x = a[max(0, int((s - 0.6) * 16000)):int((e + 0.6) * 16000)]
                x = (x / (float(np.abs(x).max()) or 1) * 0.9).astype(np.float32)
                for pn, pr in (('없음', None), ('있음', PROMPT)):
                    seg, _ = m.transcribe(x, language='en', beam_size=5, vad_filter=False, condition_on_previous_text=False, initial_prompt=pr)
                    t = ' '.join(q.text.strip() for q in seg if q.text.strip())
                    fo.write('\t'.join([i, n, '%.2f' % s, '%.2f' % e, mn, src, pn, t]) + '\n'); fo.flush()
        print(i, flush=True)
if __name__ == '__main__':
    main()
