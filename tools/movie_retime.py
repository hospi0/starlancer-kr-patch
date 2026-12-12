# -*- coding: utf-8 -*-
r"""동영상 자막 시각 맞추기 (2026-12-13)
원고 work/asr/movie_script_ko.tsv(구간 시각 — 앞 무음까지 묶여 첫 줄이 0초에 시작하는 등 거침)를
낱말 시각 work/asr/movie_words.tsv 에 맞춘다:
  · 영상마다 원고 낱말 열 ↔ 받아쓰기 낱말 열을 difflib 로 맞대어, 줄마다 시작 = 첫 맞은 낱말 시작, 끝 = 마지막 맞은 낱말 끝
  · 영어·한국어 문장 수가 같으면 문장마다 따로 시각(긴 문단을 문장 단위 자막으로)
  · 맞은 낱말이 없으면 원래 구간 시각(앞뒤 줄 사이로 자름)
  · 끝 = 말 끝 + 0.4초(다음 자막 시작 0.05초 전까지), 최소 1.2초
→ work/asr/movie_cues.tsv (id, name, start, end, KO, 방법) · 보고 = 방법별 줄 수
  python tools/movie_retime.py"""
import os, re, csv, difflib, collections, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')
norm = lambda w: re.sub(r'[^a-z0-9]', '', w.lower())


def sent_en(t): return [s for s in re.split(r'(?<=[.!?])\s+', t.strip()) if s]
def sent_ko(t): return [s for s in re.split(r'(?<=[.!?…])(?=[^.!?…\s"”’»)])', t.strip()) if s]


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, 'work', 'asr', 'movie_script_ko.tsv'), encoding='utf-8'), delimiter='\t'))
    words = collections.defaultdict(list)
    for l in open(os.path.join(ROOT, 'work', 'asr', 'movie_words.tsv'), encoding='utf-8').read().splitlines():
        n, a, b, w = l.split('\t');
        if norm(w): words[n].append((float(a), float(b), norm(w)))
    out = []; how = collections.Counter()
    for name in dict.fromkeys(r['name'] for r in rows):
        R = [r for r in rows if r['name'] == name]; W = words.get(name, [])
        # 단위 = 줄 또는 문장(영·한 문장 수 같을 때)
        units = []
        for r in R:
            ko = r['KO'].strip()
            if ko == '-' or not ko: continue
            se, sk = sent_en(r['EN']), sent_ko(ko)
            if len(se) > 1 and len(se) == len(sk):
                for e, k in zip(se, sk): units.append(dict(id=r['id'], en=e, ko=k, s0=float(r['start']), e0=float(r['end']), split=True))
            else: units.append(dict(id=r['id'], en=r['EN'], ko=ko, s0=float(r['start']), e0=float(r['end']), split=False))
        A = []; owner = []
        for i, u in enumerate(units):
            for w in u['en'].split():
                if norm(w): A.append(norm(w)); owner.append(i)
        B = [w[2] for w in W]
        m = difflib.SequenceMatcher(None, A, B, autojunk=False)
        hit = collections.defaultdict(list)
        for a, b, n in m.get_matching_blocks():
            for k in range(n): hit[owner[a + k]].append(b + k)
        for i, u in enumerate(units):
            h = hit.get(i, [])
            nw = sum(1 for w in u['en'].split() if norm(w))
            if h and len(h) >= max(1, nw // 3):
                u['s'] = W[min(h)][0]; u['e'] = W[max(h)][1]; u['how'] = '낱말' + ('·문장' if u['split'] else '')
            else:
                u['s'] = u['s0']; u['e'] = u['e0']; u['how'] = '구간'
        # 순서·겹침 정리
        for i, u in enumerate(units):
            if i and u['s'] < units[i - 1]['s']: u['s'] = units[i - 1]['s'] + 0.05
        for i, u in enumerate(units):
            nxt = units[i + 1]['s'] if i + 1 < len(units) else 1e9
            e = max(u['e'] + 0.4, u['s'] + 1.2)
            u['e'] = max(u['s'] + 0.3, min(e, nxt - 0.05))
            out.append((u['id'], name, '%.2f' % u['s'], '%.2f' % u['e'], u['ko'], u['how'])); how[u['how']] += 1
    with open(os.path.join(ROOT, 'work', 'asr', 'movie_cues.tsv'), 'w', encoding='utf-8', newline='') as f:
        f.write('id\tname\tstart\tend\tKO\t방법\n')
        for r in out: f.write('\t'.join(r) + '\n')
    print('자막', len(out), dict(how))


if __name__ == '__main__':
    main()
