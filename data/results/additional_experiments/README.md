# Results of the additional experiments (December 2026)

`summary.csv` has one line per setting. Answers are extracted by `lay_dap_an` in `experiments/Additional-Experiments/prompt/chay.py`.

| Folder | Content |
|---|---|
| `classification/` | Predicted type of every question, for four fine-tuned SLMs with two scoring rules (`du_doan_tong`: sum of the label log-probability, `du_doan_trung_binh`: mean per token), BM25 and fine-tuned bge-m3 |
| `prompt_settings/` | Qwen3-4B, 810 questions of 9 Complex Numbers types, temperature 0.6, no presence penalty, seed 42. `solutions.zip` has the full solutions |
| `sampling_parameters/` | ReAct-Calculator on the same 810 questions with other temperatures and presence penalties. Temperature 0.6 without penalty is `prompt_settings/react_calculator.csv`. `zero_shot_t0.6_p1.2_s42.csv` is Zero-shot with the penalty |
| `model_selection/` | Three other SLMs, and Qwen3-4B Zero-shot, on 90 questions (10 per type), temperature 0.6, presence penalty 1.2, seed 42. ReAct-Calculator of Qwen3-4B on these questions is part of `sampling_parameters/t0.6_p1.2_s42.csv` |
| `zero_shot_models/` | Zero-shot of six SLMs on the 171 source questions (`tap` = `goc_171`); DeepSeek and Llama also on the 93 exam questions (`de_thi_93`). Temperature 0.6, presence penalty 1.2 (Exponents and Logarithms) / 0 (Complex Numbers), seed 42. Qwen3-4B on the 93 questions is `full_pipeline/zero_shot_93_questions.csv` |
| `no_prefill/` | ReAct-Calculator of Qwen3-4B on the 810 questions, temperature 0.3, presence penalty 1.2, seed 42, without the prefilled `Thought:` (`\r\n` line breaks, see below) |
| `full_pipeline/` | The 93 exam questions. `predicted_types.csv` has the type given by each router (`dang_dung` is the true type), `solutions_by_question_and_type.csv` the Qwen3-4B solution for each question and type. `zero_shot_93_questions.csv`: Qwen3-4B Zero-shot on the same questions, without the type |

Names of the prompt settings: `huong_dan` = solving guidance, `vi_du` = worked example of the same type, `vi_du_chung` = generic
worked example, `cong_cu` = Calculator (with the generic example unless stated), `react_calculator` = guidance, example of the same
type and Calculator.

In these runs the questions of `prompt_settings`, `sampling_parameters` and `model_selection` had `\r\n` line breaks, while the main
runs (`so_phuc/`, 810/810 at temperature 0.3 and presence penalty 1.2) had `\n`. `chay.py` now always uses `\n`, as do the two Qwen3-4B Zero-shot files at penalty 1.2.
