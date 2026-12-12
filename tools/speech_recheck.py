# -*- coding: utf-8 -*-
r"""무선 음성 재확인 — speech_review.tsv 의 «다름(유사도<0.8)»·«의심» 줄을 medium.en(프롬프트 없음)·large-v3(빔 10)로 다시 받아
→ work/asr/speech_recheck.tsv (name, 모델, en, logprob)
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/speech_recheck.py"""
import os, sys, wave, re, difflib
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def norm(t): return re.sub(r"[^a-z0-9 ]", '', t.lower().replace("in'", 'ing')).split()
def targets():
    out = []
    for l in open(os.path.join(ROOT, 'work', 'asr', 'speech_review.tsv'), encoding='utf-8').read().splitlines()[1:]:
        r = l.split('\t')
        if r[2] == '의심' or (r[2] == '다름' and difflib.SequenceMatcher(None, norm(r[4]), norm(r[5])).ratio() < 0.8): out.append(r[0])
    return out
def main():
    names = targets(); print('대상', len(names), flush=True)
    fo = open(os.path.join(ROOT, 'work', 'asr', 'speech_recheck.tsv'), 'w', encoding='utf-8'); fo.write('name\t모델\ten\tlogprob\n')
    for mn, kw in (('medium.en', dict(beam_size=5)), ('large-v3', dict(beam_size=10))):
        m = WhisperModel(mn, device='cuda', compute_type='float16')
        for n in names:
            w = wave.open(os.path.join(ROOT, 'work', 'speech_wav', n + '.wav')); sr = w.getframerate()
            a = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
            a = np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)
            a = (a / (float(np.abs(a).max()) or 1) * 0.9).astype(np.float32)
            seg, _ = m.transcribe(a, language='en', vad_filter=False, condition_on_previous_text=False, **kw)
            seg = list(seg); t = ' '.join(s.text.strip() for s in seg if s.text.strip())
            fo.write('%s\t%s\t%s\t%.2f\n' % (n, mn, t.replace('\t', ' '), min((s.avg_logprob for s in seg), default=0))); fo.flush()
        del m
    print('끝', flush=True)
if __name__ == '__main__':
    main()
