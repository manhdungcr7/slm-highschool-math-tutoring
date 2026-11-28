# -*- coding: utf-8 -*-
"""Error analysis of the classic classifiers against the Qwen3 routers (experiments/Router-Baselines).

python analyze_baselines.py            (about 5 minutes on a CPU; output also written to results/phan_tich.txt)

1. Benchmark v2: how much of a v2 question is copied from its v1 question, and a TF-IDF + Linear SVM trained on parts of the
   text only (the formulas, the words, the stem), to see which part the SVM uses.
2. The 93 real-world questions: accuracy of every method on the questions whose LaTeX is in the style exported by MathType
   (\\left( {...} \\right), {\\log _2}, {{x^2}}, {\\rm{...}}) and on the others; the type the SVM picks when it is wrong.
3. A check of the cause: the same SVM with the LaTeX of every question (training and evaluation) written one way.
The SVM is the one of the notebook (same features, C = 1, same split) and reproduces its 61/93 and 2070/2070.
"""
import collections
import io
import json
import os
import random
import re
import sys

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

from common import REPO

RES = os.path.join(REPO, "experiments", "Router-Baselines", "results")
PRED = os.path.join(RES, "predictions")
OUT = io.StringIO()


def say(*a):
    print(*a)
    print(*a, file=OUT)


def type_of(c):
    return int(re.match(r"Dạng (\d+):", c).group(1))


def to_layout(q):
    """The step the pipeline applies before the router: the stem, a blank line, one option per line."""
    parts = re.split(r"(?:^|\n|\s)(?=[A-D]\.\s)", q.strip())
    stem, opts = parts[0].strip(), [p.strip() for p in parts[1:]]
    if len(opts) != 4:
        return q.strip()
    out = []
    for o in opts:
        o = o.rstrip(";").rstrip()
        out.append(o if o.endswith(".") else o + ".")
    return stem + "\n\n" + "\n".join(out)


MATH = re.compile(r"\$\$.*?\$\$|\$.*?\$", re.S)
STYLE = re.compile(r"\\left|\{\\log\s*_|\{\{|\\rm\{")          # LaTeX as exported by MathType / equation editors


def norm(t):
    """Write the same formula one way: drop \\left \\right \\rm and the braces and spaces editors add; \\dfrac -> \\frac."""
    t = re.sub(r"\\(left|right|displaystyle|rm|mathrm)\b", "", t)
    t = re.sub(r"\\[,;!]|\\quad", " ", t)
    t = t.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    t = re.sub(r"[{}]", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\s*([_^=+\-;(),\[\]])\s*", r"\1", t)


def stem_only(t):
    m = re.search(r"(?:^|\n|\s)A\.\s", t)
    return t[:m.start()] if m else t


def tfidf():
    return FeatureUnion([
        ("w", TfidfVectorizer(analyzer="word", token_pattern=r"\\[A-Za-z]+|\w+|[^\w\s]", ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ("c", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
    ])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = [json.loads(l) for l in open(os.path.join(REPO, "data/router_train/kaggle_bundle_v3/finetune_router.jsonl"), encoding="utf-8")]
    rows = [r for r in rows if type_of(r["completion"]) != 122]
    by = {}
    for r in rows:
        by.setdefault(type_of(r["completion"]), []).append(r)
    rng, tr = random.Random(42), []
    for n, rs in sorted(by.items()):
        rs = rs[:]
        rng.shuffle(rs)
        tr += rs[3:]
    X = [r["prompt"].split("Đề bài:\n", 1)[1] for r in tr]
    y = [type_of(r["completion"]) for r in tr]

    rw = pd.read_csv(os.path.join(REPO, "data/results/pipeline_realworld/questions/cau_hoi_thuc_te_93_cau.csv"), encoding="utf-8-sig").set_index("id")
    b = pd.read_csv(os.path.join(REPO, "so_phuc/data/questions/benchmark_so_phuc_v2_23dang_2070cau.csv"), encoding="utf-8-sig")
    q4v2 = pd.read_csv(os.path.join(REPO, "experiments/Router-Finetune-4B/results/qwen3_4b/benchmark_v2_predictions.csv"), encoding="utf-8-sig")
    q4rw = pd.read_csv(os.path.join(REPO, "experiments/Router-Finetune-4B/results/qwen3_4b/realworld93_predictions.csv"), encoding="utf-8-sig").set_index("id")
    rwx = [to_layout(q) for q in rw.question_markdown_latex]
    rwy = rw.dang_dung.values
    v2y = q4v2.so_dang.values

    say("== 1. Benchmark v2")
    same_opts = np.mean([to_layout(a).split("\n\n")[-1] == to_layout(c).split("\n\n")[-1] for a, c in zip(b.de_bai, b.de_bai_v1)])
    say(f"v2 questions with the same four options as their v1 question: {100 * same_opts:.1f}%")
    parts = [("full text", lambda t: t), ("formulas only", lambda t: " ".join(MATH.findall(t))),
             ("words only (formulas removed)", lambda t: MATH.sub(" ", t)), ("stem only (no options)", stem_only),
             ("LaTeX normalised", norm)]
    svm_rw = {}
    for name, f in parts:
        v = tfidf()
        clf = LinearSVC(C=1.0, random_state=42).fit(v.fit_transform([f(t) for t in X]), y)
        p_rw = clf.predict(v.transform([f(t) for t in rwx]))
        p_v2 = clf.predict(v.transform([f(t) for t in b.de_bai]))
        svm_rw[name] = p_rw == rwy
        say(f"SVM on {name:30s}: benchmark v2 {(p_v2 == v2y).sum()}/2070 | 93 questions {(p_rw == rwy).sum()}/93")

    say("\n== 2. The 93 real-world questions by LaTeX style")
    say(f"training questions (train split, 141 types) in the MathType style: {sum(bool(STYLE.search(t)) for t in X)}/{len(X)}, "
        f"in {len({n for t, n in zip(X, y) if STYLE.search(t)})} types")
    say(f"benchmark v2 questions in the MathType style: {sum(bool(STYLE.search(t)) for t in b.de_bai)}/2070")

    def P(f):
        return pd.read_csv(os.path.join(PRED, f), encoding="utf-8-sig").set_index("key").dung
    M = {"Naive Bayes": [P("naive_bayes_realworld93.csv")], "Linear SVM": [P("linear_svm_realworld93.csv")],
         "TextCNN": [P(f"textcnn_seed{s}_realworld93.csv") for s in (42, 43, 44)],
         "BiLSTM": [P(f"bilstm_seed{s}_realworld93.csv") for s in (42, 43, 44)],
         "XLM-RoBERTa": [P(f"xlm_roberta_seed{s}_realworld93.csv") for s in (42, 43, 44)],
         "Qwen3-0.6B": [q4rw.du_doan_qwen3_06b == q4rw.dang_dung], "Qwen3-4B": [q4rw.dung]}
    style = pd.Series([bool(STYLE.search(t)) for t in rwx], index=rw.index)
    for lab, ids in (("MathType style", rw.index[style]), ("other", rw.index[~style])):
        say(f"{lab:15s} ({len(ids)} questions): " + ", ".join(
            f"{m} {sum(int(s.loc[ids].sum()) for s in v) / len(v):.1f}" for m, v in M.items()) + "  (mean over the seeds)")
    svm = pd.read_csv(os.path.join(PRED, "linear_svm_realworld93.csv"), encoding="utf-8-sig")
    say("SVM wrong: most frequent predicted types", collections.Counter(svm[~svm.dung].du_doan).most_common(5))
    say(f"Dạng 49 training questions with \\left: {sum(chr(92) + 'left' in t for t, n in zip(X, y) if n == 49)}/{y.count(49)}")

    say("\n== 3. The cause: the SVM with the LaTeX written one way")
    for name in ("full text", "LaTeX normalised"):
        ok = pd.Series(svm_rw[name], index=rw.index)
        say(f"SVM, {name:16s}: 93 questions {ok.sum()}/93 | MathType style {ok[style].sum()}/{style.sum()} | other {ok[~style].sum()}/{(~style).sum()}")
    open(os.path.join(RES, "phan_tich.txt"), "w", encoding="utf-8").write(OUT.getvalue())


if __name__ == "__main__":
    main()
