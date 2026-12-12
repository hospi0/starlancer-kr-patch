# -*- coding: utf-8 -*-
r"""무선 음성(work/speech_wav/*.wav, 게임 원본이 목소리만 담은 파일) 받아쓰기 — 위스퍼 large-v3.
원음 그대로(demucs 분리 안 함: 배경음 없는 단독 음성 자원), 프롬프트 없음/있음 두 번 받아 비교용으로 남긴다.
→ work/asr/speech.tsv  (name, 길이초, 방식, 문장, 평균logprob, 무음확률)   이미 받은 이름·방식은 건너뜀(다시 돌리면 이어서)
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/asr_speech.py"""
import os, sys, glob, wave
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = ('StarLancer radio chatter. Alliance, Coalition, 45th Volunteers, Alpha Wing, Reliant, Yamato, Commander Enriquez, '
          'Captain Foster, Nicolai Petrov, Klaus Steiner, Black Guard, Ronin, Viper, Moose, Diceman, Bandit, Nanny, Berijev, Kurgen, '
          'Stalag, Krasnaya, Kronstadt, Varyag, Kiev, Pukov, Fort Baxter, Fort Sherman, Neptune, Triton, Titan, Jupiter, Ulysses.')

def main():
    od = os.path.join(ROOT, 'work', 'asr'); os.makedirs(od, exist_ok=True)
    out = os.path.join(od, 'speech.tsv'); done = set()
    if os.path.exists(out):
        for l in open(out, encoding='utf-8').read().splitlines()[1:]:
            p = l.split('\t'); done.add((p[0], p[2]))
    else:
        open(out, 'w', encoding='utf-8').write('name\tsec\tmode\ten\tlogprob\tnospeech\n')
    fo = open(out, 'a', encoding='utf-8')
    m = WhisperModel('large-v3', device='cuda', compute_type='float16')
    files = sorted(glob.glob(os.path.join(ROOT, 'work', 'speech_wav', '*.wav')))
    for k, p in enumerate(files):
        n = os.path.basename(p)[:-4]
        w = wave.open(p); sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
        a16 = np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)
        for mode, pr in (('그냥', None), ('프롬프트', PROMPT)):
            if (n, mode) in done: continue
            seg, _ = m.transcribe(a16, language='en', beam_size=5, vad_filter=False,
                                  condition_on_previous_text=False, initial_prompt=pr)
            seg = list(seg)
            t = ' '.join(s.text.strip() for s in seg if s.text.strip())
            lp = min((s.avg_logprob for s in seg), default=0.0); ns = max((s.no_speech_prob for s in seg), default=1.0)
            fo.write('%s\t%.2f\t%s\t%s\t%.2f\t%.2f\n' % (n, len(a) / sr, mode, t.replace('\t', ' '), lp, ns)); fo.flush()
        if k % 100 == 0: print(k, n, flush=True)
    print('끝', len(files), flush=True)

if __name__ == '__main__':
    main()
