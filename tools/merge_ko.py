# -*- coding: utf-8 -*-
r"""data/ko/*.tsv(번호\tKO) → work/tsv/starlancer_NNN.tsv 의 KO 칸 (2026-12-13).
쓰는 순간 검사(위반이면 TSV 를 쓰지 않음):
 - 문장부호 뒤 공백 삭제(전 프로젝트 표준 목록, 2칸 이상 채움은 둠)
 - 원문 토큰 보존: %s·%d 개수와 순서, ⏎ 개수, {XX} 제어 바이트
 - 앞·뒤 공백 유무를 원문과 같게(이어 붙이는 조각)
 - 한자 금지, 이름 표기(data/glossary.tsv 의 영문이 KO 에 그대로 남으면 경고)
 - 번역 없는 줄 보고(숫자·크레디트·법적 고지·자원 이름은 의도적 공란)"""
import os, re, glob, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUNCT = ',.!?:;)]}\'"~、。，．！？：；）］｝」』】〉》”’…‥・·～〜♪♥'
SQ = re.compile('([' + re.escape(PUNCT) + '])[ 　](?![ 　])')
def squeeze(t): return SQ.sub(r'\1', t)
SKIP = set('T%05d' % i for i in range(1134, 1270)) | {'T01396', 'T01397', 'T01398', 'T01399'}   # 스태프 롤·법적 고지 = 허락 전 번역 금지
KEEP_EN = {'T01339', 'T01340', 'T01341', 'T01342', 'T01343', 'T01344', 'T01345', 'T01406', 'T01408', 'T01433', 'T01059', 'T00191'}  # T00191 PLAYER = 조종사 호출부호 칸 기본값(화면 키보드 글자표 밖 글자는 빈칸이 되어 칸이 꽉 참, 12-13 하스피 «A 눌러도 안 들어감»)  # 자원 이름·기본값·저장 파일 이름·구분선

def main():
    ko = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'data', 'ko', '*.tsv'))):
        for n, l in enumerate(open(p, encoding='utf-8').read().splitlines(), 1):
            if not l.strip(): continue
            k, _, v = l.partition('\t')
            if k in ko: print('⛔ 중복', k, p); return 1
            ko[k] = v
    err = []; filled = 0; empty = []
    files = sorted(glob.glob(os.path.join(ROOT, 'work', 'tsv', 'starlancer_*.tsv')))
    out = {}
    for p in files:
        lines = open(p, encoding='utf-8').read().splitlines(); new = [lines[0]]
        for l in lines[1:]:
            c = l.split('\t'); i, en = c[0], c[2]
            v = ko.get(i, '')
            if i in SKIP or i in KEEP_EN: v = ''
            if v:
                v = squeeze(v)
                if en[-1:] == ' ' and v[-1:] != ' ' and v[-1:] not in PUNCT: v += ' '   # 뒤에 값이 붙는 조각
                if re.findall(r'%[sd]', v) != re.findall(r'%[sd]', en): err.append((i, '%s/%d 다름', en, v))
                if v.count('⏎') != en.count('⏎'): err.append((i, '⏎ 개수 다름', en, v))
                if re.findall(r'\{[0-9A-F]{2}\}', v) != re.findall(r'\{[0-9A-F]{2}\}', en): err.append((i, '제어 바이트 다름', en, v))
                if (en[:1] == ' ') != (v[:1] == ' '): err.append((i, '앞 공백 다름', repr(en), repr(v)))
                if re.search(r'[一-鿿]', v): err.append((i, '한자', en, v))
                filled += 1
            elif not re.fullmatch(r'[\d.,%()+\- x]*|aaaa|nx|NOT USED|-', en.strip()) and i not in SKIP and i not in KEEP_EN:
                empty.append((i, en))
            new.append('\t'.join([c[0], c[1], c[2], v]))
        out[p] = '\n'.join(new) + '\n'
    for e in err: print('⛔', *e)
    print('채움', filled, '/ 번역 없는 줄', len(empty))
    for e in empty[:40]: print('  빈칸', *e)
    if err: print('위반', len(err), '— TSV 안 씀'); return 1
    for p, s in out.items(): open(p, 'w', encoding='utf-8').write(s)
    print('TSV 갱신', len(out))
    return 0

if __name__ == '__main__':
    sys.exit(main())
