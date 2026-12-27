# DeepSeek-R1-Distill-Qwen-1.5B router adapter, 141 types (the router of the thesis)

LoRA adapter on `deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B`. r = 16, alpha = 32, dropout 0.05 on `q,k,v,o,gate,up,down_proj`;
2 epochs, 768 steps, batch 32, learning rate 2e-4, seed 42, 12266 training and 423 validation pairs, about 16 minutes on one
A100. The loss is computed on the label string and the end token only. `training_log.json` holds the settings and the loss.

For a question, every one of the 141 label strings "Dạng N: description" is scored by its **mean** log-probability per token
(end token included) and the best one is the predicted type.

| Set | Questions | Correct |
|---|---|---|
| 1. Changed numbers (with 170 source questions) | 12860 | 12860 (100%) |
| 2. Reworded | 2070 | 2070 (100%) |
| 3. Exam questions | 93 | 87 (93.5%) |

Scoring again (the tokenizer is the one of the base model). The script expects the adapter in `<out>/lora` or given by `--lora`:

```bash
cd experiments/Additional-Experiments/nhan
python slm_khac.py deepseek_1_5b out --lora ../../../models/router_lora_deepseek_1_5b_141 --cap ../bge/du_lieu_bt1.json
```

Training again: the same command without `--lora`.
