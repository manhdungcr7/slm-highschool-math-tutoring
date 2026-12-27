"""Exact McNemar tests quoted in the thesis, computed from the result files of this repository."""
from math import comb
from pathlib import Path
import pandas as pd

R = Path(__file__).resolve().parents[2]
ADD = R / 'data/results/additional_experiments'
BASE = R / 'experiments/Router-Baselines/results/predictions'
rd = lambda p: pd.read_csv(p, encoding='utf-8-sig')


def mcnemar(a, b):
    """a, b: Series of True/False indexed by question. Returns (only a right, only b right, two-sided p)."""
    assert len(a) == len(b) and set(a.index) == set(b.index)
    b = b.loc[a.index]
    x, y = int((a & ~b).sum()), int((~a & b).sum())
    n = x + y
    return x, y, min(1.0, 2 * sum(comb(n, i) for i in range(min(x, y) + 1)) / 2 ** n) if n else 1.0


def show(name, a, b):
    x, y, p = mcnemar(a, b)
    print(f'{name:58s} {int(a.sum()):4d} vs {int(b.sum()):4d}   only first {x:3d}, only second {y:3d}   p = {p:.4g}')


def router(path, column):
    d = rd(path).set_index('key')
    return d[column] == d['dang_dung']


print('Problem type, 93 exam questions: DeepSeek-R1-Distill-Qwen-1.5B + LoRA against each method')
ds = router(ADD / 'classification/deepseek_1_5b_ngu_lieu_3.csv', 'du_doan_trung_binh')
for f in sorted(BASE.glob('*_realworld93.csv')):
    show(f.stem.replace('_realworld93', ''), ds, router(f, 'du_doan'))
show('bm25', ds, router(ADD / 'classification/bm25_ngu_lieu_3.csv', 'du_doan'))
show('bge-m3 fine-tuned', ds, router(ADD / 'classification/bge_tinh_chinh_ngu_lieu_3.csv', 'du_doan'))
for m in ('qwen3_06b', 'llama_3b', 'qwen3_4b'):
    show(m, ds, router(ADD / f'classification/{m}_ngu_lieu_3.csv', 'du_doan_trung_binh'))

print('\nPrompt settings, 810 questions: first setting against second setting')
ok = lambda name: rd(ADD / f'prompt_settings/{name}.csv').set_index('stt')['ket_qua'] == 'Đúng'
for a, b in (('huong_dan_vi_du', 'huong_dan'), ('huong_dan_vi_du_chung', 'huong_dan'), ('vi_du_cong_cu', 'vi_du'),
             ('react_calculator', 'huong_dan_vi_du'), ('cong_cu', 'vi_du_chung'), ('huong_dan_cong_cu', 'huong_dan_vi_du_chung')):
    show(f'{a} / {b}', ok(a), ok(b))

print('\n93 exam questions: whole method against Qwen3-4B Zero-shot')
solved = rd(ADD / 'full_pipeline/solutions_by_question_and_type.csv')
solved = {(r.id.split('#')[0], r.dang_du_doan): r.ket_qua == 'Đúng' for r in solved.itertuples()}
types = rd(ADD / 'full_pipeline/predicted_types.csv')
method = pd.Series({r.id: solved[(r.id, r.deepseek15b_tb)] for r in types.itertuples()})
show('method / zero-shot', method, rd(ADD / 'full_pipeline/zero_shot_93_questions.csv').set_index('id')['ket_qua'] == 'Đúng')
