# -*- coding: utf-8 -*-
r"""동영상 낱말 시각 받아쓰기 (2026-12-13) — 분리 목소리(work/vocals/*.npy) 를 위스퍼 large-v3 word_timestamps 로.
자막 원고(work/asr/movie_script.tsv)에 줄이 있는 영상만. → work/asr/movie_words.tsv (name, start, end, word)
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/movie_words.py"""
import os, sys
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from asr_movie import PROMPT, wav16

def main():
    names = sorted({l.split('\t')[1] for l in open(os.path.join(ROOT, 'work', 'asr', 'movie_script.tsv'), encoding='utf-8').read().splitlines()[1:]})
    out = os.path.join(ROOT, 'work', 'asr', 'movie_words.tsv'); done = set()
    if os.path.exists(out): done = {l.split('\t')[0] for l in open(out, encoding='utf-8').read().splitlines()}
    fo = open(out, 'a', encoding='utf-8')
    m = WhisperModel('large-v3', device='cuda', compute_type='float16')
    for n in names:
        if n in done: continue
        vp = os.path.join(ROOT, 'work', 'vocals', n + '.npy')
        a = np.load(vp).astype(np.float32) if os.path.exists(vp) else wav16(n)
        segs, _ = m.transcribe(a, language='en', initial_prompt=PROMPT, word_timestamps=True, beam_size=5, vad_filter=False)
        k = 0
        for s in segs:
            for w in s.words or []:
                fo.write('%s\t%.2f\t%.2f\t%s\n' % (n, w.start, w.end, w.word.strip())); k += 1
        fo.flush(); print(n, k, flush=True)

if __name__ == '__main__':
    main()
