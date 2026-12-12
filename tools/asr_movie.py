# -*- coding: utf-8 -*-
r"""동영상(SFD) 받아쓰기 — 원음(work/movie_wav)·분리 목소리(work/vocals/*.npy) 두 가지를 위스퍼 large-v3 로, 구간 시각 포함.
→ work/asr/movie.tsv (name, src, start, end, en, logprob, nospeech)  이미 한 (이름, 소스)는 건너뜀
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/asr_movie.py"""
import os, sys, glob, wave
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = ('StarLancer. Alliance, Coalition, 45th Volunteers, Alpha Wing, Reliant, Yamato, Commander Enriquez, Captain Foster, '
          'Nicolai Petrov, Ivan Petrov, Klaus Steiner, Black Guard, Ronin, Vampires, Viper, McGann, Neptune, Triton, Titan, Jupiter.')

def wav16(n):
    w = wave.open(os.path.join(ROOT, 'work', 'movie_wav', n + '.wav')); sr = w.getframerate(); ch = w.getnchannels()
    a = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
    if ch > 1: a = a.reshape(-1, ch).mean(1)
    return np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)

def main():
    out = os.path.join(ROOT, 'work', 'asr', 'movie.tsv'); done = set()
    if os.path.exists(out):
        done = {tuple(l.split('\t')[:2]) for l in open(out, encoding='utf-8').read().splitlines()[1:]}
    else:
        open(out, 'w', encoding='utf-8').write('name\tsrc\tstart\tend\ten\tlogprob\tnospeech\n')
    fo = open(out, 'a', encoding='utf-8')
    m = WhisperModel('large-v3', device='cuda', compute_type='float16')
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'movie_wav', '*.wav'))):
        n = os.path.basename(p)[:-4]
        srcs = [('원음', lambda: wav16(n))]
        vp = os.path.join(ROOT, 'work', 'vocals', n + '.npy')
        if os.path.exists(vp): srcs.append(('목소리', lambda: np.load(vp)))
        for src, get in srcs:
            if (n, src) in done: continue
            a = get()
            if len(a) < 8000 or float(np.abs(a).max()) < 1e-3:
                fo.write('%s\t%s\t0\t0\t\t0\t1\n' % (n, src)); fo.flush(); continue
            seg, _ = m.transcribe(a, language='en', beam_size=5, vad_filter=False,
                                  condition_on_previous_text=False, initial_prompt=PROMPT)
            for s in seg:
                t = s.text.strip().replace('\t', ' ')
                if t: fo.write('%s\t%s\t%.2f\t%.2f\t%s\t%.2f\t%.2f\n' % (n, src, s.start, s.end, t, s.avg_logprob, s.no_speech_prob))
            fo.flush()
        print(n, flush=True)
    print('끝', flush=True)

if __name__ == '__main__':
    main()
