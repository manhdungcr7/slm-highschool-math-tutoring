# Mã của notebook quy trình đã công bố, thay bước phân dạng bằng router_predictions.csv
MA = r'''import os, re, sys, json, glob, time, types, shutil, hashlib, subprocess
import pandas as pd

_found = glob.glob('/kaggle/input/**/pipeline_units.json', recursive=True)
BUNDLE_DIR = os.environ.get('PIPELINE_BUNDLE_DIR') or (os.path.dirname(_found[0]) if _found else None)
assert BUNDLE_DIR, 'pipeline_units.json not found under /kaggle/input. Add the pipeline_bundle dataset first.'
WORK_DIR = os.environ.get('PIPELINE_WORK_DIR', '/kaggle/working/pipeline')
RAW_DIR = os.path.join(WORK_DIR, 'raw')
os.makedirs(RAW_DIR, exist_ok=True)

QUESTIONS_CSV = os.path.join(BUNDLE_DIR, 'cau_hoi_thuc_te_100_cau_tang_30_cau_kho.csv')
ROUTER_ADAPTER = os.path.join(BUNDLE_DIR, 'router_lora')
ROUTER_CANDIDATES = os.path.join(BUNDLE_DIR, 'router_candidates.json')
ROUTER_OUT = os.path.join(WORK_DIR, 'router_predictions.csv')

PIPE = json.load(open(os.path.join(BUNDLE_DIR, 'pipeline_units.json'), encoding='utf-8'))
TYPE_BY_NO = {t['so_dang']: t for t in PIPE['types']}
UNITS = PIPE['units']
questions = pd.read_csv(QUESTIONS_CSV, encoding='utf-8-sig', dtype=str)
print(f"{len(questions)} questions | {len(TYPE_BY_NO)} dạng | {len(UNITS)} code units")
print(questions['topic'].value_counts().to_string())

def to_training_layout(q):
    """Same layout as the experiment data: the stem, a blank line, then one option per line (text unchanged)."""
    parts = re.split(r"(?:^|\n|\s)(?=[A-D]\.\s)", q.strip())
    stem, opts = parts[0].strip(), [p.strip() for p in parts[1:]]
    if len(opts) != 4:
        return q.strip()
    fixed = []
    for o in opts:
        o = o.rstrip(";").rstrip()
        fixed.append(o if o.endswith(".") else o + ".")
    return stem + "\n\n" + "\n".join(fixed)


pred = pd.read_csv(ROUTER_OUT, encoding='utf-8-sig', dtype={'id': str})
qs = questions.merge(pred, on='id', how='left', validate='one_to_one')
assert qs['du_doan_dang'].notna().all()
plan_rows = []
for i, r in qs.iterrows():
    t = TYPE_BY_NO[int(r['du_doan_dang'])]          # the prompt is chosen from the PREDICTED dạng only
    plan_rows.append(dict(STT=i + 1, id=r['id'], topic=r['topic'],
                          dang_du_doan=int(r['du_doan_dang']), do_tin_cay=float(r['do_tin_cay']), top3=r['top3'],
                          chu_de_du_doan=t['chu_de'], ma_du_lieu=t['ma_du_lieu'], cach_giai=t['cach_giai'],
                          unit=t['unit'], de_bai_mcq=to_training_layout(r['question_markdown_latex']),
                          dap_an_dung=r['answer_letter'], dang_dung=int(r['dang_dung'])))
plan = pd.DataFrame(plan_rows)
plan.drop(columns=['de_bai_mcq']).to_csv(os.path.join(WORK_DIR, 'ke_hoach_dinh_tuyen.csv'), index=False, encoding='utf-8-sig')
print(plan.groupby(['chu_de_du_doan', 'cach_giai']).size().to_string())
print('Code units used:', plan['unit'].nunique(), sorted(plan['unit'].unique()))

MODS = {}


def run_code(mod, code):
    exec(compile(code, f'<{mod.__name__}>', 'exec'), mod.__dict__)


def new_module(unit):
    # A real module in sys.modules: functions sent to the Calculator's subprocess pool are pickled by module name.
    mod = types.ModuleType('unit_' + unit)
    sys.modules[mod.__name__] = mod
    return mod


needed = sorted(plan['unit'].unique())
for unit in needed:
    u = UNITS[unit]
    mod = new_module(unit)
    run_code(mod, u['setup'])
    if os.environ.get('QT_CAU_HINH') == 'zeroshot': mod.TEMPERATURE, mod.PRESENCE_PENALTY = 0.6, 0.0     # một cấu hình sinh cho mọi dạng
    if u['kind'] in ('ml_group', 'ml_single', 'sp_single', 'ml_zeroshot'):
        run_code(mod, u['prompt'])          # only string constants
    MODS[unit] = mod
    print(f"{unit:10s} {u['kind']:12s} <- {u['source']}")


def md5(s):
    return hashlib.md5(s.encode('utf-8')).hexdigest()


# The prompts now in memory are the ones of the experiments (same md5 as recorded from the original notebooks).
for unit in needed:
    u, mod = UNITS[unit], MODS[unit]
    if u['kind'] == 'ml_group':
        for ma in sorted(set(plan.loc[plan.unit == unit, 'ma_du_lieu'])):
            assert md5(mod.TYPE_PROMPTS[ma]['template']) == u['prompt_md5'][ma], (unit, ma)
    elif u['kind'] in ('ml_single', 'sp_single'):
        assert md5(mod.PROMPT_TEMPLATE) == list(u['prompt_md5'].values())[0], unit
    elif u['kind'] == 'ml_zeroshot':
        assert md5(mod.PROMPT_TEMPLATE) == u['prompt_md5'], unit
print('Prompts checked.')

import torch
from transformers import AutoTokenizer
from vllm import LLM, SamplingParams

MODEL, SEED = 'Qwen/Qwen3-4B', 42
tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)


def routed(unit, ma=None):
    sub = plan[plan.unit == unit]
    return sub if ma is None else sub[sub.ma_du_lieu == ma]


def ml_model_len(mod, pairs):
    """Cell 4 of the Mũ-Logarit ReAct notebooks: the longest prompt plus the whole generation budget."""
    prompt_tokens = 0
    for template, sub in pairs:
        longest = max(sub['de_bai_mcq'], key=len)
        prompt_tokens = max(prompt_tokens, len(tok(template.replace('{de_bai}', longest)).input_ids))
    return ((prompt_tokens + mod.MAX_NEW_TOKENS + 1500) // 1024 + 1) * 1024


for unit in needed:
    u, mod = UNITS[unit], MODS[unit]
    if u['kind'] == 'ml_group':
        mod.MAX_MODEL_LEN = ml_model_len(mod, [(mod.TYPE_PROMPTS[ma]['template'], routed(unit, ma))
                                               for ma in sorted(set(routed(unit).ma_du_lieu))])
    elif u['kind'] == 'ml_single':
        mod.MAX_MODEL_LEN = ml_model_len(mod, [(mod.PROMPT_TEMPLATE, routed(unit))])
    print(f'{unit:10s} MAX_MODEL_LEN={mod.MAX_MODEL_LEN}')
ENGINE_LEN = max(MODS[u].MAX_MODEL_LEN for u in needed)
print({u: (MODS[u].TEMPERATURE, getattr(MODS[u], 'PRESENCE_PENALTY', 0)) for u in needed})

N_GPU = torch.cuda.device_count()
TENSOR_PARALLEL = 2 if N_GPU >= 2 else 1
print(f'GPUs: {N_GPU} -> tensor_parallel_size={TENSOR_PARALLEL}, engine max_model_len={ENGINE_LEN}')
llm = LLM(model=MODEL, tensor_parallel_size=TENSOR_PARALLEL, dtype='float16',
          max_model_len=ENGINE_LEN, gpu_memory_utilization=0.90,
          trust_remote_code=True, enforce_eager=True, seed=SEED)
for mod in MODS.values():
    mod.tok, mod.llm = tok, llm
print('Ready.')

OUTPUTS = {}          # STT -> answer and solution


def ml_records(sub):
    return [{'STT': int(r.STT), 'ma_dang': r.ma_du_lieu, 'dap_an_letter': r.dap_an_dung, 'de_bai_mcq': r.de_bai_mcq}
            for r in sub.itertuples()]


def sp_records(sub):
    return [{'STT': int(r.STT), 'loai_so': '', 'de_bai_mcq': r.de_bai_mcq, 'dap_an_letter': r.dap_an_dung}
            for r in sub.itertuples()]


def keep(df, unit, answer, text, tokens='token', calls=None, stop=None):
    df.to_csv(os.path.join(RAW_DIR, f'{unit}.csv' if 'ma' not in df.attrs else f"{unit}_{df.attrs['ma']}.csv"),
              index=False, encoding='utf-8-sig')
    for _, r in df.iterrows():
        OUTPUTS[int(r['STT'])] = dict(model_chon=r[answer] if isinstance(r[answer], str) else '',
                                      token=int(r[tokens]) if tokens else None,
                                      so_luot_goi_tool=int(r[calls]) if calls else 0,
                                      ly_do_dung=r[stop] if stop else '', loi_giai=r[text])


def move(path):
    df = pd.read_csv(path, encoding='utf-8-sig', keep_default_na=False)
    os.remove(path)
    return df


T0 = time.time()
for unit in needed:
    u, mod, sub = UNITS[unit], MODS[unit], routed(unit)
    t1 = time.time()
    print('#' * 72)
    print(f"{unit}: {len(sub)} questions, {u['kind']}  ({(t1 - T0) / 60:.1f} min so far)")
    print('#' * 72)
    if u['kind'] == 'ml_zeroshot':
        # One call for every Mũ-Logarit zero-shot question: same prompt and sampling for all these dạng.
        mod.TYPES = ['pipeline_ml']
        mod.ALL_RECORDS = {'pipeline_ml': ml_records(sub)}
        run_code(mod, u['sampling'])
        run_code(mod, u['loop'])
        df = move('/kaggle/working/pipeline_ml_zeroshot_full90_Qwen3-4B.csv')
        df['loi_giai'] = df['think'] + '</think>' + df['after']
        keep(df, unit, 'model_chon', 'loi_giai')
    elif u['kind'] == 'sp_zeroshot':
        mod.records = [dict(stt=int(r.STT), stt_goc=None, van_de=None, ma_dang=r.ma_du_lieu, muc_do=None, ten_dang=None,
                            nguon='Thực tế', loai_so=None, de_bai=r.de_bai_mcq, correct=r.dap_an_dung)
                       for r in sub.itertuples()]
        run_code(mod, u['prompt'])
        mod.tok = tok
        run_code(mod, u['gen'])
        run_code(mod, u['extract'])
        df = mod.res.rename(columns={'stt': 'STT'})
        df['token'] = [len(o.outputs[0].token_ids) for o in mod.outputs]
        keep(df, unit, 'qwen_chon', 'loi_giai_qwen')
    elif u['kind'] == 'ml_group':
        mod.ALL_RECORDS = {ma: ml_records(routed(unit, ma)) for ma in sorted(set(sub.ma_du_lieu))}
        run_code(mod, u['loop'])
        for ma in mod.ALL_RECORDS:
            mod.run_type(ma)
            df = move(f'/kaggle/working/{ma.lower()}_react_calculator_full90.csv')
            df.attrs['ma'] = ma
            keep(df, unit, 'model_chon', 'full_text', calls='tool_calls', stop='stop_reason')
    elif u['kind'] == 'ml_single':
        mod.records = ml_records(sub)
        mod.OUT_PATH = os.path.join(RAW_DIR, f'{unit}_out.csv')
        run_code(mod, u['loop'])
        keep(move(mod.OUT_PATH), unit, 'model_chon', 'full_text', calls='tool_calls', stop='stop_reason')
    elif u['kind'] == 'sp_single':
        mod.records = sp_records(sub)
        mod.OUT_PATH = os.path.join(RAW_DIR, f'{unit}_out.csv')
        run_code(mod, u['loop'])
        keep(move(mod.OUT_PATH), unit, 'model_chon', 'full_text', calls='so_luot_goi_tool', stop='ly_do_dung')
    elif u['kind'] == 'sp_group':
        unit_dir = os.path.join(WORK_DIR, 'data_' + unit)
        os.makedirs(unit_dir, exist_ok=True)
        mod.DATA_DIR = mod.OUT_DIR = unit_dir
        run_code(mod, u['loop'])                      # defines chay_mot_dang(...)
        for ma in sorted(set(sub.ma_du_lieu)):
            json.dump(sp_records(routed(unit, ma)), open(os.path.join(unit_dir, u['data_file'][ma]), 'w', encoding='utf-8'),
                      ensure_ascii=False)
            run_code(mod, u['type_cells'][ma])        # the cell of that dạng: its prompt, then chay_mot_dang(...)
            df = move(os.path.join(unit_dir, u['out_file'][ma]))
            df.attrs['ma'] = ma
            keep(df, unit, 'model_chon', 'full_text', calls='so_luot_goi_tool', stop='ly_do_dung')
    print(f'{unit} done in {(time.time() - t1) / 60:.1f} min; {len(OUTPUTS)}/{len(plan)} questions answered so far.')
print(f'All done in {(time.time() - T0) / 60:.1f} min.')
assert sorted(OUTPUTS) == sorted(plan.STT), 'some questions have no output'

res = plan.copy()
for k in ('model_chon', 'token', 'so_luot_goi_tool', 'ly_do_dung', 'loi_giai'):
    res[k] = res['STT'].map(lambda s: OUTPUTS[s][k])
res['dung_dang'] = res['dang_du_doan'] == res['dang_dung']
res['ket_qua'] = ['Không xác định' if c == '' else ('Đúng' if c == d else 'Sai')
                  for c, d in zip(res['model_chon'], res['dap_an_dung'])]
res['cach_giai_dang_dung'] = res['dang_dung'].map(lambda n: TYPE_BY_NO[n]['cach_giai'])
res.to_csv(os.path.join(WORK_DIR, 'ket_qua_pipeline_100cau.csv'), index=False, encoding='utf-8-sig')

lines = []


def out(s=''):
    print(s)
    lines.append(str(s))


def pct(a, b):
    return f'{a}/{b} ({a / b * 100:.1f}%)' if b else '0/0'


n = len(res)
out('=' * 72)
out(f"Phạm vi: {n} câu thực tế (đề thi thử / đề chính thức THPTQG), thuộc {res['dang_dung'].nunique()}/142 dạng; "
    + ', '.join(f'{k}: {v}' for k, v in res['topic'].value_counts().items()))
out('=' * 72)
out(f"Phân dạng đúng       : {pct(int(res['dung_dang'].sum()), n)}")
out(f"Đáp án đúng (cả hệ)  : {pct(int((res['ket_qua'] == 'Đúng').sum()), n)}")
out(f"Sai                  : {int((res['ket_qua'] == 'Sai').sum())}")
out(f"Không xác định       : {int((res['ket_qua'] == 'Không xác định').sum())}")
out()
out('--- Theo chuyên đề ---')
for topic, g in res.groupby('topic'):
    out(f"{topic:12s} phân dạng đúng {pct(int(g['dung_dang'].sum()), len(g))} | "
        f"đáp án đúng {pct(int((g['ket_qua'] == 'Đúng').sum()), len(g))}")
out()
out('--- Theo cách giải được chọn (theo dạng dự đoán) ---')
for k, g in res.groupby('cach_giai'):
    out(f"{k:18s} đáp án đúng {pct(int((g['ket_qua'] == 'Đúng').sum()), len(g))}")
out()
out('--- Phân dạng x kết quả ---')
out(pd.crosstab(res['dung_dang'].map({True: 'đúng dạng', False: 'sai dạng'}), res['ket_qua'], margins=True).to_string())
out()
cols = ['id', 'topic', 'dang_dung', 'dang_du_doan', 'do_tin_cay', 'cach_giai', 'dap_an_dung', 'model_chon', 'ket_qua']
out('--- (1) Phân dạng sai ---')
g = res[~res['dung_dang']]
out(g[cols].to_string(index=False) if len(g) else '(không có)')
out()
out('--- (2) Phân dạng đúng nhưng giải sai ---')
g = res[res['dung_dang'] & (res['ket_qua'] == 'Sai')]
out(g[cols + ['token', 'so_luot_goi_tool', 'ly_do_dung']].to_string(index=False) if len(g) else '(không có)')
out()
out('--- (3) Không trích được đáp án ---')
g = res[res['ket_qua'] == 'Không xác định']
out(g[cols + ['token', 'so_luot_goi_tool', 'ly_do_dung']].to_string(index=False) if len(g) else '(không có)')
open(os.path.join(WORK_DIR, 'bao_cao_pipeline.txt'), 'w', encoding='utf-8').write('\n'.join(lines))

print('XONG')'''.replace('@@@', "'" * 3)
if __name__ == '__main__': exec(compile(MA, '<quy_trinh>', 'exec'), globals())
