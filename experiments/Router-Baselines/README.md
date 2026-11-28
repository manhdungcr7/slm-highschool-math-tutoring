# Router: comparison with classic text classifiers

Five classic text classifiers trained on the router data, to compare with the Qwen3 routers (LoRA). They are baselines only,
not part of the method.

| # | Method | Family |
|---|---|---|
| 1 | TF-IDF + Multinomial Naive Bayes | machine learning, probabilistic |
| 2 | TF-IDF + Linear SVM | machine learning, linear |
| 3 | TextCNN (Kim, 2014; word vectors learned from scratch) | deep learning, convolutional |
| 4 | BiLSTM (max pooling over time) | deep learning, recurrent |
| 5 | XLM-RoBERTa-base (fine-tuned, up to 512 tokens) | deep learning, pretrained multilingual Transformer encoder |

| File | What it is |
|---|---|
| `KLTN_router_baselines_Kaggle.ipynb` | The Kaggle notebook (one T4). Written by `scripts/router/build_baselines_kaggle.py`; edit that script, not the notebook |
| `baselines_cells.py` | The code cells as one script (local dry run) |
| `results/bang_so_sanh.csv` | Main table: every method, mean and sample standard deviation (columns `ĐLC`) over the seeds |
| `results/bang_tung_seed.csv` | Every run |
| `results/mcnemar_so_voi_qwen3_4b.csv` | Exact McNemar test of every run against Qwen3-4B on the 93 questions and benchmark v2 |
| `results/theo_dang_benchmark_v2.csv` | Benchmark v2, correct answers out of 90 per type (mean over the seeds) |
| `results/predictions/` | The prediction of every question, every run |
| `results/phan_tich.txt` | Output of `scripts/router/analyze_baselines.py` (error analysis below) |

## Setup

Same data as the routers: the 141 types (Dạng 122 removed), the same split (3 pairs of every type held out, seed 42, the one
pair longer than 512 Qwen tokens dropped: 12266 training / 423 validation pairs), the same evaluation sets (test set 12860,
93 real-world questions in the pipeline layout, benchmark v2 2070). Settings chosen on the validation pairs only (Naive Bayes
alpha, SVM C, the best epoch). TextCNN, BiLSTM and XLM-RoBERTa: 3 seeds (42, 43, 44). The Qwen3 rows are computed from their
published predictions. The data is downloaded from this repository at commit `7ddd4da` and checked by its git hash.

## Results

| Method | Test set | 93 real-world | Benchmark v2 | Training |
|---|---|---|---|---|
| TF-IDF + Naive Bayes | 99.28% | 64.52% | 100% | 0.1 min |
| TF-IDF + Linear SVM | 99.95% | 65.59% | 100% | 1.3 min |
| TextCNN (3 seeds) | 99.99 ± 0.01% | 66.31 ± 3.10% | 95.02 ± 1.93% | 0.7 min |
| BiLSTM (3 seeds) | 99.98 ± 0.01% | 74.91 ± 4.07% | 97.60 ± 1.38% | 1.6 min |
| XLM-RoBERTa-base (3 seeds) | 99.37 ± 0.44% | 59.50 ± 2.71% | 98.05 ± 0.47% | 15.3 min |
| Qwen3-0.6B + LoRA | 100% | 82.80% | 93.19% | 168 min |
| Qwen3-4B + LoRA | 100% | 91.40% | 97.39% | 307 min |

McNemar against Qwen3-4B: on the 93 questions Qwen3-4B is better than every method in every run (p < 0.05; the closest is
BiLSTM seed 42, p ≈ 0.035). On benchmark v2 Naive Bayes and the SVM are better (54 questions right only for them, 0 only for
Qwen3-4B, p < 0.001); TextCNN is worse in 2 of 3 seeds; BiLSTM and XLM-RoBERTa depend on the seed.

## Error analysis (`scripts/router/analyze_baselines.py`)

- Benchmark v2 rewrites the wording and keeps the four options of every v1 question (100%). An SVM trained on the formulas
  only gets 2064/2070 v2 questions right, on the words only 1125/2070: the formulas, unchanged, are enough for TF-IDF.
- 54 of the 93 real-world questions write LaTeX in the style exported by MathType (`{\log _2}\left( {x - 5} \right)`). On
  the other 39 the SVM gets 38 right (Qwen3-4B 39); on these 54 the SVM gets 23 (Qwen3-4B 46). In the training split 1410 of
  12266 questions are in that style and they belong to 21 types (Dạng 49: 71 of 87), so `\left` acts as a cue of those
  types: 10 of the 32 SVM errors are predicted as Dạng 49.
- With the LaTeX of every question written one way, the SVM goes from 61 to 68/93 (23 to 31 of the 54): the notation explains
  part of the gap, not all of it.
