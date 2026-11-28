# -*- coding: utf-8 -*-
"""Choose the 30 questions on which the Qwen3-4B router model (Qwen3-4B + router LoRA, merged) is asked to SOLVE.

python scripts/pipeline/select_router_solver_30.py
Output: data/results/router_solver_check/cau_hoi_30.csv  (the plan rows of the pipeline run of 2026-10-16, unchanged)

From the 93 real-world questions, the ones the pipeline run of 2026-10-16 routed to the right dạng AND the original Qwen3-4B
answered correctly; 15 solved with ReAct + Calculator and 15 zero-shot. Inside each group, the questions are taken one per
code unit (ReAct) or one per dạng (zero-shot) in turn, units / dạng in sorted order, questions by id, until 15 are taken, so
the 30 cover as many prompts as possible. Số phức zero-shot questions come first in the zero-shot group (there are only 5).
"""
import os
import sys

import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUN = os.path.join(REPO, "data", "results", "pipeline_realworld", "kaggle_run_20261016", "ket_qua_pipeline_100cau.csv")
Q93 = os.path.join(REPO, "data", "results", "pipeline_realworld", "questions", "cau_hoi_thuc_te_93_cau.csv")
OUT = os.path.join(REPO, "data", "results", "router_solver_check", "cau_hoi_30.csv")


def round_robin(df, key, n):
    groups = [g.sort_values("id") for _, g in sorted(df.groupby(key), key=lambda kv: str(kv[0]))]
    picked, i = [], 0
    while len(picked) < n:
        for g in groups:
            if i < len(g) and len(picked) < n:
                picked.append(g.iloc[i])
        i += 1
    return pd.DataFrame(picked)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    run = pd.read_csv(RUN, encoding="utf-8-sig")
    ids93 = set(pd.read_csv(Q93, encoding="utf-8-sig").id)
    pool = run[run.id.isin(ids93) & run.dung_dang & (run.ket_qua == "Đúng")]
    react = round_robin(pool[pool.cach_giai == "ReAct+Calculator"], "unit", 15)
    zs = pool[pool.cach_giai == "zero-shot"]
    zs_sp = zs[zs.topic == "Số phức"].sort_values("id")
    zs_ml = round_robin(zs[zs.topic != "Số phức"], "dang_dung", 15 - len(zs_sp))
    picked = pd.concat([react, zs_sp, zs_ml]).sort_values("STT")
    cols = ["STT", "id", "topic", "dang_du_doan", "do_tin_cay", "top3", "chu_de_du_doan", "ma_du_lieu", "cach_giai", "unit",
            "de_bai_mcq", "dap_an_dung", "dang_dung", "model_chon", "token", "so_luot_goi_tool", "ly_do_dung", "ket_qua", "loi_giai"]
    picked = picked[cols].rename(columns={"model_chon": "goc_20261016_chon", "token": "goc_20261016_token",
                                          "so_luot_goi_tool": "goc_20261016_tool", "ly_do_dung": "goc_20261016_ly_do_dung",
                                          "ket_qua": "goc_20261016_ket_qua",
                                          "loi_giai": "goc_20261016_loi_giai"})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    picked.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"pool: {len(pool)} ({(pool.cach_giai == 'ReAct+Calculator').sum()} ReAct, {(pool.cach_giai == 'zero-shot').sum()} zero-shot)")
    print(picked.groupby(["cach_giai", "topic"]).size().to_string())
    print("units:", picked.unit.nunique(), "| dạng:", picked.dang_dung.nunique())
    print(picked[["id", "topic", "cach_giai", "unit", "ma_du_lieu", "dang_dung"]].to_string(index=False))


if __name__ == "__main__":
    main()
