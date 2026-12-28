# Evaluation data

| File | Content | Questions | Types |
|---|---|---|---|
| `cau_goc_171_cau.csv` | Source questions from the review document | 171 (64 Complex Numbers, 107 Exp–Log) | 141 |
| `ngu_lieu_1_12690_cau.csv` | Corpus 1: variants with new numbers, 90 per type | 12,690 | 141 |
| `ngu_lieu_2_2070_cau.csv` | Corpus 2: corpus 1 questions with rephrased wording | 2,070 | 23 |
| `ngu_lieu_3_93_cau.csv` | Corpus 3: questions from high-school exams found online | 93 | 49 |

Columns: `ma_cau` (question id), `chu_de` (topic), `so_dang` (type number in `data/catalogue/`),
`de_bai` (question with its four options), `dap_an` (correct option).
`cau_goc_171_cau.csv` adds `loi_giai`, the worked solution taken from the review document. Eight Exp–Log
solutions or answer keys were corrected for errors in the source; see the column `Ghi chú sửa` in
`data/questions/mu_logarit_extraction/Mu_Logarit_107_cau_goc.csv`.
Corpus 2 adds `ma_cau_ngu_lieu_1` (the question it rephrases); corpus 3 adds `nguon_url`.

Type numbers run from 1 to 142; number 122 was removed, leaving 141 types.

Rebuild: `python scripts/build_corpora.py`
