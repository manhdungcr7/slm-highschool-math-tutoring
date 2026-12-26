# Additional experiments

Both notebooks download this folder from the repository, so nothing has to be uploaded.

| Notebook | Runs on | Experiments |
|---|---|---|
| `KLTN_Kaggle.ipynb` | Kaggle, GPU T4 x2 | Sampling parameters of ReAct-Calculator (temperature 0.3 / 0.6, presence penalty 0 / 1.2, three seeds); one prompt setting (guidance + generic example + Calculator); the whole pipeline on the 93 real-world questions with the type predicted by Qwen3-4B |
| `KLTN_Colab.ipynb` | Colab, A100 or L4 | Fine-tuned bge-m3 retrieval; label scoring of the 12860 test questions with the two Qwen3 routers |

| Folder | What it is |
|---|---|
| `prompt/` | The prompts of every setting (`prompts.json`), the 810 questions of 9 Complex Numbers types, the runner and the Calculators |
| `quy_trinh/` | The published pipeline code with the predicted type read from `router_predictions.csv`. A question is solved once per distinct type given by the two scoring rules (sum and mean of the label log-probability over all 141 labels) |
| `nhan/` | Label scoring: log-probability of the 141 label strings for each question |
| `bge/` | bge-m3 fine-tuned with a contrastive loss; the type of the nearest training question is the prediction |
