# The router model asked to solve (observation, 30 questions)

Asks the Qwen3-4B router model (Qwen3-4B + the type-classification LoRA of `models/router_lora_qwen3_4b`, merged) to
**solve** maths questions, beside the original Qwen3-4B, to observe how a model fine-tuned for type classification answers.

| File | What it is |
|---|---|
| `KLTN_router_model_giai_toan_30cau.ipynb` | The Kaggle notebook (2 x T4). Written by `scripts/pipeline/build_router_solver_notebook.py`; edit that script, not the notebook |

- **Questions:** `data/results/router_solver_check/cau_hoi_30.csv` (`scripts/pipeline/select_router_solver_30.py`): 30 of
  the 93 real-world questions, 15 solved with ReAct + Calculator (15 code units) and 15 zero-shot (5 Số phức, 10
  Mũ-Logarit), all routed to the right dạng and answered right by the original Qwen3-4B in the pipeline run of 2026-10-16.
- **Settings:** the routing of that run is kept; the solving code is the pipeline's (`SETUP`, `ENGINE`, `SOLVE` of
  `scripts/pipeline/pipeline_cells.py`, verbatim): the prompt (md5 checked), Calculator, ReAct loop, sampling parameters and
  answer extraction of every dạng's final experiment notebook. The only change is the model given to the vLLM engine.
- **Models:** only the merged router model is run (in its own process). It is compared with the answers and full
  solutions of the original Qwen3-4B in the pipeline run of 2026-10-16, kept in `cau_hoi_30.csv`. The merge runs on the CPU
  in float32 and is saved in float16; before saving, the merged model must answer a type question as `Dạng 1: ...`.
- **Output:** `router_solver_ket_qua.zip`: `so_sanh_30_cau.csv` (per question: answer, right or wrong, tokens, tool calls,
  stop reason of the router model and of the original Qwen3-4B on 2026-10-16), `loi_giai_2_mo_hinh.csv` (the full
  answers of both, side by side), `bao_cao.txt`.
- **Check without GPU:** `python scripts/pipeline/dry_run_router_solver.py` (fake vLLM; checks the plumbing only).
