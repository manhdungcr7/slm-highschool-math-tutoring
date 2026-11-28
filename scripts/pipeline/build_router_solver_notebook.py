# -*- coding: utf-8 -*-
"""Build the Kaggle notebook that asks the Qwen3-4B ROUTER model (Qwen3-4B + router LoRA, merged) to solve 30 questions,
beside the original Qwen3-4B, with everything else as in the pipeline run.

python scripts/pipeline/build_router_solver_notebook.py
Output: experiments/Router-Solver-Check/KLTN_router_model_giai_toan_30cau.ipynb

Purpose: only to observe how a model fine-tuned for type classification answers when it is asked to solve.
- Questions: data/results/router_solver_check/cau_hoi_30.csv (scripts/pipeline/select_router_solver_30.py): 15 ReAct +
  15 zero-shot, all routed right and answered right by the original Qwen3-4B in the pipeline run of 2026-10-16.
- The routing of that run is kept (no router step): every question uses the same prompt and code as in that run.
- The solving code is the pipeline's, taken verbatim from scripts/pipeline/pipeline_cells.py (SETUP, ENGINE, SOLVE): the
  code of every dạng's final experiment notebook, its prompt (md5 checked), Calculator, ReAct loop, sampling parameters,
  answer extraction. The only change is the model given to the vLLM engine.
- Only the router model is run; it is compared with the answers and full solutions of the original Qwen3-4B in the
  pipeline run of 2026-10-16 (kept in cau_hoi_30.csv). The solving runs in its own process.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline_cells as PC  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, "experiments", "Router-Solver-Check", "KLTN_router_model_giai_toan_30cau.ipynb")
DATA_COMMIT_REF = "HEAD"      # the commit that holds cau_hoi_30.csv (must be pushed before the notebook is run)
FILES = {   # local name: repo path (hash read from git at DATA_COMMIT_REF)
    "pipeline_units.json": "data/pipeline_bundle/pipeline_units.json",
    "cau_hoi_30.csv": "data/results/router_solver_check/cau_hoi_30.csv",
    "router_lora_4b/adapter_config.json": "models/router_lora_qwen3_4b/adapter_config.json",
}
ADAPTER_LFS = ("router_lora_4b/adapter_model.safetensors", "models/router_lora_qwen3_4b/adapter_model.safetensors",
               "d1bf4823158672dfc99d61f3544586074b80d8d75b3e603f47696cb14ac29c6e")

MD = r'''# Mô hình xác định dạng (Qwen3-4B + LoRA) được yêu cầu giải toán: 30 câu

Mục đích: **quan sát** mô hình đã tinh chỉnh cho việc xác định dạng trả lời thế nào khi được yêu cầu giải toán, so với
Qwen3-4B gốc.

- **30 câu** trong 93 câu thực tế: 15 câu giải bằng ReAct + Calculator, 15 câu zero-shot; tất cả đều được xác định đúng dạng
  và được Qwen3-4B gốc giải đúng trong lần chạy pipeline ngày 2026-10-16.
- **Giữ nguyên mọi thiết lập của pipeline**: mỗi câu dùng đúng dạng đã được định tuyến trong lần chạy đó, đúng prompt (kiểm tra
  md5), Calculator, vòng lặp ReAct, tham số sinh và cách trích đáp án của notebook thí nghiệm cuối cùng của dạng đó (mã chép
  nguyên văn từ pipeline). **Chỉ thay mô hình** trong engine vLLM.
- Mô hình được chạy: `qwen3_4b_router_lora`, tức Qwen3-4B gộp (merge) adapter LoRA xác định dạng
  (`models/router_lora_qwen3_4b`). Để so sánh, dùng đáp án và lời giải của Qwen3-4B gốc trong lần chạy pipeline ngày
  2026-10-16 (đi kèm trong `cau_hoi_30.csv`).
- Dữ liệu, mã các dạng và adapter tự tải từ GitHub (commit cố định, có kiểm tra mã băm): không cần gắn Dataset.

## Cách chạy

1. **Settings**: Accelerator = **GPU T4 x2**; **Internet = On**.
2. **Save Version → Save & Run All (Commit)**.
3. Kết quả trong **Output**: `router_solver_ket_qua.zip`, gồm `so_sanh_30_cau.csv` (mỗi câu một dòng: đáp án, đúng/sai, số
   token, số lần gọi công cụ, lý do dừng của mô hình đã tinh chỉnh và của Qwen3-4B gốc ngày 2026-10-16),
   `loi_giai_2_mo_hinh.csv` (toàn văn lời giải của hai mô hình đặt cạnh nhau), `bao_cao.txt`, và thư mục kết quả gốc.
'''

CONFIG = r'''
import os, re, sys, json, time, hashlib, shutil, subprocess, urllib.request
import pandas as pd

RUN_MODELS = ['qwen3_4b_router_lora']     # Qwen3-4B gốc: dùng kết quả của lần chạy pipeline ngày 2026-10-16
REPO = 'manhdungcr7/slm-highschool-math-tutoring'
COMMIT = '__COMMIT__'
RAW = f'https://raw.githubusercontent.com/{REPO}/{COMMIT}/'
LFS = f'https://media.githubusercontent.com/media/{REPO}/{COMMIT}/'
BUNDLE_DIR = '/tmp/router_solver_bundle'
MERGED_DIR = '/tmp/qwen3_4b_router_lora_merged'
OUT_DIR = '/kaggle/working/router_solver'
os.makedirs(BUNDLE_DIR, exist_ok=True); os.makedirs(OUT_DIR, exist_ok=True)
FILES = __FILES__     # local name: (url, kind of hash, hash)


def file_hash(path, kind):
    data = open(path, 'rb').read()
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() if kind == 'git' else hashlib.sha256(data).hexdigest()


for name, (url, kind, h) in FILES.items():
    path = os.path.join(BUNDLE_DIR, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not (os.path.exists(path) and file_hash(path, kind) == h):
        for attempt in range(3):
            try:
                urllib.request.urlretrieve(url, path); break
            except Exception as e:
                print('retry', name, repr(e)[:80]); time.sleep(5)
    assert file_hash(path, kind) == h, f'{name} is not the expected version'
    print(f'{os.path.getsize(path):>13,}  {name}')

plan = pd.read_csv(os.path.join(BUNDLE_DIR, 'cau_hoi_30.csv'), encoding='utf-8-sig')
assert len(plan) == 30 and (plan.goc_20261016_ket_qua == 'Đúng').all() and (plan.dang_du_doan == plan.dang_dung).all()
print(plan.groupby(['cach_giai', 'topic']).size().to_string())
MODELS = {'qwen3_4b_router_lora': MERGED_DIR, 'qwen3_4b_goc': 'Qwen/Qwen3-4B'}
'''

MERGE = r'''
# Gộp adapter vào Qwen3-4B trong một tiến trình con, trên CPU (tiến trình chính không khởi tạo CUDA: mã Số phức cần fork
# trước khi CUDA khởi tạo). Gộp ở float32 rồi lưu float16, kèm tokenizer và generation_config của Qwen3-4B gốc.
MERGE_PY = r"""
import sys, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
ADAPTER, OUT = sys.argv[1:3]
tok = AutoTokenizer.from_pretrained('Qwen/Qwen3-4B')
model = AutoModelForCausalLM.from_pretrained('Qwen/Qwen3-4B', dtype=torch.float32)
model = PeftModel.from_pretrained(model, ADAPTER).merge_and_unload().eval()
# kiểm tra adapter đã được gộp: mô hình phải trả lời theo mẫu "Dạng N: ..." cho câu hỏi xác định dạng
q = ('Hãy xác định dạng bài của đề bài sau. Chỉ trả lời đúng một dòng theo mẫu "Dạng N: mô tả dạng bài", trong đó N là số '
     'thứ tự của dạng.\n\nĐề bài:\nGiải phương trình $\\log_4(x-1) = 3$.\nA. $x = 63$.\nB. $x = 65$.\nC. $x = 80$.\nD. $x = 82$.')
ids = tok.apply_chat_template([{'role': 'user', 'content': q}], add_generation_prompt=True, enable_thinking=False, return_tensors='pt')
with torch.no_grad():
    out = model.generate(ids if torch.is_tensor(ids) else ids['input_ids'], max_new_tokens=12, do_sample=False)
gen = tok.decode(out[0][(ids if torch.is_tensor(ids) else ids['input_ids']).shape[1]:], skip_special_tokens=True)
print('router check (expected "Dạng 1: ..."):', repr(gen))
assert gen.strip().startswith('Dạng 1:'), 'the merged model does not answer like the router'
model.to(torch.float16).save_pretrained(OUT, safe_serialization=True)
tok.save_pretrained(OUT)
print('saved', OUT)
"""
if not os.path.exists(os.path.join(MERGED_DIR, 'config.json')):
    open('/tmp/merge_router.py', 'w', encoding='utf-8').write(MERGE_PY)
    t0 = time.time()
    r = subprocess.run([sys.executable, '/tmp/merge_router.py', os.path.join(BUNDLE_DIR, 'router_lora_4b'), MERGED_DIR],
                       env=dict(os.environ, CUDA_VISIBLE_DEVICES=''))
    assert r.returncode == 0, 'merge failed (see the log above)'
    print(f'merged in {(time.time() - t0) / 60:.1f} min')
print(sorted(os.listdir(MERGED_DIR)))
'''

HEADER = r'''
import os, re, sys, json, glob, time, types, shutil, hashlib, subprocess
import pandas as pd
BUNDLE_DIR = os.environ['RS_BUNDLE_DIR']
WORK_DIR = os.environ['RS_WORK_DIR']
RAW_DIR = os.path.join(WORK_DIR, 'raw')
os.makedirs(RAW_DIR, exist_ok=True)
PIPE = json.load(open(os.path.join(BUNDLE_DIR, 'pipeline_units.json'), encoding='utf-8'))
TYPE_BY_NO = {t['so_dang']: t for t in PIPE['types']}
UNITS = PIPE['units']
# the plan of the pipeline run of 2026-10-16 (same dạng, unit, question text, STT)
plan = pd.read_csv(os.path.join(BUNDLE_DIR, 'cau_hoi_30.csv'), encoding='utf-8-sig')
print('solver model:', os.environ['SOLVER_MODEL'], '|', len(plan), 'questions')
'''

SAVE = r'''
res = plan.copy()
for k in ('model_chon', 'token', 'so_luot_goi_tool', 'ly_do_dung', 'loi_giai'):
    res[k] = res['STT'].map(lambda s: OUTPUTS[s][k])
res['ket_qua'] = ['Không xác định' if c == '' else ('Đúng' if c == d else 'Sai') for c, d in zip(res['model_chon'], res['dap_an_dung'])]
res.to_csv(os.path.join(WORK_DIR, 'ket_qua.csv'), index=False, encoding='utf-8-sig')
print(res.groupby('cach_giai').ket_qua.value_counts().to_string())
'''

DRIVER = r'''
SOLVE_PY = __SOLVE_PY__
open('/tmp/router_solver_run.py', 'w', encoding='utf-8').write(SOLVE_PY)
for name in RUN_MODELS:
    work = os.path.join(OUT_DIR, name)
    if os.path.exists(os.path.join(work, 'ket_qua.csv')):
        print(name, 'already done'); continue
    print('=' * 80, '\n', name, MODELS[name], '\n', '=' * 80, flush=True)
    t0 = time.time()
    proc = subprocess.Popen([sys.executable, '-u', '/tmp/router_solver_run.py'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=dict(os.environ, SOLVER_MODEL=MODELS[name], RS_BUNDLE_DIR=BUNDLE_DIR, RS_WORK_DIR=work))
    for line in proc.stdout:
        print(line, end='')
    assert proc.wait() == 0, f'{name} failed (see the log above)'
    print(f'{name} done in {(time.time() - t0) / 60:.1f} min', flush=True)
'''

COMPARE = r'''
THINK_END = '</think>'
res = {n: pd.read_csv(os.path.join(OUT_DIR, n, 'ket_qua.csv'), encoding='utf-8-sig', keep_default_na=False) for n in RUN_MODELS}
cmp = plan[['STT', 'id', 'topic', 'cach_giai', 'unit', 'ma_du_lieu', 'dang_dung', 'dap_an_dung',
            'goc_20261016_chon', 'goc_20261016_ket_qua', 'goc_20261016_token', 'goc_20261016_tool']].copy()
sols = cmp[['STT', 'id', 'cach_giai', 'unit', 'dap_an_dung']].copy()
sols['goc_20261016_loi_giai'] = plan.set_index('STT').loc[cmp.STT, 'goc_20261016_loi_giai'].values
for n, r in res.items():
    r = r.set_index('STT').loc[cmp.STT]
    text = r['loi_giai'].astype(str)
    cmp[f'{n}_chon'] = r['model_chon'].values
    cmp[f'{n}_ket_qua'] = r['ket_qua'].values
    cmp[f'{n}_token'] = r['token'].values
    cmp[f'{n}_tool'] = r['so_luot_goi_tool'].values
    cmp[f'{n}_ly_do_dung'] = r['ly_do_dung'].values
    # simple marks to help reading the answers: an answer in the router's format, the end of the thinking block
    cmp[f'{n}_co_mau_Dang_N'] = text.str.contains(r'Dạng \d+:', regex=True).values
    cmp[f'{n}_dong_think'] = text.str.contains(THINK_END, regex=False).values
    sols[f'{n}_loi_giai'] = text.values
cmp.to_csv(os.path.join(OUT_DIR, 'so_sanh_30_cau.csv'), index=False, encoding='utf-8-sig')
sols.to_csv(os.path.join(OUT_DIR, 'loi_giai_2_mo_hinh.csv'), index=False, encoding='utf-8-sig')

lines = []
def out(s=''):
    print(s); lines.append(str(s))
out('Qwen3-4B gốc ngày 2026-10-16: 30/30 đúng (tiêu chí chọn câu).')
for k, g in cmp.groupby('cach_giai'):
    out(f"{'qwen3_4b_goc_20261016':22s} {k:18s} token trung vị {int(g.goc_20261016_token.median())} | "
        f"gọi công cụ trung bình {g.goc_20261016_tool.mean():.1f}")
for n in RUN_MODELS:
    for k, g in cmp.groupby('cach_giai'):
        vc = g[f'{n}_ket_qua'].value_counts().to_dict()
        out(f"{n:22s} {k:18s} {vc} | token trung vị {int(pd.to_numeric(g[f'{n}_token']).median())} | "
            f"gọi công cụ trung bình {pd.to_numeric(g[f'{n}_tool']).mean():.1f} | có mẫu 'Dạng N:' {int(g[f'{n}_co_mau_Dang_N'].sum())} | "
            f"đóng </think> {int(g[f'{n}_dong_think'].sum())}/{len(g)}")
    out(f"{n:22s} lý do dừng: {cmp[f'{n}_ly_do_dung'].value_counts().to_dict()}")
out()
show = ['id', 'cach_giai', 'unit', 'dap_an_dung', 'goc_20261016_chon', 'goc_20261016_token', 'goc_20261016_tool'] + [f'{n}_{c}' for n in RUN_MODELS for c in ('chon', 'token', 'tool')]
out(cmp[show].to_string(index=False))
open(os.path.join(OUT_DIR, 'bao_cao.txt'), 'w', encoding='utf-8').write('\n'.join(lines))
print('\nSaved:', shutil.make_archive('/kaggle/working/router_solver_ket_qua', 'zip', OUT_DIR))
'''


def git(*a):
    return subprocess.check_output(["git", "-C", REPO, *a], text=True).strip()


def build_solve_py():
    """The script each model runs in its own process: the pipeline's SETUP, ENGINE and SOLVE cells, model from the env."""
    engine = PC.ENGINE
    old = "MODEL, SEED = 'Qwen/Qwen3-4B', 42"
    assert engine.count(old) == 1
    engine = engine.replace(old, "MODEL, SEED = os.environ['SOLVER_MODEL'], 42          # the only change: the solver model")
    solve_py = "\n".join([HEADER, PC.SETUP, engine, PC.SOLVE, SAVE])
    compile(solve_py, "solve", "exec")
    return solve_py


def main():
    commit = git("rev-parse", DATA_COMMIT_REF)
    files = {name: (f"https://raw.githubusercontent.com/manhdungcr7/slm-highschool-math-tutoring/{commit}/{path}", "git",
                    git("rev-parse", f"{commit}:{path}")) for name, path in FILES.items()}
    name, path, sha = ADAPTER_LFS
    files[name] = (f"https://media.githubusercontent.com/media/manhdungcr7/slm-highschool-math-tutoring/{commit}/{path}", "sha256", sha)

    solve_py = build_solve_py()

    config = CONFIG.replace("__COMMIT__", commit).replace("__FILES__", json.dumps(files, indent=4, ensure_ascii=False))
    assert "'''" not in solve_py and not solve_py.endswith("\\"), "the solving code cannot be embedded in a raw string"
    driver = DRIVER.replace("__SOLVE_PY__", "r'''" + solve_py + "'''")
    cells = [("markdown", MD), ("code", PC.PIP), ("code", config), ("code", MERGE), ("code", driver), ("code", COMPARE)]
    for kind, src in cells[2:]:
        compile(src, "cell", "exec")
    nb = dict(nbformat=4, nbformat_minor=5,
              metadata=dict(kernelspec=dict(name="python3", display_name="Python 3", language="python"),
                            language_info=dict(name="python"),
                            kaggle=dict(accelerator="nvidiaTeslaT4", isInternetEnabled=True, isGpuEnabled=True)),
              cells=[dict(cell_type=k, metadata={}, source=s.strip().splitlines(keepends=True),
                          **({} if k == "markdown" else dict(execution_count=None, outputs=[]))) for k, s in cells])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(nb, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("written", OUT, "| data commit", commit)


if __name__ == "__main__":
    main()
