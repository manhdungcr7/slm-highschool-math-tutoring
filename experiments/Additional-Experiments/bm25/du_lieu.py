"""Dữ liệu chung cho BM25 và embedding: cùng cách chia với các bộ phân loại đã công bố (12266 huấn luyện, 423 xác thực, 141 dạng)."""
import json, re, random
import pandas as pd
from pathlib import Path
R = str(Path(__file__).resolve().parents[3]) + '/'
B = R + 'data/router_train/kaggle_bundle_v3/'
SEP = 'Đề bài:\n'
def type_of(c): return int(re.match(r'Dạng (\d+):', c).group(1))
def jl(p): return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
def layout(q):
    parts = re.split(r'(?:^|\n|\s)(?=[A-D]\.\s)', q.strip())
    stem, opts = parts[0].strip(), [p.strip() for p in parts[1:]]
    if len(opts) != 4: return q.strip()
    opts = [o.rstrip(';').rstrip() for o in opts]
    return stem + '\n\n' + '\n'.join(o if o.endswith('.') else o + '.' for o in opts)
def load():
    cands = {c for c in json.load(open(B + 'candidates.json', encoding='utf-8')) if type_of(c) != 122}
    rows = [r for r in jl(B + 'finetune_router.jsonl') if r['completion'] in cands]
    by = {}
    for r in rows: by.setdefault(type_of(r['completion']), []).append(r)
    rng = random.Random(42); tr, va = [], []
    for n, rs in sorted(by.items()):
        rs = rs[:]; rng.shuffle(rs); va += rs[:3]; tr += rs[3:]
    rng.shuffle(tr)
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained('Qwen/Qwen3-0.6B')
    def n(r):
        p = tok.apply_chat_template([{'role': 'user', 'content': r['prompt']}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        return len(tok(p, add_special_tokens=False).input_ids) + len(tok(r['completion'] + '<|im_end|>', add_special_tokens=False).input_ids)
    tr = [r for r in tr if n(r) < 512]
    assert (len(cands), len(tr), len(va)) == (141, 12266, 423), (len(cands), len(tr), len(va))
    x = lambda rs: ([r['prompt'].split(SEP, 1)[1] for r in rs], [type_of(r['completion']) for r in rs])
    test = [r for r in jl(B + 'eval_set.jsonl') if int(r['so_dang']) != 122]
    rw = pd.read_csv(R + 'data/results/pipeline_realworld/questions/cau_hoi_thuc_te_93_cau.csv', encoding='utf-8-sig')
    b = pd.read_csv(R + 'so_phuc/data/questions/benchmark_so_phuc_v2_23dang_2070cau.csv', encoding='utf-8-sig')
    q = pd.read_csv(R + 'experiments/Router-Finetune-4B/results/qwen3_4b/benchmark_v2_predictions.csv', encoding='utf-8-sig')
    lab = dict(zip(q.stt, q.so_dang))
    sets = {'ngu_lieu_1': ([str(r['id']) for r in test], [r['de_bai'] for r in test], [int(r['so_dang']) for r in test]),
            'ngu_lieu_2': ([str(s) for s in b.stt], list(b.de_bai), [int(lab[s]) for s in b.stt]),
            'ngu_lieu_3': (list(rw.id), [layout(t) for t in rw.question_markdown_latex], [int(n) for n in rw.dang_dung])}
    assert [len(v[0]) for v in sets.values()] == [12860, 2070, 93]
    return x(tr), x(va), sets
