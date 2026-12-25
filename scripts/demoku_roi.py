# -*- coding: utf-8 -*-
"""全24場 × 出目別の年間回収率（Kファイルから直接集計）

各レースで「その出目を100円ずつ毎レース買い続けた」ときの回収率を、場ごとに出す。
券種：3連単・3連複・2連単・2連複・拡連複・単勝・複勝

返還の扱い（実際の舟券と同じ）
  - フライング(F)・出遅れ(L0/L1)・欠場(K0/K1)の艇を含む出目は返還 → 購入にも払戻にも入れない
  - その券種が「不成立」のレースは丸ごと返還 → 入れない
  - 失格(S0/S1/S2)は返還されない → ハズレとして購入に入れる
  - 同着は払戻が複数行出るので、それぞれ当たりとして数える
  - 特払いはその額を全出目の払戻とする

実行例:
  python scripts/demoku_roi.py --kdir data/lzh_k --start 2025-11-24 --end 2026-11-23 --out data/出目回収率.csv
"""
import os
import re
import csv
import sys
import argparse
import datetime
from collections import defaultdict
from itertools import permutations, combinations

import lhafile

VENUES = {
    '01': '桐生', '02': '戸田', '03': '江戸川', '04': '平和島', '05': '多摩川', '06': '浜名湖',
    '07': '蒲郡', '08': '常滑', '09': '津', '10': '三国', '11': 'びわこ', '12': '住之江',
    '13': '尼崎', '14': '鳴門', '15': '丸亀', '16': '児島', '17': '宮島', '18': '徳山',
    '19': '下関', '20': '若松', '21': '芦屋', '22': '福岡', '23': '唐津', '24': '大村',
}
BETS = ['３連単', '３連複', '２連単', '２連複', '拡連複', '単勝', '複勝']
BET_LABEL = {'３連単': '3連単', '３連複': '3連複', '２連単': '2連単', '２連複': '2連複',
             '拡連複': '拡連複', '単勝': '単勝', '複勝': '複勝'}
REFUND_CODES = ('F', 'L', 'K')        # 着欄の先頭文字。これらの艇を含む出目は返還

RACE_HDR = re.compile(r'^\s{2,}(\d{1,2})R\s+.*H\d{3,4}m')
BET_LINE = re.compile(r'^\s+(単勝|複勝|２連単|２連複|拡連複|３連単|３連複)\s+(.*)$')
CONT_LINE = re.compile(r'^\s{12,}([1-6](?:-[1-6]){0,2})\s+(\d+)')
PAIR = re.compile(r'([1-6](?:-[1-6]){0,2})\s+(\d+)')


def all_combos(bet):
    b = range(1, 7)
    if bet == '３連単':
        return ['%d-%d-%d' % p for p in permutations(b, 3)]
    if bet == '３連複':
        return ['%d-%d-%d' % p for p in combinations(b, 3)]
    if bet == '２連単':
        return ['%d-%d' % p for p in permutations(b, 2)]
    if bet in ('２連複', '拡連複'):
        return ['%d-%d' % p for p in combinations(b, 2)]
    return [str(i) for i in b]


COMBOS = {bet: all_combos(bet) for bet in BETS}


def norm(bet, combo):
    """連複系は小さい順にそろえる"""
    if bet in ('３連複', '２連複', '拡連複'):
        return '-'.join(sorted(combo.split('-')))
    return combo


def is_fin(l):
    return len(l) > 12 and l[:2] == '  ' and l[5] == ' ' and l[6].isdigit() and l[8:12].isdigit()


def parse_block(text):
    """1場1日のブロック → [{race, codes{艇:着コード}, pay{券種: 'void' | ('toku', 額) | {combo: 額}}}]"""
    races = []
    cur = None
    last_bet = None
    for ln in text.split('\n'):
        m = RACE_HDR.match(ln)
        if m and ('風' in ln or '波' in ln or 'H' in ln):
            cur = {'race': int(m.group(1)), 'codes': {}, 'pay': {}}
            races.append(cur)
            last_bet = None
            continue
        if cur is None:
            continue
        if is_fin(ln):
            cur['codes'][int(ln[6])] = ln[2:4].strip()
            continue
        mb = BET_LINE.match(ln)
        if mb:
            bet, rest = mb.group(1), mb.group(2)
            last_bet = bet
            if '不成立' in rest:
                cur['pay'][bet] = 'void'
                continue
            if '特払' in rest:
                amt = re.search(r'(\d+)', rest)
                cur['pay'][bet] = ('toku', int(amt.group(1)) if amt else 70)
                continue
            d = cur['pay'].setdefault(bet, {})
            if not isinstance(d, dict):
                continue
            hits = PAIR.findall(rest)
            if bet != '複勝':
                hits = hits[:1]          # 「人気 17」を拾わない
            for c, a in hits:
                c = norm(bet, c)
                d[c] = d.get(c, 0) + int(a)
            continue
        mc = CONT_LINE.match(ln)
        if mc and last_bet:
            d = cur['pay'].get(last_bet)
            if isinstance(d, dict):
                c = norm(last_bet, mc.group(1))
                d[c] = d.get(c, 0) + int(mc.group(2))
            continue
        if ln.strip() == '':
            last_bet = None
    return races


def daterange_files(kdir, start, end):
    out = []
    for fn in sorted(os.listdir(kdir)):
        if not (fn.startswith('k') and fn.endswith('.lzh')):
            continue
        try:
            d = datetime.datetime.strptime(fn[1:7], '%y%m%d').date()
        except ValueError:
            continue
        if start <= d <= end:
            out.append((d, os.path.join(kdir, fn)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kdir', default='data/lzh_k')
    ap.add_argument('--start', required=True)
    ap.add_argument('--end', required=True)
    ap.add_argument('--split', default=None, help='前半/後半の境目（この日から後半）。省略時は期間の真ん中')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    start = datetime.date.fromisoformat(a.start)
    end = datetime.date.fromisoformat(a.end)
    split = datetime.date.fromisoformat(a.split) if a.split else start + (end - start) / 2

    # (場, 券種, 出目) → 集計
    S = defaultdict(lambda: {'n': 0, 'hit': 0, 'ret': 0, 'max': 0,
                             'n1': 0, 'ret1': 0, 'n2': 0, 'ret2': 0})
    races_by_venue = defaultdict(int)
    days_by_venue = defaultdict(set)
    files = daterange_files(a.kdir, start, end)
    print('Kファイル', len(files), '日分', files[0][0], '〜', files[-1][0], flush=True)
    bad = 0
    for i, (d, path) in enumerate(files):
        try:
            lf = lhafile.Lhafile(path)
            raw = lf.read(lf.infolist()[0].filename).decode('shift_jis', 'replace')
        except Exception as e:
            print('  読めない', path, e)
            bad += 1
            continue
        half = 1 if d < split else 2
        for vm in re.finditer(r'(\d{2})KBGN(.*?)\1KEND', raw, re.S):
            jcd = vm.group(1)
            for r in parse_block(vm.group(2)):
                if not r['codes']:
                    continue
                races_by_venue[jcd] += 1
                days_by_venue[jcd].add(d)
                refund = {b for b in range(1, 7)
                          if b not in r['codes'] or r['codes'][b][:1] in REFUND_CODES}
                for bet in BETS:
                    p = r['pay'].get(bet)
                    if p is None or p == 'void':
                        continue
                    for c in COMBOS[bet]:
                        if any(int(x) in refund for x in c.split('-')):
                            continue
                        if isinstance(p, tuple):
                            amt = p[1]
                        else:
                            amt = p.get(c, 0)
                        s = S[(jcd, bet, c)]
                        s['n'] += 1
                        s['n%d' % half] += 1
                        if amt:
                            s['hit'] += 1
                            s['ret'] += amt
                            s['ret%d' % half] += amt
                            if amt > s['max']:
                                s['max'] = amt
        if (i + 1) % 60 == 0:
            print('  ', i + 1, '/', len(files), flush=True)

    rows = []
    for (jcd, bet, c), s in S.items():
        cost = s['n'] * 100
        rows.append({
            '場コード': jcd, '場': VENUES.get(jcd, jcd), '券種': BET_LABEL[bet], '出目': c,
            '購入レース数': s['n'], '的中': s['hit'],
            '的中率%': round(100 * s['hit'] / s['n'], 2) if s['n'] else 0,
            '払戻合計': s['ret'],
            '回収率%': round(100 * s['ret'] / cost, 1) if cost else 0,
            '最高配当': s['max'],
            '最高配当抜き回収率%': round(100 * (s['ret'] - s['max']) / cost, 1) if cost else 0,
            '前半レース数': s['n1'],
            '前半回収率%': round(s['ret1'] / s['n1'], 1) if s['n1'] else 0,
            '後半レース数': s['n2'],
            '後半回収率%': round(s['ret2'] / s['n2'], 1) if s['n2'] else 0,
            '開催日数': len(days_by_venue[jcd]), 'レース数': races_by_venue[jcd],
        })
    rows.sort(key=lambda r: (r['場コード'], BETS.index([k for k, v in BET_LABEL.items() if v == r['券種']][0]), -r['回収率%']))
    with open(a.out, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('読めなかったファイル', bad, '／ 行数', len(rows), '->', a.out)
    print('前後半の境目', split)
    for jcd in sorted(races_by_venue):
        print(' ', jcd, VENUES[jcd], len(days_by_venue[jcd]), '日', races_by_venue[jcd], 'R')


if __name__ == '__main__':
    main()
