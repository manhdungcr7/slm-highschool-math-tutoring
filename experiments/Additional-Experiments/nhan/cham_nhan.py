"""Chấm điểm cả 141 chuỗi nhãn cho mỗi đề bài bằng mô hình đã tinh chỉnh LoRA (không huấn luyện lại).
Lưu tổng log xác suất và số token của phần "Dạng N:" và của chuỗi đầy đủ (kèm token kết thúc), rồi so sánh các cách chấm bằng phan_tich.py.
Cách tính giữ như bản đã công bố: float16, LoRA không gộp, mẫu hội thoại với phần suy luận để trống."""
import copy, json, os, time
import numpy as np, torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel
THEM = []      # số nhãn phải chấm thêm ở mỗi câu
def cham(goc, lora, dau_vao, out, bo=None, gioi_han=0, dtype=torch.float16, khoi=141, top=0, moi_phan=0):
    # top > 0: chấm "Dạng N:" cho mọi dạng, chuỗi đầy đủ chỉ cho top dạng đứng đầu (các dạng khác nhận -inf); moi_phan > 0: lưu từng phần để chạy tiếp khi bị ngắt
    D = json.load(open(dau_vao, encoding='utf-8')); os.makedirs(out, exist_ok=True); dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    tok = AutoTokenizer.from_pretrained(goc); m = AutoModelForCausalLM.from_pretrained(goc, dtype=dtype).to(dev)
    m = PeftModel.from_pretrained(m, lora).to(dtype).eval()
    nhan = [tok(c + '<|im_end|>', add_special_tokens=False).input_ids for c in D['nhan']]; hai_cham = tok(':', add_special_tokens=False).input_ids[0]
    n_dau = torch.tensor([x.index(hai_cham) + 1 for x in nhan]); n_du = torch.tensor([len(x) for x in nhan]); N, M = len(nhan), max(map(len, nhan))
    ids = torch.full((N, M), tok.pad_token_id or 0); msk = torch.zeros((N, M), dtype=torch.long)
    for i, x in enumerate(nhan): ids[i, :len(x)] = torch.tensor(x); msk[i, :len(x)] = 1
    ids, msk = ids.to(dev), msk.to(dev)
    @torch.no_grad()
    def mot(user):
        p = tok(tok.apply_chat_template([{'role': 'user', 'content': user}], tokenize=False, add_generation_prompt=True, enable_thinking=False), add_special_tokens=False, return_tensors='pt').input_ids.to(dev)
        o = m(input_ids=p, use_cache=True); dau = torch.log_softmax(o.logits[0, -1].float(), -1); goc_c = o.past_key_values
        def tong(chon, dai):                                  # tổng log xác suất của dai[i] token đầu của các nhãn được chọn
            r = []; W = int(dai[chon].max())
            for i in range(0, len(chon), khoi):
                h = chon[i:i+khoi].to(dev); a, b = ids[h, :W], msk[h, :W]; c = copy.deepcopy(goc_c); c.batch_repeat_interleave(len(h))
                lg = m(input_ids=a, attention_mask=torch.cat([torch.ones((len(h), p.shape[1]), dtype=torch.long, device=dev), b], 1), past_key_values=c, use_cache=True).logits[:, :-1]
                lp = torch.cat([lg[k:k+24].float().log_softmax(-1).gather(2, a[k:k+24, 1:, None]).squeeze(-1) * b[k:k+24, 1:] for k in range(0, len(h), 24)])
                r.append(torch.cat([dau[a[:, 0]][:, None], lp], 1).cumsum(1).cpu()); del lg, c
            return torch.cat(r)[range(len(chon)), dai[chon] - 1], torch.cat(r)
        tat = torch.arange(N)
        if not top:
            s, cum = tong(tat, n_du); return cum[range(N), n_dau - 1].numpy(), s.numpy()
        s1, _ = tong(tat, n_dau); q = torch.topk(s1, top).indices; s2 = torch.full((N,), -float('inf')); s2[q] = tong(q, n_du)[0]
        # log xác suất chuỗi đầy đủ <= log xác suất phần "Dạng N:", nên nhãn có cận trên thua nhãn tốt nhất thì không cần chấm; kết quả vẫn đúng như chấm đủ 141 nhãn
        them = torch.where(torch.isinf(s2) & ((s1 > s2.max()) | (s1 / n_du > (s2 / n_du).max())))[0]; THEM.append(len(them))
        if len(them): s2[them] = tong(them, n_du)[0]
        return s1.numpy(), s2.numpy()
    def luu(f, cau, r):
        np.savez(f + '.tmp.npz', key=np.array([q['key'] for q in cau]), dung=np.array([q['dang'] for q in cau]), so_dang=np.array([int(c.split(':')[0].split()[1]) for c in D['nhan']]),
                 dau=np.stack([a for a, _ in r]), du=np.stack([b for _, b in r]), n_dau=n_dau.numpy(), n_du=n_du.numpy()); os.replace(f + '.tmp.npz', f)
    for ten in bo or D['bo']:
        f = f'{out}/{ten}.npz'
        if os.path.exists(f): print('da co', f); continue
        cau = D['bo'][ten][:gioi_han or None]; t0 = time.time(); B = moi_phan or len(cau); phan = []
        for s in range(0, len(cau), B):
            g = f if B >= len(cau) else f'{out}/{ten}_phan_{s}.npz'; phan.append(g)
            if os.path.exists(g): continue
            r = []
            for i, q in enumerate(cau[s:s+B], s):
                r.append(mot(q['prompt']))
                if i % 200 == 199: print(ten, i + 1, '/', len(cau), f'{time.time()-t0:.0f} s', flush=True)
            luu(g, cau[s:s+B], r)
        if len(phan) > 1:
            z = [np.load(g) for g in phan]; np.savez(f, **{k: z[0][k] if k in ('so_dang', 'n_dau', 'n_du') else np.concatenate([x[k] for x in z]) for k in z[0].files})
        if THEM: print('nhan cham them trung binh', np.mean(THEM))
        print('xong', ten, len(cau), f'{(time.time()-t0)/60:.1f} phut', flush=True)
if __name__ == '__main__':
    import argparse
    a = argparse.ArgumentParser(); [a.add_argument(x) for x in ('goc', 'lora', 'dau_vao', 'out')]; a.add_argument('--bo'); a.add_argument('--top', type=int, default=0); a.add_argument('--gioi_han', type=int, default=0); a.add_argument('--moi_phan', type=int, default=0); a.add_argument('--khoi', type=int, default=141)
    a = a.parse_args(); cham(a.goc, a.lora, a.dau_vao, a.out, bo=a.bo.split(',') if a.bo else None, top=a.top, gioi_han=a.gioi_han, moi_phan=a.moi_phan, khoi=a.khoi)
