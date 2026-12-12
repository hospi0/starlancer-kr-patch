# -*- coding: utf-8 -*-
r"""자막 번역 합치기·검사 (2026-12-13) — 무선(data/ko_speech → work/tsv_speech KO) · 동영상(data/ko_movie, 원고 work/asr/movie_script.tsv)
검사: 원고와 번호 대조(누락·남는 번호) · 부호 뒤 공백 삭제(merge_ko 와 같은 표준 목록) · 한자 · 영문 그대로 남은 줄 · «-»(자막 없음) 수"""
import os, re, sys, glob
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from merge_ko import squeeze
def load(d):
    ko = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'data', d, '*.tsv'))):
        for l in open(p, encoding='utf-8').read().splitlines():
            if l.strip():
                k, _, v = l.partition('\t')
                if k in ko: print('⛔ 중복', k, p)
                ko[k] = v
    return ko
def check(name, ids, ko):
    err = 0
    miss = [i for i in ids if i not in ko]; extra = [i for i in ko if i not in set(ids)]
    if miss: print('⛔', name, '번역 없음', len(miss), miss[:10]); err += 1
    if extra: print('⛔', name, '원고에 없는 번호', extra[:10]); err += 1
    for i, v in ko.items():
        if re.search(r'[一-鿿]', v): print('⛔ 한자', i, v); err += 1
        if v != '-' and not re.search(r'[가-힣]', v) and not re.fullmatch(r'[\d.,! ]+', v): print('⚠ 한글 없음', i, v)
    print(name, '번역', len(ko), '자막 없음(-)', sum(1 for v in ko.values() if v == '-'))
    return err
def main():
    sp = load('ko_speech'); mv = load('ko_movie')
    sids = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tsv_speech', 'speech_*.tsv'))):
        sids += [l.split('\t')[0] for l in open(p, encoding='utf-8').read().splitlines()[1:]]
    mids = [l.split('\t')[0] for l in open(os.path.join(ROOT, 'work', 'asr', 'movie_script.tsv'), encoding='utf-8').read().splitlines()[1:]]
    err = check('무선', sids, sp) + check('동영상', mids, mv)
    if err: print('위반 — 쓰지 않음'); return 1
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tsv_speech', 'speech_*.tsv'))):
        L = open(p, encoding='utf-8').read().splitlines(); out = [L[0]]
        for l in L[1:]:
            c = l.split('\t'); c = c[:4] + [squeeze(sp[c[0]]) if sp[c[0]] != '-' else '-']; out.append('\t'.join(c))
        open(p, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    L = open(os.path.join(ROOT, 'work', 'asr', 'movie_script.tsv'), encoding='utf-8').read().splitlines()
    out = [L[0] + '\tKO'] if not L[0].endswith('KO') else [L[0]]
    for l in L[1:]:
        c = l.split('\t')[:5]; out.append('\t'.join(c + [squeeze(mv[c[0]])]))
    open(os.path.join(ROOT, 'work', 'asr', 'movie_script_ko.tsv'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    import collections
    syl = collections.Counter()
    for f in glob.glob(os.path.join(ROOT, 'work', 'tsv', '*.tsv')) + glob.glob(os.path.join(ROOT, 'work', 'tsv_speech', '*.tsv')) + [os.path.join(ROOT, 'work', 'asr', 'movie_script_ko.tsv')]:
        for l in open(f, encoding='utf-8').read().splitlines()[1:]:
            for ch in l.split('\t')[-1]:
                if '가' <= ch <= '힣': syl[ch] += 1
    print('합침 끝 · 전체 한글 음절', len(syl))
    return 0
if __name__ == '__main__':
    sys.exit(main())
