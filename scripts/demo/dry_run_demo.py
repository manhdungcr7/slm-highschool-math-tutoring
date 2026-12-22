# -*- coding: utf-8 -*-
"""Run the demo notebook WITHOUT a GPU (fake vLLM, fake router) to check that every code unit runs on one question.

python scripts/demo/dry_run_demo.py

The fake vLLM is the one of scripts/pipeline/dry_run_pipeline.py. The router is replaced by a function that returns,
in turn, one dạng of each code unit. The answers it prints are fake; this only checks the plumbing.
"""
import json
import os
import shutil
import subprocess
import sys
import types

sys.stdout.reconfigure(encoding="utf-8")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NB = os.path.join(REPO, "demo", "KLTN_Demo_Kaggle.ipynb")
KAGGLE = os.path.abspath("/kaggle/working")
made_kaggle = not os.path.exists(KAGGLE)
WORK = os.path.join(KAGGLE, "demo")
os.makedirs(os.path.join(WORK, "router_lora"), exist_ok=True)
# the files as GitHub serves them (LF line endings), so that the md5 checks of the notebook pass
for repo_path, local in [("data/pipeline_bundle/pipeline_units.json", "pipeline_units.json"),
                         ("data/pipeline_bundle/router_candidates.json", "router_candidates.json"),
                         ("models/router_lora/adapter_config.json", "router_lora/adapter_config.json"),
                         ("models/router_lora/adapter_model.safetensors", "router_lora/adapter_model.safetensors")]:
    data = subprocess.run(["git", "-C", REPO, "show", "HEAD:" + repo_path], capture_output=True, check=True).stdout
    open(os.path.join(WORK, local), "wb").write(data)

src = open(os.path.join(REPO, "scripts", "pipeline", "dry_run_pipeline.py"), encoding="utf-8").read()
fake = src[src.index("# ---- fake vllm ----"):src.index("# ---- fake router output")]
exec(compile(fake, "<fake vllm>", "exec"), globals())

cells = ["".join(c["source"]) for c in json.load(open(NB, encoding="utf-8"))["cells"] if c["cell_type"] == "code"]
g = {"__name__": "__main__"}
for i, s in enumerate(cells):
    if "!pip" in s:
        print(f"--- skip cell {i}")
        continue
    if "ket_qua = giai(DE_BAI)" in s:
        break
    print(f"--- run cell {i}")
    exec(compile(s, f"<cell{i}>", "exec"), g)

first_type = {}
for t in g["PIPE"]["types"]:
    first_type.setdefault(t["unit"], t["so_dang"])
queue = list(first_type.values())
g["xac_dinh_dang"] = lambda de_bai: (queue.pop(0), 0.9)
DE_BAI = "Có bao nhiêu số phức $z$ thỏa mãn $|z+3i|=\\sqrt{13}$ và $\\frac{z}{z+2}$ là số thuần ảo?\nA. Vô số.\nB. $2$\nC. $0$\nD. $1$"
n = len(queue)
for k in range(n):
    r = g["giai"](DE_BAI)
    assert r["chon"] in "ABCD" and r["chon"], r
print(f"\nDRY RUN OK: {n} code units each solved one question")

shutil.rmtree(WORK, ignore_errors=True)
if made_kaggle:
    for d in (KAGGLE, os.path.dirname(KAGGLE)):
        try:
            os.rmdir(d)
        except OSError:
            print("left in place (not empty):", d)
