# -*- coding: utf-8 -*-
r"""무선 자막 번역표 — work/asr/speech_script.tsv 의 고유 문장(«-»·빈칸 제외)을 번호 붙여 18 KB 단위로 (2026-12-13)
정렬: 임무 대사(MS 번호 순 → 이름 순) 먼저, 그다음 일반 무선(이름 접두 순). 같은 문장은 한 번만, 쓰인 음성 이름을 모두 적는다.
→ work/text/speech_master.json · work/tsv_speech/speech_NNN.tsv (번호·음성이름·초·EN·KO)  ★KO 가 든 표가 있으면 다시 만들지 않음"""
import os, re, sys, json, glob, collections
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPLIT = 18 * 1024
def key(n):
    m = re.match(r'(?i)ms(\d+)_?(.*)', n)
    if m: return (0, int(m.group(1)), m.group(2).lower())
    return (1, 0, n.lower())
def main():
    rows = [l.split('\t') for l in open(os.path.join(ROOT, 'work', 'asr', 'speech_script.tsv'), encoding='utf-8').read().splitlines()[1:]]
    rows = [r for r in rows if r[2].strip() and r[2] != '-']
    rows.sort(key=lambda r: key(r[0]))
    ents = collections.OrderedDict()
    for n, sec, en, why in rows:
        k = en.strip()
        if k not in ents: ents[k] = dict(id='S%04d' % (len(ents) + 1), en=k, names=[], sec=float(sec))
        ents[k]['names'].append(n)
    td = os.path.join(ROOT, 'work', 'tsv_speech'); os.makedirs(td, exist_ok=True)
    for p in glob.glob(os.path.join(td, 'speech_*.tsv')):
        for l in open(p, encoding='utf-8').read().splitlines()[1:]:
            c = l.split('\t')
            if len(c) > 4 and c[4].strip(): print('⛔ KO 가 든 표가 있어 다시 만들지 않음', p); return
    for p in glob.glob(os.path.join(td, 'speech_*.tsv')): os.remove(p)
    json.dump(list(ents.values()), open(os.path.join(ROOT, 'work', 'text', 'speech_master.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    head = '번호\t음성이름\t초\tEN\tKO\n'; cur = head; k = 1
    def flush():
        nonlocal cur, k
        open(os.path.join(td, 'speech_%03d.tsv' % k), 'w', encoding='utf-8').write(cur); k += 1; cur = head
    for e in ents.values():
        nm = e['names'][0] + (' 외%d' % (len(e['names']) - 1) if len(e['names']) > 1 else '')
        line = '%s\t%s\t%.1f\t%s\t\n' % (e['id'], nm, e['sec'], e['en'])
        if len((cur + line).encode('utf-8')) > SPLIT: flush()
        cur += line
    if cur != head: flush()
    print('고유 문장', len(ents), '파일', k - 1)
if __name__ == '__main__':
    main()
