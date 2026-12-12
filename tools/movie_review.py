# -*- coding: utf-8 -*-
r"""동영상 받아쓰기(work/asr/movie.tsv) 검토표 — 원음 구간 기준, 겹치는 «목소리» 결과를 나란히 (2026-12-13).
환청 거름: «Thank you for watching» · «Transcribed by …» · 프롬프트 낱말 나열(짧은 진짜 대사·높은 무음확률은 거르지 않음)
→ work/asr/movie_review.tsv (id, name, start, end, 판정, 채택EN, 원음, 목소리, logprob)"""
import os, re, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HALLU = re.compile(r'thanks? (you )?for watching|transcribed by|translated by|subtitles by', re.I)
PROMPTY = re.compile(r'^(?:[A-Z][\w ]*, ){3,}')
def norm(t): return re.sub(r'[^a-z0-9 ]', '', t.lower()).split()

def main():
    R = collections.defaultdict(lambda: collections.defaultdict(list))
    for l in open(os.path.join(ROOT, 'work', 'asr', 'movie.tsv'), encoding='utf-8').read().splitlines()[1:]:
        n, src, s, e, t, lp, ns = l.split('\t')
        if t: R[n][src].append((float(s), float(e), t, float(lp), float(ns)))
    out = ['id\tname\tstart\tend\t판정\t채택EN\t원음\t목소리\tlogprob']; cnt = collections.Counter(); k = 0
    for n in sorted(R):
        for s, e, t, lp, ns in R[n]['원음']:
            v = ' '.join(x[2] for x in R[n]['목소리'] if x[0] < e - 0.2 and x[1] > s + 0.2)
            if HALLU.search(t) or PROMPTY.match(t): j = '환청'
            elif norm(t) == norm(v): j = '일치'
            elif norm(t) and ' '.join(norm(t)) in ' '.join(norm(v)): j = '포함'      # 목소리 쪽이 구간을 길게 묶은 것 → 원음 채택
            else: j = '다름'
            cnt[j] += 1; k += 1
            out.append('\t'.join(['M%04d' % k, n, '%.2f' % s, '%.2f' % e, j, t if j in ('일치', '포함') else '', t, v, '%.2f' % lp]))
    open(os.path.join(ROOT, 'work', 'asr', 'movie_review.tsv'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print(dict(cnt))

if __name__ == '__main__':
    main()
