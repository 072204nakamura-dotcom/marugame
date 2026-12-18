# -*- coding: utf-8 -*-
"""直近1年で選んだ出目の候補を、重ならない過去3年で確かめる（2026-11-30）

使い方: python scripts/demoku_verify3y.py <y1.csv y2.csv y3.csv の置き場> <直近1年のCSV>
  y1〜y3.csv は scripts/demoku_roi.py を1年ずつ回して作る（2022-11-24〜, 2023-11-24〜, 2024-11-24〜）
"""
import csv, sys, collections
S = sys.argv[1]
FILES = [('Y1', S + '/y1.csv', '2022/11〜2023/11'),
         ('Y2', S + '/y2.csv', '2023/11〜2024/11'),
         ('Y3', S + '/y3.csv', '2024/11〜2025/11'),
         ('R', sys.argv[2], '2025/11〜2026/11（直近・候補を選んだ年）')]

def load(p):
    D = {}
    for r in csv.DictReader(open(p, encoding='utf-8-sig')):
        k = (r['場'], r['券種'], r['出目'])
        D[k] = dict(n=int(r['購入レース数']), hit=int(r['的中']), ret=int(r['払戻合計']), mx=int(r['最高配当']),
                    roi=float(r['回収率%']), dm=float(r['最高配当抜き回収率%']),
                    h1=float(r['前半回収率%']), h2=float(r['後半回収率%']))
    return D
Y = {t: load(p) for t, p, _ in FILES}
R = Y['R']
keys = list(R.keys())
def roi(d): return 100 * d['ret'] / (100 * d['n']) if d['n'] else 0
def pool(ks, ys):
    n = sum(Y[y][k]['n'] for k in ks for y in ys if k in Y[y]); ret = sum(Y[y][k]['ret'] for k in ks for y in ys if k in Y[y])
    return ret / n if n else 0, n
old = ['Y1', 'Y2', 'Y3']

cand = [k for k in keys if (k[1] == '3連単' or k[1] == '2連単') and R[k]['h1'] > 100 and R[k]['h2'] > 100 and R[k]['dm'] > 100]
cand.sort(key=lambda k: -R[k]['dm'])
print('候補', len(cand))
print('場|券種|出目|直近|直近的中|Y1|Y2|Y3|3年合算|3年的中|3年レース')
for k in cand:
    o = [Y[y].get(k) for y in old]
    r3, n3 = pool([k], old)
    h3 = sum(x['hit'] for x in o if x)
    print('|'.join([k[0], k[1], k[2], '%.1f' % R[k]['roi'], str(R[k]['hit'])] + ['%.1f' % roi(x) if x else '-' for x in o] + ['%.1f' % r3, str(h3), str(n3)]))
r3, n3 = pool(cand, old)
print('候補26個まとめ買いの3年合算', round(r3, 1), 'n', n3)
for y in old:
    print('  ', y, round(pool(cand, [y])[0], 1))
print('候補のうち3年合算100%超', sum(pool([k], old)[0] > 100 for k in cand))

for bet in ['3連単', '2連単']:
    ks = [k for k in keys if k[1] == bet]
    base3 = sum(pool([k], old)[0] > 100 for k in ks) / len(ks)
    print('==', bet, '全', len(ks), 'セル ／ 3年合算100%超の割合', round(100 * base3, 1), '% → 候補なら偶然で', round(base3 * sum(1 for k in cand if k[1] == bet), 1), '個')
    up = [k for k in ks if R[k]['roi'] > 100]; dn = [k for k in ks if R[k]['roi'] <= 100]
    print('  直近100%超', len(up), '個 → 過去3年 まとめ買い', round(pool(up, old)[0], 1), '／ それ以外', round(pool(dn, old)[0], 1))
    # 4年すべて100%超
    all4 = [k for k in ks if all(k in Y[y] and roi(Y[y][k]) > 100 for y in old + ['R'])]
    # 偶然の目安：出目ごとに「その年に100%を超えた場の割合」を掛け合わせて足す
    exp = 0
    for c in set(k[2] for k in ks):
        vs = [k for k in ks if k[2] == c]
        p = 1
        for y in old + ['R']:
            p *= sum(1 for k in vs if k in Y[y] and roi(Y[y][k]) > 100) / len(vs)
        exp += p * len(vs)
    print('  4年連続100%超', len(all4), '個（偶然の目安', round(exp, 1), '個）', [(k[0], k[2], [round(roi(Y[y][k])) for y in old + ['R']]) for k in all4])
    # 3年合算でも100%超かつ直近も100%超
    both = [k for k in ks if R[k]['roi'] > 100 and pool([k], old)[0] > 100]
    print('  直近100%超 かつ 過去3年合算100%超', len(both), '個', sorted([(k[0], k[2], round(R[k]['roi']), round(pool([k], old)[0]), sum(Y[y][k]['hit'] for y in old)) for k in both], key=lambda x: -x[3])[:40])

# 全国（出目ごと）で過去3年
print('== 全国合算 3年 上位 ==')
for bet in ['3連単', '3連複', '2連単', '2連複', '拡連複', '単勝', '複勝']:
    agg = collections.defaultdict(lambda: [0, 0])
    for y in old:
        for k, d in Y[y].items():
            if k[1] == bet: agg[k[2]][0] += d['n']; agg[k[2]][1] += d['ret']
    L = sorted(((v[1] / v[0], c) for c, v in agg.items()), reverse=True)[:3]
    print(bet, [(c, round(x, 1)) for x, c in L])
