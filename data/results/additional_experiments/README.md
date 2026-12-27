# Results of the additional experiments (December 2026)

`summary.csv` has one line per setting. Answers are extracted by `lay_dap_an` in `experiments/Additional-Experiments/prompt/chay.py`.

| Folder | Content |
|---|---|
| `classification/` | Predicted type of every question, for four fine-tuned SLMs with two scoring rules (`du_doan_tong`: sum of the label log-probability, `du_doan_trung_binh`: mean per token), BM25 and fine-tuned bge-m3 |
| `prompt_settings/` | Qwen3-4B, 810 questions of 9 Complex Numbers types, temperature 0.6, no presence penalty, seed 42. `solutions.zip` has the full solutions |
| `sampling_parameters/` | ReAct-Calculator on the same 810 questions with other temperatures and presence penalties. Temperature 0.6 without penalty is `prompt_settings/react_calculator.csv` |
| `model_selection/` | Three other SLMs on 90 questions (10 per type), temperature 0.6, presence penalty 1.2, seed 42 |
| `full_pipeline/` | The 93 exam questions. `predicted_types.csv` has the type given by each router (`dang_dung` is the true type), `solutions_by_question_and_type.csv` the Qwen3-4B solution for each question and type |

Names of the prompt settings: `huong_dan` = solving guidance, `vi_du` = worked example of the same type, `vi_du_chung` = generic
worked example, `cong_cu` = Calculator (with the generic example unless stated), `react_calculator` = guidance, example of the same
type and Calculator.

In these runs the questions of `prompt_settings`, `sampling_parameters` and `model_selection` had `\r\n` line breaks, while the main
runs (`so_phuc/`, 810/810 at temperature 0.3 and presence penalty 1.2) had `\n`. `chay.py` now always uses `\n`.
