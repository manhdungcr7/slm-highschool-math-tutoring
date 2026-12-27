# -*- coding: utf-8 -*-
"""Build the Kaggle notebook that measures the wall-clock time per question: baseline prompt vs ReAct-Calculator.

python scripts/timing/build_timing_notebook.py [questions_dir]

questions_dir: folder with plan_solve_prompts_Dxx.json (the 90 generated questions of each Số phức dạng, as used in the
experiments). Default: F:\\Math\\scratch.

The notebook follows the pipeline notebook, which ran on Kaggle: cell "setup" runs the code of the final experiment notebook of
each dạng verbatim (prompt, Calculator, ReAct loop, sampling parameters, answer extraction; md5 of every prompt checked), cell
"engine" creates the vLLM engine in the notebook exactly as the experiment notebooks do, then the questions are answered ONE AT A TIME
and timed. The only addition to the original code is the clock around each question.

Outputs (default folder: this repo's data/timing_bundle and experiments/Timing):
  data/timing_bundle/timing_units.json   the code units of the chosen dạng + the zero-shot unit + 30 timed questions (+ 2 warm-up)
  data/timing_bundle.zip                 the same, to upload as a Kaggle Dataset
  experiments/Timing/KLTN_DoThoiGian_Baseline_vs_ReAct.ipynb

The 30 questions: 10 dạng x 3 questions, drawn with a fixed seed, ordered by dạng. The 10 dạng cover the range of the
24 ReAct dạng (easy and hard, 17-50 Calculator calls allowed, single and group notebooks).
"""
import json
import os
import random
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QDIR = sys.argv[1] if len(sys.argv) > 1 else r"F:\Math\scratch"
BUNDLE = os.path.join(REPO, "data", "timing_bundle")
NB_OUT = os.path.join(REPO, "experiments", "Timing", "KLTN_DoThoiGian_Baseline_vs_ReAct.ipynb")
UNITS_IN = os.path.join(REPO, "data", "pipeline_bundle", "pipeline_units.json")

TYPES = ["D04", "D28", "D35", "D38", "D40", "D45", "D47", "D50", "D51", "D55"]     # data code D55 is D54 in the paper
WARMUP_TYPES = ["D04", "D35"]
PER_TYPE, SEED = 3, 42

pipe = json.load(open(UNITS_IN, encoding="utf-8"))
units_all = pipe["units"]
unit_of = {}                                     # dạng -> unit holding its final code
for name, u in units_all.items():
    if name.startswith("SP_"):
        for ma in u["types"]:
            unit_of[ma] = name
missing = [t for t in TYPES if t not in unit_of]
assert not missing, f"no unit for {missing}"

rng = random.Random(SEED)
questions, warm = [], []
for ma in TYPES:
    recs = json.load(open(os.path.join(QDIR, f"plan_solve_prompts_{ma}.json"), encoding="utf-8"))
    pick = rng.sample(recs, PER_TYPE + 1)
    for r in pick[:PER_TYPE]:
        questions.append(dict(ma_dang=ma, unit=unit_of[ma], STT=int(r["STT"]), loai_so=r.get("loai_so", ""),
                              de_bai_mcq=r["de_bai_mcq"], dap_an_letter=r["dap_an_letter"]))
    if ma in WARMUP_TYPES:
        r = pick[PER_TYPE]
        warm.append(dict(ma_dang=ma, unit=unit_of[ma], STT=int(r["STT"]), loai_so=r.get("loai_so", ""),
                         de_bai_mcq=r["de_bai_mcq"], dap_an_letter=r["dap_an_letter"]))
assert len({q["STT"] for q in questions}) == len(questions) == PER_TYPE * len(TYPES)

used = sorted({q["unit"] for q in questions + warm} | {"ZS_SP"})
bundle = {"units": {k: units_all[k] for k in used}, "questions": questions, "warmup": warm,
          "note": "questions of the experiments (plan_solve_prompts_Dxx.json), 3 per dạng, seed 42; data code D55 = D54 in the paper"}
os.makedirs(BUNDLE, exist_ok=True)
with open(os.path.join(BUNDLE, "timing_units.json"), "w", encoding="utf-8") as f:
    json.dump(bundle, f, ensure_ascii=False)
shutil.make_archive(os.path.join(REPO, "data", "timing_bundle"), "zip", BUNDLE)
print("units:", used)
print("questions:", len(questions), "| warm-up:", len(warm))


# ------------------------------------------------------------------ notebook
def md(s):
    return {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(True)}


def code(s):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n").splitlines(True)}


INSTALL = """
# Same install as the experiment notebooks.
!pip install -q -U vllm
!pip uninstall -y -q torchcodec torchaudio
import vllm; print('vLLM:', vllm.__version__)
"""

SETUP = r"""
import os, sys, json, time, types, glob, io, csv, hashlib, contextlib
import pandas as pd

# Kaggle Dataset with timing_units.json (add it to the notebook as an input)
_found = glob.glob('/kaggle/input/**/timing_units.json', recursive=True)
BUNDLE_DIR = os.environ.get('TIMING_BUNDLE_DIR') or (os.path.dirname(_found[0]) if _found else None)
assert BUNDLE_DIR, 'Add the Kaggle Dataset that contains timing_units.json (timing_bundle.zip) as an input of this notebook'
OUT_DIR = os.environ.get('TIMING_OUT_DIR', '/kaggle/working/timing')
os.makedirs(OUT_DIR, exist_ok=True)

bundle = json.load(open(os.path.join(BUNDLE_DIR, 'timing_units.json'), encoding='utf-8'))
UNITS, QUESTIONS, WARMUP = bundle['units'], bundle['questions'], bundle['warmup']
print('Questions to time:', len(QUESTIONS), '| warm-up:', len(WARMUP))

MODS = {}


def run_code(mod, code):
    exec(compile(code, f'<{mod.__name__}>', 'exec'), mod.__dict__)


def new_module(unit):
    # A real module in sys.modules: functions sent to the Calculator's subprocess pool are pickled by module name.
    mod = types.ModuleType('unit_' + unit)
    sys.modules[mod.__name__] = mod
    return mod


# The code of every dạng, exactly as in the experiment notebook that produced its result. This runs BEFORE the engine is created,
# like the order in those notebooks (the Calculator makes a fork pool, which is only safe before CUDA starts).
needed = sorted({q['unit'] for q in QUESTIONS + WARMUP} | {'ZS_SP'})
for unit in needed:
    u = UNITS[unit]
    mod = new_module(unit)
    run_code(mod, u['setup'])
    if u['kind'] == 'sp_single':
        run_code(mod, u['prompt'])          # only string constants
    MODS[unit] = mod
    print(f"{unit:10s} {u['kind']:12s} <- {u['source']}")


def md5(s):
    return hashlib.md5(s.encode('utf-8')).hexdigest()


# The prompts now in memory are the ones of the experiments (same md5 as recorded from the original notebooks).
for unit in needed:
    u, mod = UNITS[unit], MODS[unit]
    if u['kind'] == 'sp_single':
        assert md5(mod.PROMPT_TEMPLATE) == list(u['prompt_md5'].values())[0], unit
print('Prompts checked.')
"""

ENGINE = r"""
import torch
from transformers import AutoTokenizer
from vllm import LLM, SamplingParams

MODEL, SEED = 'Qwen/Qwen3-4B', 42
tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)

ENGINE_LEN = max(MODS[u].MAX_MODEL_LEN for u in needed)
N_GPU = torch.cuda.device_count()
TENSOR_PARALLEL = 2 if N_GPU >= 2 else 1
print(f'GPUs: {N_GPU} -> tensor_parallel_size={TENSOR_PARALLEL}, engine max_model_len={ENGINE_LEN}')
llm = LLM(model=MODEL, tensor_parallel_size=TENSOR_PARALLEL, dtype='float16',
          max_model_len=ENGINE_LEN, gpu_memory_utilization=0.90,
          trust_remote_code=True, enforce_eager=True, seed=SEED)
for mod in MODS.values():
    mod.tok, mod.llm = tok, llm

# The baseline prompt cell loads the tokenizer itself; hand it this one so that loading is not part of the measured time.
import transformers
transformers.AutoTokenizer.from_pretrained = staticmethod(lambda *a, **k: tok)

# The group notebooks keep their questions and results in one folder.
for unit in needed:
    if UNITS[unit]['kind'] == 'sp_group':
        d = os.path.join(OUT_DIR, 'data_' + unit)
        os.makedirs(d, exist_ok=True)
        MODS[unit].DATA_DIR = MODS[unit].OUT_DIR = d
        run_code(MODS[unit], UNITS[unit]['loop'])          # defines chay_mot_dang(...)
HARDWARE = f"{N_GPU} x {torch.cuda.get_device_name(0)}, tensor_parallel_size={TENSOR_PARALLEL}" if torch.cuda.is_available() else 'no GPU'
print('Ready.', HARDWARE)
"""

TIMER = r"""
def solve(q):
    # Answer ONE question with the code of the experiments. Returns (seconds, chosen letter, generated tokens, Calculator calls, stop reason).
    unit = q['unit']
    u, mod = UNITS[unit], MODS[unit]
    ma = q['ma_dang']
    rec = {'STT': int(q['STT']), 'loai_so': q.get('loai_so', ''), 'de_bai_mcq': q['de_bai_mcq'], 'dap_an_letter': q['dap_an_letter']}
    sink = io.StringIO()                                    # the original code prints a lot; keep the log short
    if unit == 'ZS_SP':
        mod.records = [dict(stt=rec['STT'], stt_goc=None, van_de=None, ma_dang=ma, muc_do=None, ten_dang=None,
                            nguon='Thực tế', loai_so=None, de_bai=rec['de_bai_mcq'], correct=rec['dap_an_letter'])]
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(sink):
            run_code(mod, u['prompt'])
            mod.tok = tok
            run_code(mod, u['gen'])
        seconds = time.perf_counter() - t0
        with contextlib.redirect_stdout(sink):
            run_code(mod, u['extract'])
        return seconds, mod.res.loc[0, 'qwen_chon'], len(mod.outputs[0].outputs[0].token_ids), 0, ''
    if u['kind'] == 'sp_single':
        mod.records = [rec]
        mod.OUT_PATH = os.path.join(OUT_DIR, f"{unit}_{rec['STT']}.csv")
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(sink):
            run_code(mod, u['loop'])
        seconds = time.perf_counter() - t0
        df = pd.read_csv(mod.OUT_PATH, encoding='utf-8-sig', keep_default_na=False)
    else:                                                   # sp_group
        d = mod.DATA_DIR
        json.dump([rec], open(os.path.join(d, u['data_file'][ma]), 'w', encoding='utf-8'), ensure_ascii=False)
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(sink):
            run_code(mod, u['type_cells'][ma])              # the cell of that dạng: its prompt, then chay_mot_dang(...)
        seconds = time.perf_counter() - t0
        df = pd.read_csv(os.path.join(d, u['out_file'][ma]), encoding='utf-8-sig', keep_default_na=False)
    r = df.iloc[0]
    return seconds, r['model_chon'], int(r['token']), int(r['so_luot_goi_tool']), r['ly_do_dung']


def time_config(config, warmups):
    # config: 'baseline' (zero-shot prompt of the paper) or 'react' (ReAct-Calculator prompt of the question's dạng).
    # One csv row per question; running the cell again continues from the questions that are missing.
    react = config == 'react'
    out_csv = os.path.join(OUT_DIR, f'timing_{config}.csv')
    for q in warmups:                                       # warm-up: not recorded
        w = dict(q)
        if not react:
            w['unit'] = 'ZS_SP'
        solve(w)
    print('warm-up done', flush=True)
    done = set()
    if os.path.exists(out_csv):
        done = {int(r['STT']) for r in csv.DictReader(open(out_csv, encoding='utf-8-sig'))}
    fh = open(out_csv, 'a', encoding='utf-8-sig', newline='')
    wr = csv.DictWriter(fh, fieldnames=['config', 'ma_dang', 'STT', 'pos_in_type', 'seconds', 'tokens', 'calls', 'correct', 'stop'])
    if not done:
        wr.writeheader()
    pos, last, t_start = 0, None, time.time()
    for i, q in enumerate(QUESTIONS):
        pos = pos + 1 if q['ma_dang'] == last else 1
        last = q['ma_dang']
        if int(q['STT']) in done:
            continue
        qq = dict(q)
        if not react:
            qq['unit'] = 'ZS_SP'
        seconds, chosen, n_tok, n_calls, stop = solve(qq)
        wr.writerow(dict(config=config, ma_dang=q['ma_dang'], STT=int(q['STT']), pos_in_type=pos, seconds=round(seconds, 2),
                         tokens=n_tok, calls=n_calls, correct=int(chosen == q['dap_an_letter']), stop=stop))
        fh.flush()
        print(f"[{i + 1}/{len(QUESTIONS)}] {q['ma_dang']} STT {q['STT']}: {seconds:6.1f}s, {n_tok} tokens, {n_calls} calls "
              f"(elapsed {(time.time() - t_start) / 60:.1f} min)", flush=True)
    fh.close()
    return pd.read_csv(out_csv, encoding='utf-8-sig')
"""

SUMMARY = r"""
names = {'baseline': 'Baseline (zero-shot)', 'react': 'ReAct-Calculator'}
dfs = {k: pd.read_csv(f'{OUT_DIR}/timing_{k}.csv', encoding='utf-8-sig') for k in names if os.path.exists(f'{OUT_DIR}/timing_{k}.csv')}
rows = []
for k, df in dfs.items():
    rows.append({'Cấu hình': names[k], 'Số câu': len(df),
                 'Thời gian TB (s)': round(df.seconds.mean(), 1), 'Trung vị (s)': round(df.seconds.median(), 1),
                 'Nhỏ nhất (s)': round(df.seconds.min(), 1), 'Lớn nhất (s)': round(df.seconds.max(), 1),
                 'Tổng (phút)': round(df.seconds.sum() / 60, 1),
                 'Token sinh TB': round(df.tokens.mean()), 'Token sinh / giây': round(df.tokens.sum() / df.seconds.sum(), 1),
                 'Lần gọi Calculator TB': round(df.calls.mean(), 1), 'Đúng': f'{int(df.correct.sum())}/{len(df)}'})
summary = pd.DataFrame(rows)
print('Phần cứng:', HARDWARE)
display(summary.T)
summary.to_csv(f'{OUT_DIR}/timing_summary.csv', index=False, encoding='utf-8-sig')
if len(dfs) == 2:
    b, r = dfs['baseline'].seconds.mean(), dfs['react'].seconds.mean()
    print(f'Thời gian TB mỗi câu: baseline {b:.1f}s, ReAct-Calculator {r:.1f}s (tỉ lệ ReAct/baseline = {r / b:.2f})')
    rr = dfs['react']
    print('ReAct, câu đầu của mỗi dạng: %.1f s | hai câu sau của mỗi dạng: %.1f s' %
          (rr[rr.pos_in_type == 1].seconds.mean(), rr[rr.pos_in_type > 1].seconds.mean()))
print()
print('Theo dạng (thời gian TB, giây):')
display(pd.DataFrame({names[k]: df.groupby('ma_dang').seconds.mean().round(1) for k, df in dfs.items()}))
import shutil
shutil.make_archive('/kaggle/working/timing_ket_qua', 'zip', OUT_DIR)
print('Da luu /kaggle/working/timing_ket_qua.zip (tai ve de gui lai)')
"""

cells = [
    md(r"""
# Đo thời gian giải một câu: prompt baseline và ReAct-Calculator (Qwen3-4B)

Mục đích: bổ sung số đo **thời gian chạy thật** cho phần chi phí của bài báo, so sánh prompt baseline (zero-shot) với ReAct-Calculator trên cùng 30 câu và cùng phần cứng.

**Cách đo.** Notebook làm theo đúng khuôn của các notebook đã chạy thành công: cài đặt như cũ, nạp mã của từng dạng nguyên văn (prompt, Calculator, vòng lặp ReAct, tham số sinh, trích đáp án; md5 prompt được kiểm tra), tạo engine vLLM ngay trong notebook như các notebook thí nghiệm. Điểm khác duy nhất là mỗi câu được giải **một mình** (batch 1) và có đồng hồ bao quanh, nên thời gian của một câu là độ trễ của chính nó. Thời gian tính từ lúc dựng prompt đến khi có lời giải, gồm mọi lượt sinh và mọi lần gọi Calculator. Không tính thời gian nạp mô hình, tokenizer và các câu chạy làm nóng.

**Hai cấu hình** trên cùng một engine, chạy lần lượt: `baseline` (prompt zero-shot) rồi `react` (ReAct-Calculator, prompt của dạng tương ứng). Prefix caching để mặc định của vLLM, như các thí nghiệm.

**Dữ liệu.** 30 câu = 10 dạng × 3 câu (chọn cố định, seed 42), xếp theo dạng. Với ReAct, câu đầu của mỗi dạng chưa có cache (`pos_in_type = 1`), hai câu sau dùng lại phần prompt chung của dạng.

**Cần chuẩn bị.** Thêm Kaggle Dataset chứa `timing_units.json` (file `timing_bundle.zip`), bật Internet, chọn GPU T4. Chạy các cell theo thứ tự. Có thể dừng giữa chừng: chạy lại cell đo sẽ tiếp tục từ câu còn thiếu.
"""),
    code(INSTALL),
    code(SETUP),
    code(ENGINE),
    code(TIMER),
    md("## Đo cấu hình 1: baseline (zero-shot)"),
    code("df_baseline = time_config('baseline', WARMUP[:1])\ndf_baseline.groupby('ma_dang').seconds.mean().round(1)"),
    md("## Đo cấu hình 2: ReAct-Calculator"),
    code("df_react = time_config('react', WARMUP)\ndf_react.groupby('ma_dang').seconds.mean().round(1)"),
    md("## Tổng hợp"),
    code(SUMMARY),
]
nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                    "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
os.makedirs(os.path.dirname(NB_OUT), exist_ok=True)
json.dump(nb, open(NB_OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("notebook:", NB_OUT)
