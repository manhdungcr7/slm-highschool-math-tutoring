# -*- coding: utf-8 -*-
"""Run the timing notebook WITHOUT a GPU, with a fake vLLM, to check the plumbing before Kaggle.

python scripts/timing/dry_run_timing.py

Real: the notebook cells, the code units of the experiments (exec'd verbatim), the Calculator, the prompts, the timing code and the csv
output. Fake: vLLM (canned answers; the ReAct answers call the Calculator twice). The times and the accuracy it prints mean nothing.
Needs transformers (the Qwen3 tokenizer), pandas, sympy, torch.
"""
import json
import os
import shutil
import sys
import tempfile
import types

sys.stdout.reconfigure(encoding="utf-8")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NB = os.path.join(REPO, "experiments", "Timing", "KLTN_DoThoiGian_Baseline_vs_ReAct.ipynb")
BUNDLE = os.path.join(REPO, "data", "timing_bundle")
WORK = tempfile.mkdtemp(prefix="timing_dry_run_")
os.environ["TIMING_BUNDLE_DIR"] = BUNDLE
os.environ["TIMING_OUT_DIR"] = os.path.join(WORK, "timing")
KAGGLE = os.path.abspath("/kaggle/working")
made_kaggle = not os.path.exists(KAGGLE)
os.makedirs(KAGGLE, exist_ok=True)


class SamplingParams:
    def __init__(self, **kw):
        self.kw = kw


class _O:
    def __init__(self, text, stop_reason):
        self.text, self.stop_reason, self.finish_reason = text, stop_reason, "stop"
        self.token_ids = list(range(max(1, len(text) // 4)))


class LLM:
    def __init__(self, **kw):
        print("[fake LLM]", {k: v for k, v in kw.items() if k in ("max_model_len", "tensor_parallel_size", "enforce_eager")})

    def generate(self, prompts, sp, use_tqdm=True):
        outs = []
        for i, p in enumerate(prompts):
            s = sp[i] if isinstance(sp, list) else sp
            for k in ("temperature", "top_p", "top_k", "seed"):
                assert k in s.kw, k
            letter = "ABCD"[len(p) % 4]
            if "<think>\nThought:" not in p:
                outs.append(types.SimpleNamespace(outputs=[_O("<think>\nfake reasoning\n</think>\n\nĐáp án đúng: " + letter, None)]))
                continue
            n_obs = p.split("<|im_start|>assistant\n")[-1].count("Observation:")
            if s.kw.get("stop") is None or n_obs >= 2:
                outs.append(types.SimpleNamespace(outputs=[_O(" all checked.\nFinal Answer: \\boxed{" + letter + "}", None)]))
            else:
                expr = "val_one = 2 + 3" if n_obs == 0 else "Eq(val_one, 5)"
                outs.append(types.SimpleNamespace(outputs=[_O(f" step.\nAction: Calculator\nAction Input: {expr}\n", "Observation:")]))
        return outs


vllm = types.ModuleType("vllm")
vllm.LLM, vllm.SamplingParams = LLM, SamplingParams
sys.modules["vllm"] = vllm

cells = ["".join(c["source"]) for c in json.load(open(NB, encoding="utf-8"))["cells"] if c["cell_type"] == "code"]
g = {"__name__": "__main__", "display": print}          # `display` is an IPython builtin
for i, src in enumerate(cells):
    lines = src.splitlines()
    if any(l.startswith("!pip") for l in lines):                     # installs are skipped
        print(f"--- skip cell {i} (install)")
        continue
    src = "\n".join(l for l in lines if not l.startswith("!"))
    src = src.replace("shutil.make_archive('/kaggle/working/timing_ket_qua'", "shutil.make_archive(os.path.join(os.environ['TIMING_OUT_DIR'], '..', 'zip_dry_run')")
    print(f"--- run cell {i}")
    exec(compile(src, f"<cell{i}>", "exec"), g)
for name in ("baseline", "react"):
    df = g["dfs"][name]
    assert len(df) == 30, (name, len(df))
    assert df.groupby("ma_dang").size().eq(3).all()
    assert df.groupby("ma_dang", sort=False).pos_in_type.apply(list).iloc[0] == [1, 2, 3]
assert (g["dfs"]["react"].calls == 2).all()
print("\nDRY RUN OK (times and accuracy are fake)")
shutil.rmtree(WORK, ignore_errors=True)
zip_path = os.path.join(os.path.dirname(WORK), "zip_dry_run.zip")
if os.path.exists(zip_path):
    os.remove(zip_path)
if made_kaggle:
    for d in (KAGGLE, os.path.dirname(KAGGLE)):
        try:
            os.rmdir(d)
        except OSError:
            print("left in place (not empty):", d)
