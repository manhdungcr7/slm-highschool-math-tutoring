import json
from pathlib import Path
import pandas as pd
R = str(Path(__file__).resolve().parents[3] / 'data') + '/'
H = Path(__file__).parent
o = pd.read_csv(R + 'corpora/cau_goc_171_cau.csv', encoding='utf-8-sig')
z = pd.read_csv(R + 'results/additional_experiments/full_pipeline/zero_shot_93_questions.csv', encoding='utf-8-sig', keep_default_na=False)
q = [dict(tap='goc_171', id=r.ma_cau, chu_de='ML' if 'Mũ' in r.chu_de else 'SP', de_bai=r.de_bai.replace('\r', '').strip(), dap_an=r.dap_an) for r in o.itertuples()]
q += [dict(tap='de_thi_93', id=r.id, chu_de='ML' if 'Mũ' in r.topic else 'SP', de_bai=r.de_bai_mcq.replace('\r', '').strip(), dap_an=r.dap_an_dung) for r in z.itertuples()]
assert len(q) == 264 and len({(x['tap'], x['id']) for x in q}) == 264
json.dump(q, open(H / 'cau_hoi_264.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(pd.DataFrame(q).groupby(['tap', 'chu_de']).size())
