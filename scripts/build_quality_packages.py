#!/usr/bin/env python3
"""从 wiki 权威字典 (package-dimensions.md) + PDF 订购表重建 quality.json 的封装表。
- 封装名：以 PDF 订购表原文为准（SOP-14L / SOT23-5L ...）
- 尺寸/引脚数/高度/pitch：以 wiki/_meta/package-dimensions.md（197份datasheet逐字抄录）为准
输出: data/quality.json 的 package 字段（重编排）。
用法: python3 scripts/build_quality_packages.py [--write]
"""
import json, os, re, sys
from collections import defaultdict

W = os.path.expanduser('~/项目/站点/fae-knowledge-web')
DICT_MD = os.path.expanduser('~/项目/资料/wiki/_meta/package-dimensions.md')


def parse_dict():
    """解析封装尺寸字典 → {规范代码: {...}}"""
    rows = {}
    for line in open(DICT_MD, encoding='utf-8'):
        if not line.startswith('|') or line.startswith('|---') or '封装代码' in line:
            continue
        c = [x.strip() for x in line.strip('|').split('|')]
        if len(c) < 8:
            continue
        rows[c[0]] = {
            'code': c[0], 'official_name': c[1], 'pins': c[2],
            'body': c[3], 'hmax': c[4], 'pitch': c[6],
        }
        # 兼容 products 的封装名（尾缀 L 可有可无）：DFN-8L 与 DFN-8 都能命中同一行
        rows.setdefault(re.sub(r'L$', '', c[0]), rows[c[0]])
    return rows


def main():
    prod = json.load(open(f'{W}/data/products.json', encoding='utf-8'))
    D = parse_dict()
    print(f'字典封装: {len(D)}')

    # 统计每个封装名：款数 + 引脚数（从字典映射）
    pk_cnt = defaultdict(int)
    for p in prod:
        pk_cnt[p.get('package') or '未标注'] += 1

    # 建「PDF名 → 字典行」映射
    def dict_lookup(pk):
        base = re.sub(r'L$', '', pk or '')
        # 直接命中
        if base in D:
            return D[base]
        # SOP-14 → 字典 SSOP-14（字典把 PDF 的 small outline 记为 SSOP）
        m = re.match(r'^SOP-(\d+)$', base)
        if m and f'SSOP-{m.group(1)}' in D:
            return D[f'SSOP-{m.group(1)}']
        # SOT23-5 → SOT23-5
        return D.get(base)

    out = []
    # 字典里用占位文本（「见规格书…」/「—」）时，保留 quality.json 里已有的实值，
    # 否则重建会把此前从 PDF 补出来的尺寸静默抹成一句话。
    PLACEHOLDER = ('—', '', '尺寸未在datasheet提供')
    prev = {e['pkg']: e for e in json.load(open(f'{W}/data/quality.json', encoding='utf-8')).get('package_detail', [])}

    def keep(prev_v, dict_v):
        if dict_v and not dict_v.startswith('见规格书') and dict_v not in PLACEHOLDER:
            return dict_v
        return prev_v or dict_v

    for pk, n in sorted(pk_cnt.items(), key=lambda kv: -kv[1]):
        row = dict_lookup(pk)
        p = prev.get(pk, {})
        if row:
            body = row['body']
            pb = p.get('body') or ''
            if pb.startswith(body) and pb.count('/') > body.count('/'):   # 旧值带引脚跨距（(宽)3.9 / (宽)5.3）时保留
                body = pb
            out.append({
                'pkg': pk, 'n': n,
                'pins': keep(p.get('pins'), row['pins']),
                'body': body,
                'hmax': keep(p.get('hmax'), row['hmax']),
                'pitch': keep(p.get('pitch'), row['pitch']),
                'official': row['official_name'] or p.get('official', ''),
            })
        else:
            out.append({'pkg': pk, 'n': n, 'pins': '—', 'body': '—', 'hmax': '—', 'pitch': '—', 'official': ''})

    print(f'封装行: {len(out)}；命中字典: {sum(1 for r in out if r["pins"] != "—")}')
    for r in out[:20]:
        print(f"  {r['pkg']:18s} {r['n']:4d}款  {r['pins']:3s}脚  {r['body']:12s} 高{r['hmax']:6s}")

    if '--write' in sys.argv:
        qpath = f'{W}/data/quality.json'
        q = json.load(open(qpath, encoding='utf-8'))
        q['package_detail'] = out
        json.dump(q, open(qpath, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('已写回 quality.json 的 package_detail')


if __name__ == '__main__':
    main()
