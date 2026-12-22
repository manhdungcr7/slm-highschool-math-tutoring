# -*- coding: utf-8 -*-
"""Build the defence demo notebook: one question -> router -> prompt of the predicted dạng -> Qwen3-4B -> answer.

python scripts/demo/build_demo_notebook.py

The demo reuses the cells of the pipeline notebook (scripts/pipeline/pipeline_cells.py) that produced the 93-question
result: the same router scoring, the same code units of pipeline_units.json, the same engine and the same calls into
each unit. Only the input (one question typed in the notebook) and the printed log differ.
Output: demo/KLTN_Demo_Kaggle.ipynb
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NB_OUT = os.path.join(REPO, "demo", "KLTN_Demo_Kaggle.ipynb")
sys.path.insert(0, os.path.join(REPO, "scripts", "pipeline"))
import pipeline_cells as pc  # noqa: E402

# The router script of the pipeline notebook, unchanged (it reads a CSV with columns id, question_markdown_latex).
ROUTER_PY = pc.ROUTER.split('ROUTER_PY = r"""', 1)[1].split('"""', 1)[0]
assert "def to_training_layout" in ROUTER_PY and "sum_logprob" in ROUTER_PY

COMMIT = "d8dd47a4076f1d99b06d46a0804aeaa5222514bc"

MD_INTRO = r'''
# Demo: hướng dẫn giải Toán bằng mô hình ngôn ngữ nhỏ

**Đề bài → Qwen3-0.6B + LoRA xác định dạng bài → prompt của dạng đó → Qwen3-4B giải (prompt cơ sở hoặc ReAct-Calculator) → đáp án.**

Notebook dùng lại đúng mã của notebook quy trình hoàn chỉnh (`experiments/Pipeline/`): cách chấm điểm nhãn của bộ xác định dạng, mã giải của từng dạng trong `data/pipeline_bundle/pipeline_units.json`, tham số sinh và cách trích đáp án. Mọi tệp được tải từ repo này theo một commit cố định, không cần Add Data.

**Cách chạy**
1. Settings: Accelerator = **GPU T4 x2**, **Internet = On**.
2. **Run All** một lần (cài vLLM và nạp mô hình mất khoảng 10 phút). Ô cuối giải đề bài mẫu.
3. Muốn giải đề khác: sửa `DE_BAI` ở ô cuối rồi chỉ chạy lại ô đó.

Log của mỗi đề gồm ba phần: (1) dạng bài dự đoán, (2) lời giải và đáp án do mô hình sinh, (3) đáp án mô hình chọn.
'''

PIP = r'''
# Same install order as the pipeline and ReAct v2 notebooks (torchao is removed before and after the installs).
!pip uninstall -y -q torchao
!pip install -q -U vllm
!pip uninstall -y -q torchcodec torchaudio
!pip install -q -U peft
!pip uninstall -y -q torchao
import importlib.util, importlib.metadata as md, subprocess, sys, os, re
assert importlib.util.find_spec('torchao') is None, 'torchao is still installed; PEFT will fail to load the router adapter'

# vLLM imports `cutlass` (package nvidia-cutlass-dsl), which becomes importable only through a .pth file read at
# interpreter start. Re-read the .pth files in this kernel (the vLLM workers are forked from it), as in the ReAct v2 notebook.
import site, importlib
for d in site.getsitepackages() + [site.getusersitepackages()]:
    if os.path.isdir(d):
        site.addsitedir(d)
importlib.invalidate_caches()
try:
    import cutlass
except ImportError:
    want = [x for x in (md.requires('vllm') or []) if x.lower().startswith('nvidia-cutlass-dsl')]
    spec = want[0].split(';')[0].strip() if want else 'nvidia-cutlass-dsl'
    print('cutlass missing in this kernel; installing', spec)
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--force-reinstall', spec], check=True)
    for d in site.getsitepackages():
        if os.path.isdir(d):
            site.addsitedir(d)
    importlib.invalidate_caches()
    import cutlass
try:
    import nvidia_cutlass_dsl
    DSL = os.path.join(list(nvidia_cutlass_dsl.__path__)[0], 'dsl_packages')
    if DSL not in sys.path:
        sys.path.insert(0, DSL)
    os.environ['PYTHONPATH'] = DSL + os.pathsep + os.environ.get('PYTHONPATH', '')
except ImportError:
    pass
import peft, transformers, torch, vllm
print('vllm', vllm.__version__, '| transformers', transformers.__version__, '| peft', peft.__version__, '| torch', torch.__version__)
'''

FILES = r'''
import os, re, sys, io, json, time, types, hashlib, subprocess, contextlib, urllib.request
import pandas as pd

REPO = 'https://raw.githubusercontent.com/manhdungcr7/slm-highschool-math-tutoring/__COMMIT__/'
WORK_DIR = '/kaggle/working/demo'
ROUTER_ADAPTER = os.path.join(WORK_DIR, 'router_lora')
os.makedirs(ROUTER_ADAPTER, exist_ok=True)
FILES = {  # local path: (path in the repo, md5)
    os.path.join(WORK_DIR, 'pipeline_units.json'): ('data/pipeline_bundle/pipeline_units.json', '1e7650bd01d044b96f25752856804a8b'),
    os.path.join(WORK_DIR, 'router_candidates.json'): ('data/pipeline_bundle/router_candidates.json', '1c54fbf96952a8b51c3dca0b3cc5c7ec'),
    os.path.join(ROUTER_ADAPTER, 'adapter_config.json'): ('models/router_lora/adapter_config.json', '7c4219e9159aaf73ef164aaad95a7893'),
    os.path.join(ROUTER_ADAPTER, 'adapter_model.safetensors'): ('models/router_lora/adapter_model.safetensors', None),
}
for dst, (path, want) in FILES.items():
    if not os.path.exists(dst):
        for attempt in range(3):
            try:
                urllib.request.urlretrieve(REPO + path, dst)
                break
            except Exception as e:
                print('retry', path, repr(e)[:80])
                time.sleep(5)
    if want:
        got = hashlib.md5(open(dst, 'rb').read()).hexdigest()
        assert got == want, f'{path}: md5 {got} != {want}'
    print(f'{os.path.getsize(dst):>12,}  {path}')
data = open(os.path.join(ROUTER_ADAPTER, 'adapter_model.safetensors'), 'rb').read()
assert hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() == '7ca685f36307a552836cc5b23f8b991bfd108180', \
    'the router adapter is not the one that reached 100%'
del data

PIPE = json.load(open(os.path.join(WORK_DIR, 'pipeline_units.json'), encoding='utf-8'))
TYPE_BY_NO = {t['so_dang']: t for t in PIPE['types']}
UNITS = PIPE['units']
CANDS = json.load(open(os.path.join(WORK_DIR, 'router_candidates.json'), encoding='utf-8'))
assert len(CANDS) == len(TYPE_BY_NO) == 142
print(f"{len(TYPE_BY_NO)} dạng | {sum(t['cach_giai'] != 'zero-shot' for t in PIPE['types'])} dạng dùng ReAct-Calculator | {len(UNITS)} khối mã")
'''

ROUTER = r'''
ROUTER_PY = r"""__ROUTER_PY__"""
ROUTER_SCRIPT = os.path.join(WORK_DIR, 'router_run.py')
open(ROUTER_SCRIPT, 'w', encoding='utf-8').write(ROUTER_PY)


def xac_dinh_dang(de_bai):
    """Run the router of the pipeline notebook on one question, in a subprocess on GPU 0 (as in the pipeline)."""
    q_csv, out_csv = os.path.join(WORK_DIR, 'de_bai.csv'), os.path.join(WORK_DIR, 'router_out.csv')
    pd.DataFrame([{'id': 'DEMO', 'question_markdown_latex': de_bai}]).to_csv(q_csv, index=False, encoding='utf-8-sig')
    proc = subprocess.run([sys.executable, ROUTER_SCRIPT, q_csv, ROUTER_ADAPTER, os.path.join(WORK_DIR, 'router_candidates.json'), out_csv],
                          capture_output=True, text=True, env=dict(os.environ, CUDA_VISIBLE_DEVICES='0'))
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-3000:]
    r = pd.read_csv(out_csv, encoding='utf-8-sig').iloc[0]
    return int(r['du_doan_dang']), float(r['do_tin_cay'])
'''

MD_SETUP = r'''
## Nạp mã giải của các dạng, rồi nạp Qwen3-4B

Mã của mỗi notebook gốc chạy trong một module riêng. Calculator của một số dạng Số phức tạo tiến trình con (`fork`) nên mọi khối mã được nạp **trước** khi khởi tạo CUDA, giống thứ tự trong notebook quy trình hoàn chỉnh. Notebook demo nạp sẵn mọi khối mã để có thể giải đề thuộc bất kỳ dạng nào mà không phải nạp lại mô hình.
'''

SETUP = r'''
MODS = {}


def run_code(mod, code):
    exec(compile(code, f'<{mod.__name__}>', 'exec'), mod.__dict__)


def new_module(unit):
    # A real module in sys.modules: functions sent to the Calculator's subprocess pool are pickled by module name.
    mod = types.ModuleType('unit_' + unit)
    sys.modules[mod.__name__] = mod
    return mod


def md5(s):
    return hashlib.md5(s.encode('utf-8')).hexdigest()


with contextlib.redirect_stdout(io.StringIO()):
    for unit, u in UNITS.items():
        mod = new_module(unit)
        run_code(mod, u['setup'])
        if u['kind'] in ('ml_group', 'ml_single', 'sp_single', 'ml_zeroshot'):
            run_code(mod, u['prompt'])          # only string constants
        MODS[unit] = mod
# The prompts in memory are the ones of the experiments (same md5 as recorded from the original notebooks).
for unit, u in UNITS.items():
    mod = MODS[unit]
    if u['kind'] == 'ml_group':
        for ma in u['types']:
            assert md5(mod.TYPE_PROMPTS[ma]['template']) == u['prompt_md5'][ma], (unit, ma)
    elif u['kind'] in ('ml_single', 'sp_single'):
        assert md5(mod.PROMPT_TEMPLATE) == list(u['prompt_md5'].values())[0], unit
    elif u['kind'] == 'ml_zeroshot':
        assert md5(mod.PROMPT_TEMPLATE) == u['prompt_md5'], unit
print(f'Đã nạp {len(MODS)} khối mã, prompt khớp với thực nghiệm.')
'''

ENGINE = r'''
import torch
from transformers import AutoTokenizer
from vllm import LLM, SamplingParams

MODEL, SEED = 'Qwen/Qwen3-4B', 42
QUESTION_ROOM = 1024        # tokens kept for the question itself when sizing the engine
tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)


def ml_model_len(mod, template, de_bai):
    """Cell 4 of the Mũ-Logarit ReAct notebooks: the prompt plus the whole generation budget."""
    prompt_tokens = len(tok(template.replace('{de_bai}', de_bai)).input_ids)
    return ((prompt_tokens + mod.MAX_NEW_TOKENS + 1500) // 1024 + 1) * 1024


def ml_template(unit, ma):
    mod = MODS[unit]
    return mod.TYPE_PROMPTS[ma]['template'] if UNITS[unit]['kind'] == 'ml_group' else mod.PROMPT_TEMPLATE


need = []
for unit, u in UNITS.items():
    if u['kind'] in ('ml_group', 'ml_single'):
        need += [ml_model_len(MODS[unit], ml_template(unit, ma), 'x' * 0) + QUESTION_ROOM for ma in u['types']]
    else:
        need.append(MODS[unit].MAX_MODEL_LEN)
ENGINE_LEN = (max(need) // 1024 + 1) * 1024

N_GPU = torch.cuda.device_count()
TENSOR_PARALLEL = 2 if N_GPU >= 2 else 1
print(f'GPUs: {N_GPU} -> tensor_parallel_size={TENSOR_PARALLEL}, engine max_model_len={ENGINE_LEN}')
# 0.80 instead of 0.90: the router runs on GPU 0 next to the engine for every new question.
llm = LLM(model=MODEL, tensor_parallel_size=TENSOR_PARALLEL, dtype='float16',
          max_model_len=ENGINE_LEN, gpu_memory_utilization=0.80,
          trust_remote_code=True, enforce_eager=True, seed=SEED)
for mod in MODS.values():
    mod.tok, mod.llm = tok, llm
print('Ready.')
'''

SOLVE_FN = r'''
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


def move(path):
    df = pd.read_csv(path, encoding='utf-8-sig', keep_default_na=False)
    os.remove(path)
    return df


def run_unit(unit, ma, de_bai_mcq):
    """The branch of the pipeline notebook's solve cell for this unit, on one question. Returns (answer, text)."""
    u, mod = UNITS[unit], MODS[unit]
    ml = [{'STT': 1, 'ma_dang': ma, 'dap_an_letter': '', 'de_bai_mcq': de_bai_mcq}]
    sp = [{'STT': 1, 'loai_so': '', 'de_bai_mcq': de_bai_mcq, 'dap_an_letter': ''}]
    if u['kind'] == 'ml_zeroshot':
        mod.TYPES = ['pipeline_ml']
        mod.ALL_RECORDS = {'pipeline_ml': ml}
        run_code(mod, u['sampling'])
        run_code(mod, u['loop'])
        r = move('/kaggle/working/pipeline_ml_zeroshot_full90_Qwen3-4B.csv').iloc[0]
        return r['model_chon'], r['think'] + '</think>' + r['after']
    if u['kind'] == 'sp_zeroshot':
        mod.records = [dict(stt=1, stt_goc=None, van_de=None, ma_dang=ma, muc_do=None, ten_dang=None,
                            nguon='Demo', loai_so=None, de_bai=de_bai_mcq, correct='')]
        run_code(mod, u['prompt'])
        mod.tok = tok
        run_code(mod, u['gen'])
        run_code(mod, u['extract'])
        r = mod.res.iloc[0]
        return r['qwen_chon'], r['loi_giai_qwen']
    if u['kind'] == 'ml_group':
        mod.MAX_MODEL_LEN = ml_model_len(mod, ml_template(unit, ma), de_bai_mcq)
        assert mod.MAX_MODEL_LEN <= ENGINE_LEN, (mod.MAX_MODEL_LEN, ENGINE_LEN)
        mod.ALL_RECORDS = {ma: ml}
        run_code(mod, u['loop'])
        mod.run_type(ma)
        r = move(f'/kaggle/working/{ma.lower()}_react_calculator_full90.csv').iloc[0]
        return r['model_chon'], r['full_text']
    if u['kind'] == 'ml_single':
        mod.MAX_MODEL_LEN = ml_model_len(mod, ml_template(unit, ma), de_bai_mcq)
        assert mod.MAX_MODEL_LEN <= ENGINE_LEN, (mod.MAX_MODEL_LEN, ENGINE_LEN)
        mod.records = ml
        mod.OUT_PATH = os.path.join(WORK_DIR, f'{unit}_out.csv')
        run_code(mod, u['loop'])
        r = move(mod.OUT_PATH).iloc[0]
        return r['model_chon'], r['full_text']
    if u['kind'] == 'sp_single':
        mod.records = sp
        mod.OUT_PATH = os.path.join(WORK_DIR, f'{unit}_out.csv')
        run_code(mod, u['loop'])
        r = move(mod.OUT_PATH).iloc[0]
        return r['model_chon'], r['full_text']
    if u['kind'] == 'sp_group':
        unit_dir = os.path.join(WORK_DIR, 'data_' + unit)
        os.makedirs(unit_dir, exist_ok=True)
        mod.DATA_DIR = mod.OUT_DIR = unit_dir
        run_code(mod, u['loop'])                      # defines chay_mot_dang(...)
        json.dump(sp, open(os.path.join(unit_dir, u['data_file'][ma]), 'w', encoding='utf-8'), ensure_ascii=False)
        run_code(mod, u['type_cells'][ma])            # the cell of that dạng: its prompt, then chay_mot_dang(...)
        r = move(os.path.join(unit_dir, u['out_file'][ma])).iloc[0]
        return r['model_chon'], r['full_text']
    raise ValueError(u['kind'])


def giai(de_bai, hien_suy_luan=False):
    t0 = time.time()
    so_dang, tin_cay = xac_dinh_dang(de_bai)
    t = TYPE_BY_NO[so_dang]                      # the prompt is chosen from the PREDICTED dạng only
    cach_giai = 'ReAct-Calculator' if t['cach_giai'] != 'zero-shot' else 'prompt cơ sở (Zero-shot)'
    print('=' * 100)
    print(f'(1) DẠNG BÀI DỰ ĐOÁN: {CANDS[so_dang - 1]}')
    print(f'    Chủ đề: {t["chu_de"]} | độ tin cậy {tin_cay:.4f} | cách giải: {cach_giai} ({time.time() - t0:.0f} giây)')
    print('=' * 100, flush=True)

    t1 = time.time()
    log = io.StringIO()                          # the run log of the original notebook code (per-batch statistics)
    with contextlib.redirect_stdout(log):
        chon, loi_giai = run_unit(t['unit'], t['ma_du_lieu'], to_training_layout(de_bai))
    chon = chon if isinstance(chon, str) and chon else ''
    print('(2) LỜI GIẢI VÀ ĐÁP ÁN DO MÔ HÌNH SINH:')
    print('-' * 100)
    if t['cach_giai'] == 'zero-shot' and '</think>' in loi_giai and not hien_suy_luan:
        loi_giai = loi_giai.split('</think>')[-1].strip()
    print(loi_giai.strip())
    print('-' * 100)
    print(f'    Qwen3-4B sinh trong {time.time() - t1:.0f} giây')
    print('=' * 100)
    print(f'(3) ĐÁP ÁN MÔ HÌNH CHỌN: {chon or "không xác định được"}')
    print('=' * 100)
    return dict(so_dang=so_dang, chon=chon)
'''

MD_DEMO = r'''
## Giải một đề bài

Nhập đề bài (thân đề và bốn phương án, mỗi phương án một dòng) vào `DE_BAI` rồi chạy ô này.
'''

DEMO = r'''
DE_BAI = r"""Có bao nhiêu số phức $z$ thỏa mãn $|z+3i|=\sqrt{13}$ và $\frac{z}{z+2}$ là số thuần ảo?
A. Vô số.
B. $2$
C. $0$
D. $1$"""

ket_qua = giai(DE_BAI)
'''

MD_MORE = r'''
Các đề bài khác lấy từ tập câu hỏi từ đề thi (sao chép vào `DE_BAI` ở ô trên):

```
Cho $a,b>0$, $a\ne1$, $\sqrt a\ne b$ và $\log_a b=2$. Tính $T=\log_{\sqrt a/b}\sqrt[3]{ab}$.
A. $-\frac25$
B. $\frac25$
C. $\frac23$
D. $-\frac23$
```

```
Phương trình $2^{2x-1}=32$ có nghiệm là:
A. $x=3$
B. $x=2$
C. $x=4$
D. $x=1$
```

```
Cho $z_1=3+2i$, $z_2=3-2i$. Phương trình bậc hai có hai nghiệm $z_1,z_2$ là:
A. $z^2+6z-13=0$
B. $z^2+6z+13=0$
C. $z^2-6z+13=0$
D. $z^2-6z-13=0$
```
'''

CELLS = [("markdown", MD_INTRO), ("code", PIP), ("code", FILES.replace("__COMMIT__", COMMIT)),
         ("code", ROUTER.replace("__ROUTER_PY__", ROUTER_PY)), ("markdown", MD_SETUP), ("code", SETUP),
         ("code", ENGINE), ("code", SOLVE_FN), ("markdown", MD_DEMO), ("code", DEMO), ("markdown", MD_MORE)]

nb = {"cells": [], "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                "language_info": {"name": "python"},
                                "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True}},
      "nbformat": 4, "nbformat_minor": 5}
for i, (kind, src) in enumerate(CELLS):
    cell = {"cell_type": kind, "id": f"c{i:02d}", "metadata": {}, "source": src.strip("\n").splitlines(True)}
    if kind == "code":
        cell.update(execution_count=None, outputs=[])
    nb["cells"].append(cell)
os.makedirs(os.path.dirname(NB_OUT), exist_ok=True)
json.dump(nb, open(NB_OUT, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
print("notebook:", NB_OUT)
