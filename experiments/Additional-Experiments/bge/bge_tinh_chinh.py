"""Dense vector: tinh chỉnh bge-m3 bằng hàm mất mát tương phản (hai đề cùng dạng thì gần nhau, khác dạng thì xa nhau),
rồi lấy dạng của đề huấn luyện có embedding gần nhất. Cùng dữ liệu và cách chia với các phương pháp khác của bài toán 1.
    modal run bge_tinh_chinh.py --quick      |  modal run --detach bge_tinh_chinh.py
    modal volume get bt1-bge full ./ket_qua_bge --force"""
import json, os, time, random
def huan_luyen(data, out, model='BAAI/bge-m3', epochs=2, quick=False, n_dang=32, n_moi=2, lr=1e-5, nhiet=0.02, seed=42):
    import numpy as np, pandas as pd, torch, torch.nn.functional as F
    from transformers import AutoTokenizer, AutoModel, get_linear_schedule_with_warmup
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'; D = json.load(open(data, encoding='utf-8')); os.makedirs(out, exist_ok=True)
    Xtr, ytr = D['train']; Xva, yva = D['val']; sets = D['sets']
    if quick: Xtr, ytr = Xtr[:1500], ytr[:1500]; sets = {k: [v[:200] for v in s] for k, s in sets.items()}
    tok = AutoTokenizer.from_pretrained(model); m = AutoModel.from_pretrained(model, torch_dtype=torch.float32).to(dev)
    m.gradient_checkpointing_enable(); amp = dict(device_type=dev, dtype=torch.float16 if dev == 'cuda' else torch.bfloat16, enabled=dev == 'cuda')
    def vec(texts):
        b = tok(texts, padding=True, truncation=True, max_length=512, return_tensors='pt').to(dev)
        with torch.autocast(**amp): h = m(**b).last_hidden_state[:, 0]
        return F.normalize(h.float(), dim=-1)
    @torch.no_grad()
    def ma_hoa(texts, bs=64):
        m.eval(); o = sorted(range(len(texts)), key=lambda i: len(texts[i])); r = [None] * len(texts)
        for i in range(0, len(o), bs):
            for j, v in zip(o[i:i+bs], vec([texts[j] for j in o[i:i+bs]]).cpu()): r[j] = v
        return torch.stack(r).to(dev)
    ytr_a = np.array(ytr)
    def cham(kho, X, y):
        q = ma_hoa(X); p = np.concatenate([ytr_a[(q[i:i+256] @ kho.T).argmax(1).cpu().numpy()] for i in range(0, len(q), 256)]); return p, p == np.array(y)
    nhom = {}
    for i, t in enumerate(ytr): nhom.setdefault(t, []).append(i)
    nhom = {k: v for k, v in nhom.items() if len(v) >= n_moi}; n_dang = min(n_dang, len(nhom)); buoc = len(Xtr) // (n_dang * n_moi) * epochs
    if quick: buoc = 10
    opt = torch.optim.AdamW(m.parameters(), lr=lr); sch = get_linear_schedule_with_warmup(opt, buoc // 10, buoc); sc = torch.amp.GradScaler(enabled=dev == 'cuda')
    t0 = time.time(); m.train(); tong = 0.
    for b in range(1, buoc + 1):
        lo = [(i, k) for k in random.sample(sorted(nhom), n_dang) for i in random.sample(nhom[k], n_moi)]
        z = vec([Xtr[i] for i, _ in lo]); y = torch.tensor([k for _, k in lo], device=dev); toi = torch.eye(len(y), dtype=torch.bool, device=dev)
        s = (z @ z.T / nhiet).masked_fill(toi, -1e9); cung = (y[:, None] == y[None]) & ~toi
        loss = -(F.log_softmax(s, 1) * cung).sum(1).div(cung.sum(1)).mean()
        sc.scale(loss).backward(); sc.unscale_(opt); torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0); sc.step(opt); sc.update(); sch.step(); opt.zero_grad(set_to_none=True)
        tong += loss.item()
        if b % 20 == 0 or b == buoc: print(f'buoc {b}/{buoc} loss {tong / (20 if b % 20 == 0 else b % 20):.4f} {(time.time()-t0)/60:.1f} phut', flush=True); tong = 0.
    phut = (time.time() - t0) / 60; kho = ma_hoa(Xtr)
    kq = dict(model=model, epochs=epochs, buoc=buoc, lr=lr, nhiet=nhiet, lo=n_dang * n_moi, phut_huan_luyen=phut, val_acc=float(cham(kho, Xva, yva)[1].mean()))
    for n, (k, X, y) in sets.items():
        p, d = cham(kho, X, y); kq[n] = dict(n=len(y), dung=int(d.sum()), ti_le=float(d.mean())); print(n, kq[n], flush=True)
        pd.DataFrame(dict(key=k, dang_dung=y, du_doan=p, dung=d)).to_csv(f'{out}/bge_tinh_chinh_{n}.csv', index=False, encoding='utf-8-sig')
    json.dump(kq, open(f'{out}/bge_tinh_chinh.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print(kq)
if __name__ == '__main__' and os.environ.get('THU'):
    huan_luyen('du_lieu_bt1.json', 'thu', model=os.environ['THU'], quick=True)
elif __name__ == '__main__' and os.environ.get('BGE_OUT'):      # chạy trực tiếp trên máy có GPU (Colab)
    huan_luyen('du_lieu_bt1.json', os.environ['BGE_OUT'], quick=os.environ.get('BGE_QUICK') == '1')
else:
    import modal
    from pathlib import Path
    app = modal.App('kltn-bt1-bge'); vol = modal.Volume.from_name('bt1-bge', create_if_missing=True)
    image = modal.Image.debian_slim(python_version='3.12').pip_install('torch', 'transformers', 'sentencepiece', 'pandas', 'numpy').add_local_file(Path(__file__).parent / 'du_lieu_bt1.json', '/root/d.json')
    @app.function(image=image, gpu='T4', cpu=4, memory=16384, timeout=4 * 3600, volumes={'/vol': vol})
    def chay(quick: bool = False):
        huan_luyen('/root/d.json', '/vol/quick' if quick else '/vol/full', quick=quick); vol.commit()
    @app.local_entrypoint()
    def main(quick: bool = False): 
        if quick:
            chay.remote(quick)
        else:                                              # chạy trên máy chủ, không phụ thuộc terminal (cần --detach)
            c = chay.spawn(quick)
            print('Da gui len Modal, co the tat may:', c.object_id)
