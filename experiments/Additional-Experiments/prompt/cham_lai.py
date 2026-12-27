"""Chấm lại mọi kết quả đã lưu bằng cách lấy đáp án hiện tại của chay.py."""
import glob,sys,pandas as pd,chay
if __name__=='__main__':
  R={}
  for g in sys.argv[1:]:
    for f in glob.glob(g+'/**/Dang_*.csv',recursive=True): d=pd.read_csv(f,encoding='utf-8-sig',keep_default_na=False); R.setdefault('/'.join(f.replace('\\','/').split('/')[:-1]),[]).append(d)
  for k,v in sorted(R.items()):
    v=pd.concat(v); m=v.loi_giai.map(chay.lay_dap_an); dg=(m==v.dap_an); print(f'{k:60s} {len(v)} | cu {(v.ket_qua=="Đúng").sum()} | moi {dg.sum()} ({100*dg.mean():.1f}%) KXD {(m=="").sum()} | doi tu co dap an sang khac: {((v.chon!="")&(m!=v.chon)).sum()} |', ' '.join(f'{a}:{b}' for a,b in dg.groupby(v.dang).sum().items()) if 'react' in k else '')
