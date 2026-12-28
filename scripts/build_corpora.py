"""Gom bốn tệp dữ liệu đánh giá vào data/corpora từ các tệp nguồn trong kho. Chạy: python scripts/build_corpora.py"""
import csv, json, re
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**9)
R = Path(__file__).resolve().parents[1]
OUT = R / 'data' / 'corpora'
rd = lambda p: list(csv.DictReader(open(R / p, encoding='utf-8-sig')))
key = lambda s: re.sub(r'\s+', '', s)

sp = rd('so_phuc/data/questions/So_phuc_day_du.csv')
ml = rd('data/questions/mu_logarit_extraction/bien_the/Mu_Logarit_bien_the_full.csv')
cat = {x['ma_cu']: int(x['so_dang']) for x in rd('data/catalogue/danh_muc_dang_bai.csv')}
cat['ML_D59'] = cat['ML_D20']            # hai dạng trùng nhau, đã gộp
ev = [json.loads(l) for l in open(R / 'data/router_train/kaggle_bundle_v3/eval_set.jsonl', encoding='utf-8')]

answer = {}
for x in sp + ml:
    k, a = key(x['Đề bài']), x['Đáp án đúng'].strip()[0]
    assert a in 'ABCD' and answer.get(k, a) == a
    answer[k] = a

# Lời giải theo tài liệu nguồn của các câu gốc
solution = {key(x['Đề bài']): x['Lời giải'] for x in sp if x['Nguồn'] == 'Câu gốc'}
solution.update({key(x['Đề bài']): x['Lời giải (theo tài liệu, đã chuẩn hóa)']
                 for x in rd('data/questions/mu_logarit_extraction/Mu_Logarit_107_cau_goc.csv')})

def row(i, topic, number, question, **extra):
    return dict(ma_cau=i, chu_de=topic, so_dang=number, de_bai=question, dap_an=answer.get(key(question)), **extra)

goc = [row(f'G-SP{i:03d}', 'Số phức', cat['SP_' + x['Mã dạng']], x['Đề bài'])
       for i, x in enumerate((x for x in sp if x['Nguồn'] == 'Câu gốc'), 1)]
goc += [row(f'G-ML{i:03d}', 'Mũ-Logarit', cat['ML_' + x['Mã dạng']], x['Đề bài'])
        for i, x in enumerate((x for x in ml if x['Nguồn'] == 'Câu gốc'), 1)]

c1 = [row(f"NL1-{x['id']:05d}", x['chu_de'], x['so_dang'], x['de_bai'])
      for x in ev if x['nguon'] != 'Câu gốc' and x['so_dang'] != 122]
for r in goc:
    r['loi_giai'] = solution[key(r['de_bai'])].strip()
    assert r['loi_giai'], r['ma_cau']

one = {key(x['de_bai']): x for x in c1}

c2 = []
for x in rd('so_phuc/data/questions/benchmark_so_phuc_v2_23dang_2070cau.csv'):
    base = one[key(x['de_bai_v1'])]
    c2.append(dict(ma_cau=f"NL2-{int(x['stt']):04d}", chu_de='Số phức', so_dang=base['so_dang'],
                   de_bai=x['de_bai'], dap_an=x['dap_an_dung'], ma_cau_ngu_lieu_1=base['ma_cau']))
    assert x['dap_an_dung'] == base['dap_an']

c3 = [dict(ma_cau=x['id'], chu_de=x['topic'].replace('–', '-'), so_dang=int(x['dang_dung']), de_bai=x['question_markdown_latex'],
           dap_an=x['answer_letter'], nguon_url=x['source_url'])
      for x in rd('data/results/pipeline_realworld/questions/cau_hoi_thuc_te_93_cau.csv')]

OUT.mkdir(exist_ok=True)
for name, rows, n in (('cau_goc_171_cau', goc, 171), ('ngu_lieu_1_12690_cau', c1, 12690),
                      ('ngu_lieu_2_2070_cau', c2, 2070), ('ngu_lieu_3_93_cau', c3, 93)):
    assert len(rows) == n and len({r['ma_cau'] for r in rows}) == n, (name, len(rows))
    assert all(r['dap_an'] in ('A', 'B', 'C', 'D') and r['so_dang'] != 122 for r in rows), name
    with open(OUT / f'{name}.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    t = Counter(r['chu_de'] for r in rows)
    print(name, n, 'câu,', len({r['so_dang'] for r in rows}), 'dạng', dict(t))
