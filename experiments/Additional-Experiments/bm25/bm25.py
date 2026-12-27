"""BM25 (Robertson và cộng sự): xếp hạng các đề bài huấn luyện theo đề bài cần xác định dạng, lấy dạng của các đề đứng đầu."""
import re, json, time, os
import numpy as np, pandas as pd, scipy.sparse as sp
from collections import Counter
from du_lieu import load
T = re.compile(r'\\[A-Za-z]+|\w+|[^\w\s]')      # cùng cách tách từ với các phương pháp TF-IDF
toks = lambda t: T.findall(t.lower())
(Xtr, ytr), (Xva, yva), SETS = load()
ytr = np.array(ytr); t0 = time.time()
V, r, c, d = {}, [], [], []
D = [toks(t) for t in Xtr]
for i, w in enumerate(D):
    for a, n in Counter(w).items(): r.append(i); c.append(V.setdefault(a, len(V))); d.append(n)
TF = sp.csr_matrix((np.array(d, float), (r, c)), (len(D), len(V)))
L = np.array([len(w) for w in D], float); N = len(D)
df = np.bincount(TF.indices, minlength=len(V)); idf = np.log(1 + (N - df + .5) / (df + .5))
def index(k1, b):
    m = TF.tocoo(); w = idf[m.col] * m.data * (k1 + 1) / (m.data + k1 * (1 - b + b * L[m.row] / L.mean()))
    return sp.csr_matrix((w, (m.row, m.col)), TF.shape).T.tocsr()
def query(texts):
    rr, cc, dd = [], [], []
    for i, t in enumerate(texts):
        for a, n in Counter(toks(t)).items():
            if a in V: rr.append(i); cc.append(V[a]); dd.append(n)
    return sp.csr_matrix((dd, (rr, cc)), (len(texts), len(V)), dtype=float)
def rank(I, texts, K=20, bs=256):
    out_i, out_s, Q = [], [], query(texts)
    for s in range(0, len(texts), bs):
        S = (Q[s:s+bs] @ I).toarray(); o = np.argsort(-S, axis=1, kind='stable')[:, :K]
        out_i.append(o); out_s.append(np.take_along_axis(S, o, 1))
    return np.vstack(out_i), np.vstack(out_s)
def vote(o, s, k):
    res = []
    for a, b in zip(ytr[o[:, :k]], s[:, :k]):
        h = {}
        for t, v in zip(a, b): h[int(t)] = h.get(int(t), 0) + v
        res.append(max(h, key=h.get))
    return res
best = None
for k1, b in [(1.2, .75)]:                       # giá trị khuyến nghị
    o, s = rank(index(k1, b), Xva)
    for k in (1,):                              # dạng của đề đứng đầu
        acc = np.mean(np.array(vote(o, s, k)) == yva)
        print(f'k1={k1} b={b} k={k}: xac thuc {100*acc:.2f}%')
        if best is None or acc > best[0]: best = (acc, k1, b, k)
acc, k1, b, k = best; print('chon', best, f'{time.time()-t0:.0f}s')
I = index(k1, b); os.makedirs('ket_qua', exist_ok=True); out = {'k1': k1, 'b': b, 'k': k, 'val_acc': acc}
for name, (key, X, y) in SETS.items():
    o, s = rank(I, X); p = vote(o, s, k); y = np.array(y)
    hit = {f'top{j}': float(np.mean([(yy in ytr[a[:j]]) for yy, a in zip(y, o)])) for j in (1, 5, 10, 20)}
    out[name] = {'n': len(y), 'dung': int((np.array(p) == y).sum()), 'ti_le': float((np.array(p) == y).mean()), 'dang_dung_nam_trong': hit}
    print(name, out[name])
    pd.DataFrame({'key': key, 'dang_dung': y, 'du_doan': p, 'dung': np.array(p) == y}).to_csv(f'ket_qua/bm25_{name}.csv', index=False, encoding='utf-8-sig')
json.dump(out, open('ket_qua/bm25.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
