# -*- coding: utf-8 -*-
"""Write the Kaggle notebook that trains five classic text classifiers on the router data, for comparison with the
Qwen3 routers.

python build_baselines_kaggle.py
Output: experiments/Router-Baselines/KLTN_router_baselines_Kaggle.ipynb
        experiments/Router-Baselines/baselines_cells.py   (the code cells as one script, for a local dry run)

Methods: TF-IDF + Multinomial Naive Bayes, TF-IDF + Linear SVM, TextCNN, BiLSTM, XLM-RoBERTa-base (fine-tuned).
Same data as the routers: the 141 dạng (Dạng 122 left out), the same training / validation split (3 pairs of every type
kept out, seed 42, the one pair longer than 512 Qwen tokens dropped: 12266 / 423), the same three evaluation sets
(test set 12860, 93 real-world questions in the pipeline layout, benchmark v2 2070). Settings are chosen on the
validation pairs only. The Qwen3-0.6B / Qwen3-4B rows of the comparison are computed from their published predictions.
"""
import json
import os

from common import REPO

OUT_DIR = os.path.join(REPO, "experiments", "Router-Baselines")
COMMIT = "7ddd4da"   # filled in below with the full hash

MD = r'''# Mô-đun xác định dạng: so sánh với các phương pháp phân lớp kinh điển

Huấn luyện 5 phương pháp phân lớp văn bản trên **cùng dữ liệu** của bộ định tuyến Qwen3, chấm trên **cùng ba tập**, để so
sánh với Qwen3-0.6B và Qwen3-4B (LoRA). Các phương pháp này chỉ là **mốc so sánh**, không thuộc giải pháp.

| # | Phương pháp | Nhóm |
|---|---|---|
| 1 | TF-IDF + Naive Bayes (Multinomial) | Học máy, mô hình xác suất |
| 2 | TF-IDF + Linear SVM | Học máy, mô hình tuyến tính |
| 3 | TextCNN (Kim, 2014; vector từ học từ đầu) | Học sâu, mạng tích chập |
| 4 | BiLSTM (gộp cực đại theo thời gian) | Học sâu, mạng hồi quy |
| 5 | XLM-RoBERTa-base (tinh chỉnh, tối đa 512 token) | Học sâu, Transformer mã hóa tiền huấn luyện đa ngôn ngữ |

**Dữ liệu (giống hệt bộ định tuyến):** 141 dạng (bỏ Dạng 122); 12266 câu huấn luyện, 423 câu kiểm định (mỗi dạng 3 câu,
seed 42, bỏ cùng 1 cặp dài hơn 512 token như notebook Qwen). Tham số của mỗi phương pháp chỉ được chọn trên 423 câu kiểm
định.

| Tập đánh giá | Số câu |
|---|---|
| Tập kiểm tra | 12860 |
| Câu thực tế từ Internet | 93 (trình bày đề như pipeline) |
| Bộ dữ liệu phiên bản thứ 2 | 2070 (23 dạng Số phức) |

Thước đo: độ chính xác, macro-F1 (trên các dạng có trong tập), thời gian huấn luyện, thời gian dự đoán mỗi câu, số tham số.
TextCNN, BiLSTM và XLM-RoBERTa chạy với **3 seed** (42, 43, 44), báo trung bình ± độ lệch chuẩn; Naive Bayes và SVM cho cùng
kết quả ở mọi lần chạy nên chạy một lần. **Kiểm định McNemar** (dạng chính xác, theo phân phối nhị thức) so sánh từng phương
pháp, ở từng seed, với Qwen3-4B trên 93 câu Internet và bộ dữ liệu v2.
Dữ liệu tự tải từ GitHub (commit cố định, có kiểm tra mã băm): không cần gắn Dataset.

## Cách chạy

1. **Settings**: Accelerator = **GPU T4 x2** (dùng 1 GPU); **Internet = On**.
2. Chạy thử: đặt `QUICK_TEST = True`, **Run All** (vài phút: ít dữ liệu, 1 epoch).
3. Chạy thật: `QUICK_TEST = False`, **Save Version → Save & Run All (Commit)** (ước tính 3–5 giờ, phần lớn là 3 lần tinh chỉnh XLM-RoBERTa).
4. Kết quả trong **Output**, thư mục `results/`: `bang_so_sanh.csv` (bảng chính, trung bình ± độ lệch chuẩn),
   `bang_tung_seed.csv` (từng lần chạy), `mcnemar_so_voi_qwen3_4b.csv`, `theo_dang_benchmark_v2.csv`, `summary.json`, và
   `predictions/<phương pháp>[_seed<s>]_<tập>.csv`.
'''

CELLS = []

CELLS.append(r'''# ================= Cấu hình =================
QUICK_TEST = False        # True: ít dữ liệu, 1 epoch, chỉ để kiểm tra notebook chạy được
METHODS = ['naive_bayes', 'linear_svm', 'textcnn', 'bilstm', 'xlm_roberta']
BERT_MODEL = 'FacebookAI/xlm-roberta-base'
SEED = 42                 # Naive Bayes, SVM, and the data split
SEEDS = [42, 43, 44]      # TextCNN, BiLSTM, XLM-RoBERTa: one run per seed

import os, sys, json, csv, re, time, hashlib, random, math, pickle, urllib.request
from collections import Counter, defaultdict
QUICK_TEST = os.environ.get('BASE_QUICK', str(int(QUICK_TEST))) == '1'
METHODS = os.environ.get('BASE_METHODS', ','.join(METHODS)).split(',')
if QUICK_TEST:
    SEEDS = SEEDS[:2]
WORK = '/kaggle/working' if os.path.isdir('/kaggle/working') else os.environ.get('BASE_OUT', './router_baselines')
DATA = '/tmp/router_base_data' if os.path.isdir('/kaggle/working') else os.path.join(WORK, 'data')
RES = os.path.join(WORK, 'results' + ('_quick' if QUICK_TEST else ''))
for d in (DATA, RES, os.path.join(RES, 'predictions')):
    os.makedirs(d, exist_ok=True)
import numpy as np, pandas as pd, torch
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'

def set_seed(s=SEED):
    random.seed(s); np.random.seed(s); torch.manual_seed(s); torch.cuda.manual_seed_all(s)
set_seed()
print('device:', DEVICE, torch.cuda.get_device_name(0) if DEVICE == 'cuda' else '', '| quick test:', QUICK_TEST, '| methods:', METHODS)''')

CELLS.append(r'''# ------------------------------------------------------------------ download (fixed commit, checked by git hash)
REPO = 'manhdungcr7/slm-highschool-math-tutoring'
COMMIT = '__COMMIT__'
RAW = f'https://raw.githubusercontent.com/{REPO}/{COMMIT}/'
FILES = {   # local name: (path in the repo, git blob hash)
    'finetune_router.jsonl': ('data/router_train/kaggle_bundle_v3/finetune_router.jsonl', '80e65d755380c47595906479b9ef4d21b10b220c'),
    'eval_set.jsonl': ('data/router_train/kaggle_bundle_v3/eval_set.jsonl', 'a30dda736eccc1b809bb295eef130f259df5f36d'),
    'candidates.json': ('data/router_train/kaggle_bundle_v3/candidates.json', '75b57b65e9fa19dc6e6d9895fab15bb8c49f9308'),
    'benchmark_v2.csv': ('so_phuc/data/questions/benchmark_so_phuc_v2_23dang_2070cau.csv', 'f624e77751d1302c4a94ae32ec95a450d9ec4645'),
    'realworld_93.csv': ('data/results/pipeline_realworld/questions/cau_hoi_thuc_te_93_cau.csv', 'ebefb7e289d05a90f3852fb95434c38d14a0cd01'),
    # published predictions of the two Qwen3 routers (for the comparison rows)
    'q06_test.csv': ('models/router_lora/training_run_v3/router_eval_predictions.csv', '3ae94fd5bd90084585cb56b961184a9ea8c37099'),
    'q06_realworld93.csv': ('data/results/pipeline_realworld/kaggle_run_20261016/router_predictions.csv', '9cfef8084dc5b34ffa079d7de77bb0a569191723'),
    'q06_benchmark_v2.csv': ('experiments/Router-Benchmark-v2/results/router_v2_ket_qua_2070_cau.csv', 'cea60c8c45dc67e1706ffa6476392c00268cf78c'),
    'q4_test.csv': ('experiments/Router-Finetune-4B/results/qwen3_4b/test_predictions.csv', '9bf38d3694b5e0788f7474440bd186e611509d48'),
    'q4_realworld93.csv': ('experiments/Router-Finetune-4B/results/qwen3_4b/realworld93_predictions.csv', '27fa776bbc3d70ef3d8fdce9d3bbd6cf843d74c7'),
    'q4_benchmark_v2.csv': ('experiments/Router-Finetune-4B/results/qwen3_4b/benchmark_v2_predictions.csv', '508a779ec1943574851889d8cb774831f66ceb12'),
}

def git_hash(path):
    data = open(path, 'rb').read()
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()

for name, (rel, h) in FILES.items():
    path = os.path.join(DATA, name)
    if not (os.path.exists(path) and git_hash(path) == h):
        for attempt in range(3):
            try:
                urllib.request.urlretrieve(RAW + rel, path); break
            except Exception as e:
                print('retry', name, repr(e)[:80]); time.sleep(5)
    assert git_hash(path) == h, f'{name} is not the expected version'
    print(f'{os.path.getsize(path):>11,}  {name}')''')

CELLS.append(r'''# ------------------------------------------------------------------ data: the split of the Qwen3 routers
def read_jsonl(path):
    with open(path, encoding='utf-8') as f:
        return [json.loads(l) for l in f if l.strip()]

SEP = 'Đề bài:\n'
REMOVED = {122}
def type_of(completion):
    return int(re.match(r'Dạng (\d+):', completion).group(1))

CANDS = [c for c in json.load(open(os.path.join(DATA, 'candidates.json'), encoding='utf-8')) if type_of(c) not in REMOVED]
train_all = [r for r in read_jsonl(os.path.join(DATA, 'finetune_router.jsonl')) if r['completion'] in set(CANDS)]
assert len(CANDS) == 141 and len(train_all) == 12690

# the same split as the router notebook: 3 pairs of every type kept out (random.Random(42)), then the training rows shuffled
by_type = {}
for r in train_all:
    by_type.setdefault(type_of(r['completion']), []).append(r)
rng = random.Random(42)
train_rows, val_rows = [], []
for n, rs in sorted(by_type.items()):
    rs = rs[:]; rng.shuffle(rs)
    val_rows += rs[:3]
    train_rows += rs[3:]
rng.shuffle(train_rows)

# the router notebook drops the training pairs of 512 Qwen tokens or more (1 pair): the same pair is dropped here
from transformers import AutoTokenizer
qtok = AutoTokenizer.from_pretrained('Qwen/Qwen3-0.6B')
def qwen_len(r):
    p = qtok.apply_chat_template([{'role': 'user', 'content': r['prompt']}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    return len(qtok(p, add_special_tokens=False).input_ids) + len(qtok(r['completion'] + '<|im_end|>', add_special_tokens=False).input_ids)
train_rows = [r for r in train_rows if qwen_len(r) < 512]
assert (len(train_rows), len(val_rows)) == (12266, 423), (len(train_rows), len(val_rows))   # 12267 before the long pair is dropped

def to_training_layout(q):
    """The step the pipeline applies before the router: the stem, a blank line, one option per line (text unchanged)."""
    parts = re.split(r'(?:^|\n|\s)(?=[A-D]\.\s)', q.strip())
    stem, opts = parts[0].strip(), [p.strip() for p in parts[1:]]
    if len(opts) != 4:
        return q.strip()
    fixed = []
    for o in opts:
        o = o.rstrip(';').rstrip()
        fixed.append(o if o.endswith('.') else o + '.')
    return stem + '\n\n' + '\n'.join(fixed)

X_tr = [r['prompt'].split(SEP, 1)[1] for r in train_rows]; y_tr = [type_of(r['completion']) for r in train_rows]
X_va = [r['prompt'].split(SEP, 1)[1] for r in val_rows];   y_va = [type_of(r['completion']) for r in val_rows]
test = read_jsonl(os.path.join(DATA, 'eval_set.jsonl'))
rw = pd.read_csv(os.path.join(DATA, 'realworld_93.csv'), encoding='utf-8-sig')
bench = pd.read_csv(os.path.join(DATA, 'benchmark_v2.csv'), encoding='utf-8-sig')
assert len(test) == 12860 and len(rw) == 93 and len(bench) == 2070
q4v2 = pd.read_csv(os.path.join(DATA, 'q4_benchmark_v2.csv'), encoding='utf-8-sig')
v2_label = dict(zip(q4v2.stt, q4v2.so_dang))      # the label used in the Qwen3-4B evaluation (the type of the v1 question)
SETS = {   # name: (keys, texts, labels)
    'test': ([str(r['id']) for r in test], [r['de_bai'] for r in test], [int(r['so_dang']) for r in test]),
    'realworld93': (list(rw.id), [to_training_layout(q) for q in rw.question_markdown_latex], [int(n) for n in rw.dang_dung]),
    'benchmark_v2': ([str(s) for s in bench.stt], list(bench.de_bai), [int(v2_label[s]) for s in bench.stt]),
}
V2_TYPE = dict(zip([str(s) for s in bench.stt], bench.ma_dang_bai_bao))
if QUICK_TEST:
    X_tr, y_tr = X_tr[:2000], y_tr[:2000]
    SETS = {k: tuple(v[::max(1, len(vals[0]) // 150)][:150] for v in vals) for k, vals in SETS.items()}
CLASSES = sorted({type_of(c) for c in CANDS})
CID = {n: i for i, n in enumerate(CLASSES)}
print('train', len(X_tr), '| validation', len(X_va), '| classes', len(CLASSES), '|', {k: len(v[0]) for k, v in SETS.items()})''')

CELLS.append(r'''# ------------------------------------------------------------------ scoring and saving
from sklearn.metrics import f1_score, accuracy_score
RESULTS = {}   # run name (method, or method_seed<s>) -> scores
PREDS = {}     # run name -> set -> predicted type of every question (in the order of SETS)

def score(y, p):
    return dict(n=len(y), correct=int(sum(a == b for a, b in zip(y, p))), acc=accuracy_score(y, p),
                macro_f1=f1_score(y, p, labels=sorted(set(y)), average='macro', zero_division=0))

def record(method, predict, train_seconds, n_params, settings, seed=None):
    """predict(list of texts) -> list of type numbers. Scores every set and saves the predictions."""
    run = method if seed is None else f'{method}_seed{seed}'
    out = dict(method=method, seed=seed, train_minutes=train_seconds / 60, params=int(n_params), settings=settings, sets={})
    PREDS[run] = {}
    n_q, t_pred = 0, 0.0
    for name, (keys, texts, labels) in SETS.items():
        t0 = time.time(); pred = [int(x) for x in predict(texts)]; t_pred += time.time() - t0; n_q += len(texts)
        out['sets'][name] = score(labels, pred); PREDS[run][name] = pred
        pd.DataFrame(dict(key=keys, dang_dung=labels, du_doan=pred, dung=[a == b for a, b in zip(labels, pred)])).to_csv(
            os.path.join(RES, 'predictions', f'{run}_{name}.csv'), index=False, encoding='utf-8-sig')
    out['ms_per_question'] = 1000 * t_pred / n_q
    RESULTS[run] = out
    json.dump(RESULTS, open(os.path.join(RES, 'baselines_raw.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'== {run}: train {out["train_minutes"]:.1f} min, {out["ms_per_question"]:.2f} ms/question, {n_params:,} params, {settings}')
    for name, s in out['sets'].items():
        print(f'   {name:13s} {s["correct"]:>6}/{s["n"]:<6} acc {100 * s["acc"]:6.2f}%  macro-F1 {100 * s["macro_f1"]:6.2f}')''')

CELLS.append(r'''# ------------------------------------------------------------------ 1-2. TF-IDF + Naive Bayes / Linear SVM
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC

def make_tfidf():
    # words and word pairs (a LaTeX command such as \frac is one token, so is every symbol) + character 2-5-grams
    return FeatureUnion([
        ('word', TfidfVectorizer(analyzer='word', token_pattern=r'\\[A-Za-z]+|\w+|[^\w\s]', ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ('char', TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
    ])

def fit_select(method, make_clf, grid):
    """Fit one model per setting on the training pairs; keep the one with the best validation accuracy (first on ties)."""
    t0 = time.time()
    vec = make_tfidf(); Xtr = vec.fit_transform(X_tr); Xva = vec.transform(X_va)
    best = None
    for g in grid:
        clf = make_clf(g).fit(Xtr, y_tr)
        acc = accuracy_score(y_va, clf.predict(Xva))
        print(f'   {method} {g}: validation acc {100 * acc:.2f}%')
        if best is None or acc > best[0]:
            best = (acc, g, clf)
    secs = time.time() - t0
    clf = best[2]
    n_params = clf.coef_.size + clf.intercept_.size if hasattr(clf, 'coef_') else clf.feature_log_prob_.size + clf.class_log_prior_.size
    record(method, lambda texts: clf.predict(vec.transform(texts)), secs, n_params,
           dict(setting=best[1], features=Xtr.shape[1], val_acc=best[0]))

if 'naive_bayes' in METHODS:
    fit_select('naive_bayes', lambda a: MultinomialNB(alpha=a), [1.0, 0.1, 0.01])
if 'linear_svm' in METHODS:
    fit_select('linear_svm', lambda c: LinearSVC(C=c, random_state=SEED), [1.0, 0.1, 10.0])''')

CELLS.append(r'''# ------------------------------------------------------------------ 3-4. TextCNN / BiLSTM (word vectors learned from scratch)
import torch.nn as nn, torch.nn.functional as F
TOKEN_RE = re.compile(r'\\[A-Za-z]+|\w+|[^\w\s]')
def words(t):
    return TOKEN_RE.findall(t.lower())

MAX_TOK = 256
vocab_count = Counter(w for t in X_tr for w in words(t))
VOCAB = {w: i + 2 for i, (w, c) in enumerate(vocab_count.most_common()) if c >= 2}     # 0 = padding, 1 = unknown
def encode(t):
    return [VOCAB.get(w, 1) for w in words(t)][:MAX_TOK] or [1]
lens = [len(words(t)) for t in X_tr]
print(f'vocabulary {len(VOCAB) + 2:,} | tokens per question: mean {np.mean(lens):.0f}, p99 {np.percentile(lens, 99):.0f}, '
      f'max {max(lens)} | longer than {MAX_TOK}: {sum(l > MAX_TOK for l in lens)}')

def batches(ids, ys, bs, shuffle):
    order = list(range(len(ids)))
    if shuffle:
        random.shuffle(order)
    for i in range(0, len(order), bs):
        b = order[i:i + bs]
        L = max(len(ids[j]) for j in b)
        x = torch.zeros(len(b), L, dtype=torch.long)
        for k, j in enumerate(b):
            x[k, :len(ids[j])] = torch.tensor(ids[j])
        yield x.to(DEVICE), (torch.tensor([ys[j] for j in b]).to(DEVICE) if ys is not None else None)

class TextCNN(nn.Module):
    def __init__(self, V, C, emb=300, k=(3, 4, 5), nf=100, drop=0.5):
        super().__init__()
        self.emb = nn.Embedding(V, emb, padding_idx=0)
        self.convs = nn.ModuleList([nn.Conv1d(emb, nf, w) for w in k])
        self.drop, self.fc, self.kmax = nn.Dropout(drop), nn.Linear(nf * len(k), C), max(k)
    def forward(self, x):
        if x.size(1) < self.kmax:
            x = F.pad(x, (0, self.kmax - x.size(1)))
        e = self.emb(x).transpose(1, 2)
        h = torch.cat([F.relu(c(e)).max(dim=2).values for c in self.convs], 1)
        return self.fc(self.drop(h))

class BiLSTM(nn.Module):
    def __init__(self, V, C, emb=300, hid=256, drop=0.5):
        super().__init__()
        self.emb = nn.Embedding(V, emb, padding_idx=0)
        self.lstm = nn.LSTM(emb, hid, batch_first=True, bidirectional=True)
        self.drop, self.fc = nn.Dropout(drop), nn.Linear(2 * hid, C)
    def forward(self, x):
        mask = x != 0
        lengths = mask.sum(1).clamp(min=1).cpu()
        packed = nn.utils.rnn.pack_padded_sequence(self.emb(x), lengths, batch_first=True, enforce_sorted=False)
        out, _ = self.lstm(packed)
        out, _ = nn.utils.rnn.pad_packed_sequence(out, batch_first=True, total_length=x.size(1))
        out = out.masked_fill(~mask[:, :out.size(1)].unsqueeze(-1), -1e4).max(dim=1).values
        return self.fc(self.drop(out))

@torch.no_grad()
def nn_predict(model, texts, bs=256):
    model.eval(); ids = [encode(t) for t in texts]; pred = []
    for x, _ in batches(ids, None, bs, False):
        pred += model(x).argmax(1).tolist()
    return [CLASSES[i] for i in pred]

def train_nn(method, make_model, seed, epochs=10, bs=64, lr=1e-3):
    """Train for `epochs` epochs; keep the epoch with the best validation accuracy (lower validation loss on ties)."""
    set_seed(seed)
    t0 = time.time()
    model = make_model(len(VOCAB) + 2, len(CLASSES)).to(DEVICE)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    ids_tr, ys_tr = [encode(t) for t in X_tr], [CID[y] for y in y_tr]
    ids_va, ys_va = [encode(t) for t in X_va], [CID[y] for y in y_va]
    best = (-1, 0, None, 0)
    for ep in range(1 if QUICK_TEST else epochs):
        model.train()
        for x, y in batches(ids_tr, ys_tr, bs, True):
            opt.zero_grad(); loss = F.cross_entropy(model(x), y); loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
        model.eval(); correct, vloss = 0, 0.0
        with torch.no_grad():
            for x, y in batches(ids_va, ys_va, 256, False):
                o = model(x); vloss += F.cross_entropy(o, y, reduction='sum').item(); correct += (o.argmax(1) == y).sum().item()
        acc, vloss = correct / len(ys_va), vloss / len(ys_va)
        print(f'   {method} seed {seed} epoch {ep + 1}: validation acc {100 * acc:.2f}%, loss {vloss:.4f}')
        if acc > best[0] or (acc == best[0] and -vloss > best[1]):
            best = (acc, -vloss, {k: v.detach().clone() for k, v in model.state_dict().items()}, ep + 1)
    model.load_state_dict(best[2])
    secs = time.time() - t0
    record(method, lambda texts: nn_predict(model, texts), secs, sum(p.numel() for p in model.parameters()),
           dict(best_epoch=best[3], epochs=epochs, batch=bs, lr=lr, val_acc=best[0], max_tokens=MAX_TOK), seed=seed)
    del model; torch.cuda.empty_cache()

for seed in SEEDS:
    if 'textcnn' in METHODS:
        train_nn('textcnn', TextCNN, seed)
    if 'bilstm' in METHODS:
        train_nn('bilstm', BiLSTM, seed)''')

CELLS.append(r'''# ------------------------------------------------------------------ 5. XLM-RoBERTa-base (fine-tuned, sequence classification)
if 'xlm_roberta' in METHODS:
    from transformers import AutoModelForSequenceClassification, get_linear_schedule_with_warmup
    BERT_LEN = 512
    btok = AutoTokenizer.from_pretrained(BERT_MODEL)
    def bert_encode(texts):
        return btok(texts, truncation=True, max_length=BERT_LEN)['input_ids']

    t_tok = time.time()
    ids_tr, ys_tr = bert_encode(X_tr), [CID[y] for y in y_tr]
    ids_va, ys_va = bert_encode(X_va), [CID[y] for y in y_va]
    full_len = [len(x) for x in btok(X_tr[:2000])['input_ids']]
    unk = sum(x.count(btok.unk_token_id) for x in ids_tr) / sum(len(x) for x in ids_tr)
    print(f'{BERT_MODEL}: tokens per question (first 2000): mean {np.mean(full_len):.0f}, p99 {np.percentile(full_len, 99):.0f}, '
          f'max {max(full_len)}; cut at {BERT_LEN}: {100 * np.mean([l > BERT_LEN for l in full_len]):.1f}% | unknown tokens {100 * unk:.2f}%')

    def bert_batches(ids, ys, bs, shuffle):
        order = list(range(len(ids)))
        if shuffle:
            random.shuffle(order)
        for i in range(0, len(order), bs):
            b = order[i:i + bs]; L = max(len(ids[j]) for j in b)
            x = torch.full((len(b), L), btok.pad_token_id, dtype=torch.long); m = torch.zeros(len(b), L, dtype=torch.long)
            for k, j in enumerate(b):
                x[k, :len(ids[j])] = torch.tensor(ids[j]); m[k, :len(ids[j])] = 1
            yield x.to(DEVICE), m.to(DEVICE), (torch.tensor([ys[j] for j in b]).to(DEVICE) if ys is not None else None)

    t_tok = time.time() - t_tok           # tokenising the training pairs: counted in the training time of every seed
    EPOCHS, BS, LR = (1 if QUICK_TEST else 5), 32, 2e-5

    def bert_logits(model, ids, bs=128):
        model.eval(); out = []
        with torch.no_grad():
            for x, m, _ in bert_batches(ids, None, bs, False):
                with torch.autocast('cuda', dtype=torch.float16, enabled=DEVICE == 'cuda'):
                    out.append(model(input_ids=x, attention_mask=m).logits.float().cpu())
        return torch.cat(out)

    def train_xlmr(seed):
        set_seed(seed)
        t0 = time.time()
        model = AutoModelForSequenceClassification.from_pretrained(BERT_MODEL, num_labels=len(CLASSES)).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
        steps = EPOCHS * math.ceil(len(ids_tr) / BS)
        sched = get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)
        scaler = torch.amp.GradScaler('cuda', enabled=DEVICE == 'cuda')

        best = (-1, 0, None, 0)
        for ep in range(EPOCHS):
            model.train()
            for x, m, y in bert_batches(ids_tr, ys_tr, BS, True):
                opt.zero_grad()
                with torch.autocast('cuda', dtype=torch.float16, enabled=DEVICE == 'cuda'):
                    loss = F.cross_entropy(model(input_ids=x, attention_mask=m).logits.float(), y)
                scaler.scale(loss).backward(); scaler.unscale_(opt); nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(opt); scaler.update(); sched.step()
            lg = bert_logits(model, ids_va); yv = torch.tensor(ys_va)
            acc, vloss = (lg.argmax(1) == yv).float().mean().item(), F.cross_entropy(lg, yv).item()
            print(f'   xlm_roberta seed {seed} epoch {ep + 1}: validation acc {100 * acc:.2f}%, loss {vloss:.4f}  ({(time.time() - t0) / 60:.1f} min)')
            if acc > best[0] or (acc == best[0] and -vloss > best[1]):
                best = (acc, -vloss, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}, ep + 1)
        model.load_state_dict(best[2])
        secs = time.time() - t0 + t_tok
        record('xlm_roberta', lambda texts: [CLASSES[i] for i in bert_logits(model, bert_encode(texts)).argmax(1).tolist()], secs,
               sum(p.numel() for p in model.parameters()),
               dict(model=BERT_MODEL, best_epoch=best[3], epochs=EPOCHS, batch=BS, lr=LR, val_acc=best[0], max_tokens=BERT_LEN,
                    cut_share=float(np.mean([l > BERT_LEN for l in full_len])), unknown_token_share=unk), seed=seed)
        del model; torch.cuda.empty_cache()

    for seed in SEEDS:
        train_xlmr(seed)''')

CELLS.append(r'''# ------------------------------------------------------------------ the Qwen3 routers (published predictions) and the tables
def qwen_rows():
    rows = {}
    lab = {k: dict(zip(keys, labels)) for k, (keys, texts, labels) in SETS.items()}
    for key, name, minutes, params in (('q06', 'qwen3_06b_lora', 168, None), ('q4', 'qwen3_4b_lora', 307, None)):
        t = pd.read_csv(os.path.join(DATA, f'{key}_test.csv'), encoding='utf-8-sig')
        r = pd.read_csv(os.path.join(DATA, f'{key}_realworld93.csv'), encoding='utf-8-sig')
        b = pd.read_csv(os.path.join(DATA, f'{key}_benchmark_v2.csv'), encoding='utf-8-sig')
        pred = {'test': dict(zip(t.id.astype(str), t.score_full_pred)), 'realworld93': dict(zip(r.id, r.du_doan_dang)),
                'benchmark_v2': dict(zip(b.stt.astype(str), b.pred_v2))}
        sets = {}
        for s in SETS:
            ks = list(lab[s]); sets[s] = score([lab[s][k] for k in ks], [int(pred[s][k]) for k in ks])
            PREDS.setdefault(name, {})[s] = [int(pred[s][k]) for k in ks]
        rows[name] = dict(method=name, seed=None, train_minutes=minutes, params=params, ms_per_question=None, settings='published predictions', sets=sets)
    if not QUICK_TEST:   # the published numbers
        assert [rows['qwen3_06b_lora']['sets'][s]['correct'] for s in SETS] == [12860, 77, 1929]
        assert [rows['qwen3_4b_lora']['sets'][s]['correct'] for s in SETS] == [12860, 85, 2016]
    return rows

ALL = {**RESULTS, **qwen_rows()}
NAMES = {'naive_bayes': 'TF-IDF + Naive Bayes', 'linear_svm': 'TF-IDF + Linear SVM', 'textcnn': 'TextCNN', 'bilstm': 'BiLSTM',
         'xlm_roberta': 'XLM-RoBERTa-base', 'qwen3_06b_lora': 'Qwen3-0.6B + LoRA', 'qwen3_4b_lora': 'Qwen3-4B + LoRA'}
SET_VI = {'test': 'Tập kiểm tra', 'realworld93': '93 câu Internet', 'benchmark_v2': 'Bộ dữ liệu v2'}
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)

# every run (one row per seed)
runs = []
for run, r in ALL.items():
    row = {'Phương pháp': NAMES[r['method']], 'Seed': r['seed']}
    for s_, v in r['sets'].items():
        row[f'{SET_VI[s_]}: đúng'] = v['correct']; row[f'{SET_VI[s_]}: số câu'] = v['n']
        row[f'{SET_VI[s_]}: độ chính xác (%)'] = 100 * v['acc']; row[f'{SET_VI[s_]}: macro-F1 (%)'] = 100 * v['macro_f1']
    row['Huấn luyện (phút)'] = r['train_minutes']; row['Dự đoán (ms/câu)'] = r['ms_per_question']; row['Số tham số'] = r['params']
    runs.append(row)
runs = pd.DataFrame(runs); runs['Seed'] = runs['Seed'].astype('Int64')
runs.round(2).to_csv(os.path.join(RES, 'bang_tung_seed.csv'), index=False, encoding='utf-8-sig')

# the main table: mean ± sample standard deviation over the seeds (one run: no deviation)
table = []
for name, g in runs.groupby('Phương pháp', sort=False):
    row = {'Phương pháp': name, 'Số lần chạy': len(g)}
    for s_ in SET_VI.values():
        if f'{s_}: đúng' not in g:
            continue
        for col in ('đúng', 'độ chính xác (%)', 'macro-F1 (%)'):
            v = g[f'{s_}: {col}'].astype(float)
            row[f'{s_}: {col}'] = round(v.mean(), 2)
            row[f'{s_}: {col} ĐLC'] = round(v.std(ddof=1), 2) if len(g) > 1 else None
        row[f'{s_}: số câu'] = int(g[f'{s_}: số câu'].iloc[0])
    for col in ('Huấn luyện (phút)', 'Dự đoán (ms/câu)'):
        v = g[col].dropna().astype(float)
        row[col] = round(v.mean(), 2) if len(v) else None
    row['Số tham số'] = g['Số tham số'].iloc[0]
    table.append(row)
table = pd.DataFrame(table)
table['Số tham số'] = table['Số tham số'].astype('Int64')
table.to_csv(os.path.join(RES, 'bang_so_sanh.csv'), index=False, encoding='utf-8-sig')
for _, r in table.iterrows():   # readable summary: mean ± deviation
    parts = []
    for s_ in SET_VI.values():
        if f'{s_}: độ chính xác (%)' in r:
            sd = r[f'{s_}: độ chính xác (%) ĐLC']
            parts.append(f"{s_} {r[f'{s_}: độ chính xác (%)']:.2f}" + ('' if pd.isna(sd) else f' ± {sd:.2f}') + '%')
    print(f"{r['Phương pháp']:22s} (x{r['Số lần chạy']}) | " + ' | '.join(parts))

# McNemar (exact, two-sided binomial test on the questions where the two disagree): every run against Qwen3-4B
from scipy.stats import binomtest
mc = []
for run, r in RESULTS.items():
    for s_ in ('realworld93', 'benchmark_v2'):
        if s_ not in SETS:
            continue
        y = SETS[s_][2]; a = PREDS[run][s_]; q = PREDS['qwen3_4b_lora'][s_]
        b_only = sum(ai == yi and qi != yi for ai, qi, yi in zip(a, q, y))     # right only for this method
        q_only = sum(qi == yi and ai != yi for ai, qi, yi in zip(a, q, y))     # right only for Qwen3-4B
        pv = binomtest(min(b_only, q_only), b_only + q_only, 0.5).pvalue if b_only + q_only else 1.0
        mc.append({'Phương pháp': NAMES[r['method']], 'Seed': r['seed'], 'Tập': SET_VI[s_], 'Số câu': len(y),
                   'Chỉ phương pháp này đúng': b_only, 'Chỉ Qwen3-4B đúng': q_only, 'p (McNemar chính xác)': pv})
mc = pd.DataFrame(mc); mc['Seed'] = mc['Seed'].astype('Int64')
mc.to_csv(os.path.join(RES, 'mcnemar_so_voi_qwen3_4b.csv'), index=False, encoding='utf-8-sig')
print(mc.to_string(index=False))

# benchmark v2, every type: correct out of 90 (mean over the seeds)
per = {}
v2_keys = SETS['benchmark_v2'][0]; v2_y = SETS['benchmark_v2'][2]; v2_type = [V2_TYPE[k] for k in v2_keys]
for run, r in ALL.items():
    ok = pd.Series([int(p_ == y_) for p_, y_ in zip(PREDS[run]['benchmark_v2'], v2_y)]).groupby(v2_type).sum()
    per.setdefault(NAMES[r['method']], []).append(ok)
per = pd.DataFrame({k: pd.concat(v, axis=1).mean(axis=1).round(1) for k, v in per.items()})
per.to_csv(os.path.join(RES, 'theo_dang_benchmark_v2.csv'), encoding='utf-8-sig')
print(per.to_string())
json.dump(dict(quick_test=QUICK_TEST, commit=COMMIT, seeds=SEEDS, split=dict(train=len(X_tr), validation=len(X_va), classes=len(CLASSES)),
               runs=ALL), open(os.path.join(RES, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print('saved to', RES)''')


def main():
    import subprocess
    full = subprocess.check_output(["git", "-C", REPO, "rev-parse", COMMIT], text=True).strip()
    cells = [c.replace("__COMMIT__", full) for c in CELLS]
    nb = dict(nbformat=4, nbformat_minor=5,
              metadata=dict(kernelspec=dict(name="python3", display_name="Python 3", language="python"),
                            language_info=dict(name="python"),
                            kaggle=dict(accelerator="nvidiaTeslaT4", isInternetEnabled=True, isGpuEnabled=True)),
              cells=[dict(cell_type="markdown", metadata={}, source=MD.strip().splitlines(keepends=True))] +
                    [dict(cell_type="code", metadata={}, execution_count=None, outputs=[],
                          source=c.strip().splitlines(keepends=True)) for c in cells])
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump(nb, open(os.path.join(OUT_DIR, "KLTN_router_baselines_Kaggle.ipynb"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    script = "\n\n".join(("# " + c) if c.startswith("!") else c for c in cells)
    open(os.path.join(OUT_DIR, "baselines_cells.py"), "w", encoding="utf-8").write(script + "\n")
    print("written to", OUT_DIR, "| commit", full)


if __name__ == "__main__":
    main()
