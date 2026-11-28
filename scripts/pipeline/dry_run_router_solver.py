# -*- coding: utf-8 -*-
"""Run the solving script of the router-solver notebook WITHOUT a GPU, with a fake vLLM, to check the plumbing.

python scripts/pipeline/dry_run_router_solver.py

Real: the 30 planned questions, the code units of their dạng (exec'd verbatim), the Calculators, the loops, the saving and
the comparison cell. Fake: vLLM (canned answers, as in dry_run_pipeline.py). The answers it prints are meaningless.
"""
import json
import os
import shutil
import sys
import tempfile
import types

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
REPO = os.path.dirname(os.path.dirname(HERE))
BUNDLE = tempfile.mkdtemp(prefix="router_solver_bundle_")
OUT_DIR = tempfile.mkdtemp(prefix="router_solver_out_")
shutil.copy(os.path.join(REPO, "data", "pipeline_bundle", "pipeline_units.json"), BUNDLE)
shutil.copy(os.path.join(REPO, "data", "results", "router_solver_check", "cau_hoi_30.csv"), BUNDLE)
KAGGLE = os.path.abspath("/kaggle/working")
made_kaggle = not os.path.exists(KAGGLE)
os.makedirs(KAGGLE, exist_ok=True)

import transformers  # noqa: E402

_tok = transformers.AutoTokenizer.from_pretrained("Qwen/Qwen3-0.6B")
transformers.AutoTokenizer.from_pretrained = staticmethod(lambda *a, **k: _tok)
exec(open(os.path.join(HERE, "dry_run_pipeline.py"), encoding="utf-8").read().split("# ---- fake vllm ----")[1]
     .split("# ---- fake router output")[0].replace("import transformers  # noqa: E402", "")
     .replace('_tok = transformers.AutoTokenizer.from_pretrained("Qwen/Qwen3-0.6B")', "")
     .replace("transformers.AutoTokenizer.from_pretrained = staticmethod(lambda *a, **k: _tok)", ""), globals())

import build_router_solver_notebook as B  # noqa: E402

solve_py = B.build_solve_py()
for name in ("qwen3_4b_router_lora", "qwen3_4b_goc"):
    os.environ.update(SOLVER_MODEL=name, RS_BUNDLE_DIR=BUNDLE, RS_WORK_DIR=os.path.join(OUT_DIR, name))
    exec(compile(solve_py, "<solve>", "exec"), {"__name__": "__main__"})

import pandas as pd  # noqa: E402

g = dict(os=os, pd=pd, shutil=shutil, OUT_DIR=OUT_DIR, RUN_MODELS=["qwen3_4b_router_lora", "qwen3_4b_goc"],
         plan=pd.read_csv(os.path.join(BUNDLE, "cau_hoi_30.csv"), encoding="utf-8-sig"))
exec(compile(B.COMPARE.replace("'/kaggle/working/router_solver_ket_qua'", "os.path.join(OUT_DIR, '..', 'rs_zip_dry')"),
             "<compare>", "exec"), g)
print("\nDRY RUN OK (the answers are fake)")
for p in (BUNDLE, OUT_DIR):
    shutil.rmtree(p, ignore_errors=True)
z = os.path.join(os.path.dirname(OUT_DIR), "rs_zip_dry.zip")
if os.path.exists(z):
    os.remove(z)
if made_kaggle:
    for d in (KAGGLE, os.path.dirname(KAGGLE)):
        try:
            os.rmdir(d)
        except OSError:
            print("left in place (not empty):", d)
