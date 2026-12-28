"""Zero-shot của một mô hình trên 171 câu gốc và 93 câu từ đề thi, cùng prompt và cấu hình sinh với Qwen3-4B trong khóa luận."""
import json, os, sys, time
sys.path.insert(0, '/root/cp')
import pandas as pd
from chay import ZERO_SHOT, lay_dap_an
MODEL, OUT, TAP = os.environ['CP_MODEL'], os.environ['ZS_OUT'], os.environ['ZS_TAP'].split(',')
def main():
    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    tep = f"{OUT}/{MODEL.split('/')[-1]}.csv"
    if os.path.exists(tep): print('da co', tep); return
    Q = [q for q in json.load(open('/root/zs/cau_hoi_264.json', encoding='utf-8')) if q['tap'] in TAP]
    tok = AutoTokenizer.from_pretrained(MODEL)
    llm = LLM(model=MODEL, dtype='float16', max_model_len=11264, gpu_memory_utilization=0.90, seed=42)
    vao = [{'prompt_token_ids': tok(tok.apply_chat_template([{'role': 'user', 'content': ZERO_SHOT.replace('{de_bai}', q['de_bai'])}], tokenize=False, add_generation_prompt=True, enable_thinking=True), add_special_tokens=False).input_ids} for q in Q]
    sp = [SamplingParams(temperature=0.6, top_p=0.95, top_k=20, presence_penalty=1.2 if q['chu_de'] == 'ML' else 0.0, max_tokens=9216, seed=42) for q in Q]
    print(MODEL, len(Q), 'cau; dau vao dai nhat', max(len(v['prompt_token_ids']) for v in vao), '; mau:', repr(tok.decode(vao[0]['prompt_token_ids'][-12:])), flush=True)
    t = time.time(); ra = llm.generate(vao, sp); r = []
    for q, o in zip(Q, ra):
        x = o.outputs[0]; c = lay_dap_an(x.text)
        if not c and 'Llama' in MODEL: c = lay_dap_an('</think>' + x.text)      # Llama không có phần suy luận riêng
        r.append(dict(mo_hinh=MODEL.split('/')[-1], tap=q['tap'], id=q['id'], chu_de=q['chu_de'], dap_an=q['dap_an'], chon=c, ket_qua='KXĐ' if not c else 'Đúng' if c == q['dap_an'] else 'Sai', token=len(x.token_ids), ly_do_dung=x.finish_reason, loi_giai=x.text))
    d = pd.DataFrame(r); os.makedirs(OUT, exist_ok=True); d.to_csv(tep, index=False, encoding='utf-8-sig')
    print(f'{(time.time()-t)/60:.1f} phut'); print(pd.crosstab([d.tap, d.chu_de], d.ket_qua).to_string(), flush=True)
if __name__ == '__main__': main()
