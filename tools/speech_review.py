# -*- coding: utf-8 -*-
r"""무선 받아쓰기(work/asr/speech.tsv) 정리 — 이름별로 «그냥»·«프롬프트» 두 결과 비교 (2026-12-13).
판정: 일치(정규화 후 같음) / 다름(사람이 고를 것) / 의심(비명·외침·환청 후보: 짧은 소리·무음확률↑·logprob↓·대문자 외침·AH 반복)
→ work/asr/speech_review.tsv (name, sec, 판정, 채택EN, 그냥, 프롬프트, logprob, nospeech)"""
import os, re, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def norm(t): return re.sub(r'[^a-z0-9 ]', '', t.lower()).split()
SCREAM = re.compile(r'\b(a+h+|a+r+g+h*|n+o{2,}|u+g+h+|o+h+|w+o+a+h+)\b', re.I)

def judge(sec, a, b, lp, ns):
    if not a and not b: return '의심'
    letters = re.sub(r'[^A-Za-z]', '', a)
    if ns > 0.6 or lp < -1.0: return '의심'
    if SCREAM.search(a) and len(norm(a)) <= 6: return '의심'
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.7 and len(norm(a)) <= 5: return '의심'
    return '일치' if norm(a) == norm(b) else '다름'

def main():
    rows = collections.defaultdict(dict)
    for l in open(os.path.join(ROOT, 'work', 'asr', 'speech.tsv'), encoding='utf-8').read().splitlines()[1:]:
        p = l.split('\t')
        if len(p) < 6: continue
        rows[p[0]][p[2]] = (float(p[1]), p[3], float(p[4]), float(p[5]))
    out = ['name\tsec\t판정\t채택EN\t그냥\t프롬프트\tlogprob\tnospeech']
    cnt = collections.Counter()
    for n in sorted(rows):
        r = rows[n]
        if '그냥' not in r or '프롬프트' not in r: continue
        sec, a, lp, ns = r['그냥']; _, b, lp2, ns2 = r['프롬프트']
        j = judge(sec, a, b, min(lp, lp2), min(ns, ns2)); cnt[j] += 1
        pick = a if j == '일치' else ''
        out.append('\t'.join([n, '%.2f' % sec, j, pick, a, b, '%.2f' % min(lp, lp2), '%.2f' % min(ns, ns2)]))
    open(os.path.join(ROOT, 'work', 'asr', 'speech_review.tsv'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print(dict(cnt), '합', sum(cnt.values()))

if __name__ == '__main__':
    main()
