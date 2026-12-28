# Corpus 2: rephrased Complex Numbers questions (23 types, 2,070 questions)

Sentence frames were written with Claude (Claude Sonnet 5.5 and Claude Opus 5.5, via Claude Code) on 23/11/2026.
A program fills each question's formulas into the frames. Numbers, the four options and the answer are unchanged,
except that nested fractions are rewritten in an equivalent form.

- `frames.py`: sentence frames for each type
- `build_v2.py`: fills the frames and runs automatic checks
- `texfix.py`: rewrites nested fractions (each rewrite verified with SymPy)
- `tao_lai_ngu_lieu_2.py`: regenerates the question stems and compares them with the published file

Reproduce (Python 3.12, `sympy`):

    python tao_lai_ngu_lieu_2.py ../../data/questions/benchmark_so_phuc_v2_23dang_2070cau.csv
