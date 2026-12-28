# -*- coding: utf-8 -*-
"""Tạo lại phần đề của ngữ liệu 2 (23 dạng, 2070 câu) từ khung câu và đối chiếu với tệp đã công bố.

Cách chạy: python tao_lai_ngu_lieu_2.py <benchmark_so_phuc_v2_23dang_2070cau.csv>
Đầu vào của bước ghép là cột de_bai_v1 (đề ở ngữ liệu 1) trong chính tệp đó.
"""
import collections, csv, sys
import build_v2 as B

csv.field_size_limit(10**9)
rows = list(csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')))
by_type = collections.OrderedDict()
for r in rows:
    by_type.setdefault(r['ma_dang_bai_bao'], []).append(r)
same = 0
for code, rs in by_type.items():
    rs.sort(key=lambda r: int(r['bien_the']))
    want = {r['bien_the']: r['de_bai'] for r in rs}
    for r, new, _, _ in B.generate_type(code, [dict(r, de_bai=r['de_bai_v1']) for r in rs]):
        same += new == want[r['bien_the']]
print('khớp %d / %d câu' % (same, len(rows)))
