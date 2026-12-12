# -*- coding: utf-8 -*-
r"""무선 음성 원고 확정 (2026-12-13)
입력: work/asr/speech_review.tsv(그냥·프롬프트) + work/asr/speech_recheck.tsv(medium.en·large-v3 빔10) + data/speech_fix.tsv(사람 판정, 있으면 우선)
규칙: 일치 → 그대로 / 표준 문구집(일치 문장)과 유사도≥0.75 면 그 문구로 / 다름(유사도≥0.8) → 프롬프트 쪽 / 재확인 대상 → 후보 4개 다수결(유사도≥0.8 끼리 묶어 2표 이상) / 못 정하면 «보류»
      비명·외침(전부 짧은 외침 낱말·대문자 외침뿐) → 자막 없음(«-»)
→ work/asr/speech_script.tsv (name, sec, EN, 근거)   보류 목록 출력"""
import os, re, sys, difflib, collections
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def norm(t): return re.sub(r"[^a-z0-9 ]", '', t.lower().replace("in'", 'ing')).split()
def sim(a, b): return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()
NORM = [(r'Nicholai', 'Nicolai'), (r'Kuloff|Kulof\b', 'Kulov'), (r'Ramesses|Ramses', 'Ramases'), (r'Stiener', 'Steiner')]
EXCL = re.compile(r"^(?:\W*(?:a+h+|a+r+g+h*|n+o+|u+g+h+|o+h+|w+h?o+a*h*|y+e+a+h+|ha+|hah+a*|gah|argh|aaa+h*|hey|whoa|ow+|uh+|huh)\W*)+$", re.I)
def nm(t):
    for a, b in NORM: t = re.sub(a, b, t)
    return t

def main():
    rev = [l.split('\t') for l in open(os.path.join(ROOT, 'work', 'asr', 'speech_review.tsv'), encoding='utf-8').read().splitlines()[1:]]
    rc = collections.defaultdict(dict)
    p = os.path.join(ROOT, 'work', 'asr', 'speech_recheck.tsv')
    for l in open(p, encoding='utf-8').read().splitlines()[1:]:
        n, m, t, lp = l.split('\t'); rc[n][m] = t
    fix = {}
    fp = os.path.join(ROOT, 'data', 'speech_fix.tsv')
    if os.path.exists(fp):
        for l in open(fp, encoding='utf-8').read().splitlines()[1:]:
            c = l.split('\t'); fix[c[0]] = c[1]
    book = {}
    for r in rev:
        if r[2] == '일치' and len(norm(r[4])) >= 2: book.setdefault(' '.join(norm(r[4])), r[4])
    BOOK = list(book.values())
    def snap(cands):
        best = (0, None)
        for c in cands:
            if not c.strip(): continue
            for t in BOOK:
                v = sim(c, t)
                if v > best[0]: best = (v, t)
        return best
    out = ['name\tsec\tEN\t근거']; hold = []; cnt = collections.Counter()
    for r in rev:
        n, sec, j, pick, a, b = r[:6]
        if n in fix: en, why = fix[n], '사람'
        elif j == '일치': en, why = a, '일치'
        elif j == '다름' and n not in rc: en, why = b, '유사(프롬프트)'
        else:
            cands = [a, b, rc[n].get('medium.en', ''), rc[n].get('large-v3', '')]
            cands = [c for c in cands if c.strip()]
            best = None
            for c in cands:
                votes = sum(1 for d in cands if sim(c, d) >= 0.8)
                if votes >= 2 and (best is None or votes > best[0]): best = (votes, c)
            if best: en, why = best[1], '다수결%d' % best[0]
            else: en, why = '', '보류'
        if why != '사람' and why != '일치':
            v, t = snap([a, b, rc[n].get('medium.en', ''), rc[n].get('large-v3', '')])
            if v >= 0.75 and norm(t) != norm(en): en, why = t, '표준문구'
        if en and EXCL.match(en.strip()): en, why = '-', '외침(자막 없음)'
        if why == '보류': hold.append((n, sec, a, b, rc[n].get('medium.en', ''), rc[n].get('large-v3', '')))
        cnt[why.rstrip('0123456789')] += 1
        out.append('\t'.join([n, sec, nm(en), why]))
    open(os.path.join(ROOT, 'work', 'asr', 'speech_script.tsv'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print(dict(cnt))
    for h in hold: print('보류', *h, sep='\t')

if __name__ == '__main__':
    main()
