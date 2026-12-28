# Additional experiments

Both notebooks download this folder from the repository, so nothing has to be uploaded.

| Notebook | Runs on | Experiments |
|---|---|---|
| `KLTN_Kaggle.ipynb` | Kaggle, GPU T4 x2 | Everything, chosen by the list `PHAN` in the first cell: 1, 4, 5 sampling parameters of ReAct-Calculator (temperature 0.3 / 0.6, presence penalty 0 / 1.2, seeds 42, 1, 2); 2 one prompt setting (guidance + generic example + Calculator); 3 the whole pipeline on the 93 real-world questions with the type predicted by Qwen3-4B; 6 fine-tuned bge-m3; 7, 8 label scoring of the 12860 test questions with the Qwen3-4B and Qwen3-0.6B routers; 9, 10 the same LoRA fine-tuning and scoring for Llama-3.2-3B and DeepSeek-R1-Distill-Qwen-1.5B |
| `KLTN_Colab.ipynb` | Colab, A100, L4 or T4 | The same parts, results saved to Google Drive |

| Folder | What it is |
|---|---|
| `prompt/` | The prompts of every setting (`prompts.json`), the 810 questions of 9 Complex Numbers types, the runner and the Calculators |
| `zero_shot/` | Zero-shot of the compared SLMs (`zero_shot.py`), the 171 + 93 questions (`cau_hoi_264.json`, built by `tao_cau_hoi.py` from `data/`) and `modal_chay.py`, which runs them and the no-prefill run on Modal (A100) |
| `quy_trinh/` | The published pipeline code with the predicted type read from `router_predictions.csv`. A question is solved once per distinct type given by the four fine-tuned SLMs, the two scoring rules and the true label |
| `../../data/results/additional_experiments/` | The results |
| `nhan/` | Label scoring: log-probability of the 141 label strings for each question |
| `bge/` | bge-m3 fine-tuned with a contrastive loss; the type of the nearest training question is the prediction |

## Other files
- `bm25/` — BM25 retrieval for the problem-type task (`python bm25.py`, writes `ket_qua/` in the current folder).
- `kiem_dinh_mcnemar.py` — the McNemar p-values quoted in the thesis, recomputed from the result files.
- `KLTN_ZeroShot_93cau_Colab.ipynb` — Qwen3-4B Zero-shot on the 93 exam questions.
