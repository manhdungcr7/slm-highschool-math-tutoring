"""Bài toán 1 với các SLM khác (Llama-3.2-3B, DeepSeek-R1-Distill-Qwen-1.5B): tinh chỉnh LoRA cùng dữ liệu và siêu tham số với Qwen3,
rồi chấm 141 nhãn và so sánh argmax tổng với argmax trung bình log xác suất trên ba bộ ngữ liệu."""
import copy, json, math, os, random, time
import numpy as np, torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import LoraConfig, get_peft_model, PeftModel
MH = {'llama_3b': 'unsloth/Llama-3.2-3B-Instruct', 'deepseek_1_5b': 'deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B', 'qwen3_06b': 'Qwen/Qwen3-0.6B', 'qwen3_4b': 'Qwen/Qwen3-4B'}
R, ALPHA, DROPOUT, EPOCHS, LR, BATCH, GOP, MAX_LEN, SEED, LUU = 16, 32, 0.05, 2, 2e-4, 16, 2, 512, 42, 100      # như bản Qwen3
def mau(tok, user):
    """Lời nhắc theo mẫu hội thoại của mô hình; mô hình suy luận thì phần suy luận để trống, như với Qwen3."""
    s = tok.apply_chat_template([{'role': 'user', 'content': user}], tokenize=False, add_generation_prompt=True, enable_thinking=False, date_string='26 Jul 2024')
    return s + '\n</think>\n\n' if s.rstrip().endswith('<think>') else s
def nhan_ids(tok, D): return [tok(c, add_special_tokens=False).input_ids + [tok.eos_token_id] for c in D['nhan']]

def tinh_chinh(ten, D, B, out, quick=False):
    bf = torch.cuda.get_device_capability()[0] >= 8; it_nho = torch.cuda.get_device_properties(0).total_memory < 20e9; lo1 = BATCH // 2 if it_nho else BATCH      # T4: float16, chia nhỏ lô (tổng mỗi bước vẫn 32 cặp)
    if os.path.exists(f'{out}/lora/xong'): print('da co', out); return
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED); tok = AutoTokenizer.from_pretrained(MH[ten]); N = nhan_ids(tok, D)
    vt = {int(c.split(':')[0].split()[1]): i for i, c in enumerate(D['nhan'])}; dau = D['bo']['xac_thuc'][0]['prompt'].split('Đề bài:\n')[0] + 'Đề bài:\n'
    def cap(X, y): return [(p, N[vt[t]]) for p, t in ((tok(mau(tok, dau + x), add_special_tokens=False).input_ids, t) for x, t in zip(X, y))]
    tr, va = cap(*B['train']), cap(*B['val']); dai = [len(a) + len(b) for a, b in tr]; bo = sum(d > MAX_LEN for d in dai); tr = [x for x, d in zip(tr, dai) if d <= MAX_LEN]
    m = AutoModelForCausalLM.from_pretrained(MH[ten], dtype=torch.float32).cuda(); m.config.use_cache = False
    m = get_peft_model(m, LoraConfig(r=R, lora_alpha=ALPHA, lora_dropout=DROPOUT, bias='none', task_type='CAUSAL_LM', target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']))
    m.enable_input_require_grads(); m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False})          # như bản Qwen3, giảm bộ nhớ
    def tinh(lo):
        W = max(len(a) + len(b) for a, b in lo); x = torch.zeros((len(lo), W), dtype=torch.long); k = torch.zeros_like(x); y = torch.full_like(x, -100)
        for i, (a, b) in enumerate(lo): n = len(a) + len(b); x[i, :n] = torch.tensor(a + b); k[i, :n] = 1; y[i, len(a):n] = torch.tensor(b)
        x, k, y = x.cuda(), k.cuda(), y.cuda()
        with torch.autocast('cuda', dtype=torch.bfloat16 if bf else torch.float16):
            h = m.base_model.model.model(input_ids=x, attention_mask=k).last_hidden_state[:, :-1][y[:, 1:] != -100]; lg = m.base_model.model.lm_head(h)
        return torch.nn.functional.cross_entropy(lg.float(), y[:, 1:][y[:, 1:] != -100], reduction='sum')
    lon = BATCH * GOP; tong = math.ceil(len(tr) / lon) * EPOCHS; am = max(1, int(0.03 * tong)); ts = [p for p in m.parameters() if p.requires_grad]
    if quick: tong = 6
    opt = torch.optim.AdamW(ts, lr=LR, weight_decay=0.0); sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: s / am if s < am else 0.5 * (1 + math.cos(math.pi * (s - am) / max(1, tong - am))))
    print(f'{ten}: {len(tr)} cap ({bo} cap dai hon {MAX_LEN} token bi bo), {tong} buoc', flush=True); t0, b, ls = time.time(), 0, 0.; m.train(); nk = []; sc = torch.amp.GradScaler('cuda', enabled=not bf); tam = f'{out}/tam.pt'; da, phut0 = 0, 0.
    if os.path.exists(tam):                                       # chạy tiếp từ lần bị ngắt
        z = torch.load(tam, map_location='cpu', weights_only=False); [p.data.copy_(q) for p, q in zip(ts, z['ts'])]; opt.load_state_dict(z['opt']); sch.load_state_dict(z['sch']); sc.load_state_dict(z['sc']); da, nk, phut0 = z['b'], z['nk'], z['phut']; torch.manual_seed(SEED + da); print('chay tiep tu buoc', da, flush=True)
    for ep in range(EPOCHS):
        o = list(range(len(tr))); random.Random(SEED + ep).shuffle(o)
        for i in range(0, len(o), lon):
            if b >= tong: break
            if b < da: b += 1; continue
            lo = [tr[j] for j in o[i:i + lon]]; nt = sum(len(y) for _, y in lo)
            for k in range(0, len(lo), lo1): l = tinh(lo[k:k + lo1]) / nt; sc.scale(l).backward(); ls += l.item()
            sc.unscale_(opt); torch.nn.utils.clip_grad_norm_(ts, 1.0); sc.step(opt); sc.update(); sch.step(); opt.zero_grad(set_to_none=True); b += 1
            if b % LUU == 0 and not quick: torch.save(dict(ts=[p.detach().cpu() for p in ts], opt=opt.state_dict(), sch=sch.state_dict(), sc=sc.state_dict(), b=b, nk=nk, phut=phut0 + (time.time() - t0) / 60), tam + '.moi'); os.replace(tam + '.moi', tam)
            if b % 20 == 0 or b == tong: g = time.time() - t0; nk.append(dict(buoc=b, loss=ls / (b % 20 or 20))); print(f'buoc {b}/{tong} loss {nk[-1]["loss"]:.4f} {g/60:.1f} phut, con {g/(b-da)*(tong-b)/60:.0f} phut', flush=True); ls = 0.
    phut = phut0 + (time.time() - t0) / 60; m.eval()
    with torch.no_grad(): v = sum(tinh(va[i:i + 16]).item() for i in range(0, len(va), 16)) / sum(len(y) for _, y in va)
    m.save_pretrained(f'{out}/lora'); json.dump(dict(model=MH[ten], cap=len(tr), bo_vi_dai=bo, buoc=tong, phut_huan_luyen=phut, val_loss=v, r=R, alpha=ALPHA, dropout=DROPOUT, lr=LR, epochs=EPOCHS, lo=lon, seed=SEED, nhat_ky=nk), open(f'{out}/lora/thong_tin.json', 'w'), indent=1)
    open(f'{out}/lora/xong', 'w').write('ok'); print('val loss', v, flush=True); os.path.exists(tam) and os.remove(tam); del m, opt; torch.cuda.empty_cache()

def cham(ten, D, lora, out, bo=('ngu_lieu_3', 'xac_thuc', 'ngu_lieu_2', 'ngu_lieu_1'), gioi_han=0, lo=32, khoi=141, top=30, nhanh=True):
    """Tổng log xác suất của 141 nhãn. Trước hết thử chứng minh một nhãn chắc chắn thắng (mọi nhãn khác có cận trên thấp hơn); không được thì chấm đủ."""
    os.makedirs(out, exist_ok=True); tok = AutoTokenizer.from_pretrained(MH[ten]); m = AutoModelForCausalLM.from_pretrained(MH[ten], dtype=torch.float16).cuda(); m = PeftModel.from_pretrained(m, lora).to(torch.float16).eval()
    N = nhan_ids(tok, D); L = len(N); hc = tok(':', add_special_tokens=False).input_ids[0]; n1 = torch.tensor([x.index(hc) + 1 for x in N]); n2 = torch.tensor([len(x) for x in N]); M = int(n2.max())
    ids = torch.zeros((L, M), dtype=torch.long); [ids.__setitem__((i, slice(len(x))), torch.tensor(x)) for i, x in enumerate(N)]
    so = [int(c.split(':')[0].split()[1]) for c in D['nhan']]; vt = {d: i for i, d in enumerate(so)}
    lech = torch.tensor([[next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), -1) for b in N] for a in N])              # vị trí token đầu tiên khác nhau
    @torch.no_grad()
    def thu(cau):
        """Chấm một nhãn cho mỗi câu; trả về kết quả nếu nhãn đó chắc chắn thắng theo cả hai cách chấm, ngược lại None."""
        P = [tok(mau(tok, q['prompt']), add_special_tokens=False).input_ids for q in cau]; g = [vt[q['dang']] for q in cau]; X = [p + N[i] for p, i in zip(P, g)]; W = max(map(len, X))
        x = torch.zeros((len(X), W), dtype=torch.long); k = torch.zeros_like(x); [(x.__setitem__((i, slice(len(a))), torch.tensor(a)), k.__setitem__((i, slice(len(a))), 1)) for i, a in enumerate(X)]
        h = m.base_model.model.model(input_ids=x.cuda(), attention_mask=k.cuda()).last_hidden_state; r = []
        for i, (p, j) in enumerate(zip(P, g)):
            lp = m.base_model.model.lm_head(h[i, len(p) - 1:len(p) - 1 + len(N[j])]).float().log_softmax(-1); c = lp[range(len(N[j])), N[j]].cumsum(0).cpu(); s = c[-1].item(); ok = [a for a in range(L) if a != j]
            q = lech[j][ok]; can = lp[q, ids[ok, q]].cpu() + torch.where(q > 0, c[(q - 1).clamp(min=0)], torch.zeros(len(q)))               # cận trên của tổng log xác suất
            chac = bool((can < s - 1).all() and (can / n2[ok] < s / len(N[j]) - 0.01).all())
            a, b = np.full(L, -np.inf, np.float32), np.full(L, -np.inf, np.float32); a[j], b[j] = c[n1[j] - 1].item(), s; r.append((a, b) if chac else None)
        return r
    @torch.no_grad()
    def du(q):
        p = tok(mau(tok, q['prompt']), add_special_tokens=False, return_tensors='pt').input_ids.cuda(); o = m(input_ids=p, use_cache=True); dau = o.logits[0, -1].float().log_softmax(-1); goc = o.past_key_values
        def tong(chon, dai):
            r = []; W = int(dai[chon].max())
            for i in range(0, len(chon), khoi):
                v = chon[i:i + khoi]; a = ids[v, :W].cuda(); b = (torch.arange(W)[None] < n2[v][:, None]).long().cuda(); c = copy.deepcopy(goc); c.batch_repeat_interleave(len(v))
                lg = m(input_ids=a, attention_mask=torch.cat([torch.ones((len(v), p.shape[1]), dtype=torch.long, device='cuda'), b], 1), past_key_values=c, use_cache=True).logits[:, :-1]
                lp = torch.cat([lg[k:k + 24].float().log_softmax(-1).gather(2, a[k:k + 24, 1:, None]).squeeze(-1) * b[k:k + 24, 1:] for k in range(0, len(v), 24)]); r.append(torch.cat([dau[a[:, 0]][:, None], lp], 1).cumsum(1).cpu()); del lg, c
            return torch.cat(r)[range(len(chon)), dai[chon] - 1]
        s1 = tong(torch.arange(L), n1); s2 = torch.full((L,), -float('inf')); v = torch.topk(s1, top).indices; s2[v] = tong(v, n2)
        v = torch.where(torch.isinf(s2) & ((s1 > s2.max()) | (s1 / n2 > (s2 / n2).max())))[0]
        if len(v): s2[v] = tong(v, n2)
        return s1.numpy(), s2.numpy()
    for b in bo:
        f = f'{out}/{b}.npz'
        if os.path.exists(f): print('da co', f); continue
        cau = D['bo'][b][:gioi_han or None]; t0 = time.time(); r = [None] * len(cau); o = sorted(range(len(cau)), key=lambda i: len(cau[i]['prompt'])); bao = t0
        for i in range(0, len(o), lo) if nhanh else ():
            for j, v in zip(o[i:i + lo], thu([cau[j] for j in o[i:i + lo]])): r[j] = v
        con = [i for i, v in enumerate(r) if v is None]; print(f'{b}: {len(cau) - len(con)}/{len(cau)} cau xong o buoc nhanh, {time.time()-t0:.0f} s', flush=True)
        for n, i in enumerate(con):
            r[i] = du(cau[i])
            if time.time() - bao > 60: bao = time.time(); print(f'{b}: cham du {n+1}/{len(con)}, {bao-t0:.0f} s', flush=True)
        S1, S2 = np.stack([a for a, _ in r]), np.stack([x for _, x in r]); y, c, n = np.array([q['dang'] for q in cau]), np.array(so), n2.numpy()
        np.savez(f + '.tmp.npz', key=np.array([q['key'] for q in cau]), dung=y, so_dang=c, dau=S1, du=S2, n_dau=n1.numpy(), n_du=n); os.replace(f + '.tmp.npz', f)
        print(f'KQ {ten} {b}: tong {(c[S2.argmax(1)] == y).sum()}, trung binh {(c[(S2 / n).argmax(1)] == y).sum()} / {len(y)}, {(time.time()-t0)/60:.1f} phut', flush=True)

if __name__ == '__main__':                       # python slm_khac.py <mô hình> <thư mục kết quả> [--lora thư_mục] [--bo ngu_lieu_1] ; không có --lora thì tinh chỉnh trước
    import argparse
    a = argparse.ArgumentParser(); a.add_argument('ten'); a.add_argument('out'); a.add_argument('--lora'); a.add_argument('--bo', default='ngu_lieu_3,xac_thuc,ngu_lieu_2,ngu_lieu_1'); a.add_argument('--cap', default='du_lieu_bt1.json'); a.add_argument('--quick', action='store_true'); a = a.parse_args()
    D = json.load(open('dau_vao.json', encoding='utf-8')); os.makedirs(a.out, exist_ok=True); nho = torch.cuda.get_device_properties(0).total_memory < 20e9
    if not a.lora: tinh_chinh(a.ten, D, json.load(open(a.cap, encoding='utf-8')), a.out, quick=a.quick)
    cham(a.ten, D, a.lora or a.out + '/lora', a.out, bo=a.bo.split(','), gioi_han=8 if a.quick else 0, lo=8 if nho else 32, khoi=36 if nho else 141); print('XONG')
