"""Thí nghiệm lựa chọn loại prompt: Qwen3-4B, 9 dạng Số phức (810 câu), 9 thiết lập, chung một cấu hình sinh với Zero-shot.
Mỗi cặp (thiết lập, dạng) lưu một tệp CSV; chạy lại thì bỏ qua các tệp đã có.
Biến môi trường: CP_OUT (thư mục kết quả), CP_QUICK=1 (1 câu mỗi dạng), CP_THIET_LAP (danh sách thiết lập, cách nhau bởi dấu phẩy)."""
import os, re, json, time, signal
import pandas as pd
import sympy as sp
import may_tinh_a, may_tinh_b                # may_tinh_b tạo tiến trình con trước khi CUDA khởi tạo
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('CP_OUT', './ket_qua'); QUICK = os.environ.get('CP_QUICK', '0') == '1'; SO_CAU = int(os.environ.get('CP_SO_CAU', '90'))      # số câu mỗi dạng, lấy cách đều
MODEL = os.environ.get('CP_MODEL', 'Qwen/Qwen3-4B')      # đổi mô hình cho thí nghiệm lựa chọn mô hình
KHONG_SUY_LUAN = 'Llama-3.2' in MODEL                  # mô hình không có phần suy luận <think> riêng
TEMPERATURE, TOP_P, TOP_K, SEED = 0.6, 0.95, 20, 42      # cấu hình của Zero-shot, dùng cho mọi thiết lập
# CP_THAM_SO: danh sách cấu hình "temperature/presence_penalty/seed" cách nhau bởi dấu phẩy, mỗi cấu hình lưu vào một thư mục con riêng
THAM_SO = [(float(a), float(b), int(c)) for a, b, c in (x.split('/') for x in os.environ.get('CP_THAM_SO', '').split(',') if x)]
CHI_CUOI = None
CAU_HINH = dict(temperature=TEMPERATURE, presence_penalty=0.0, seed=SEED)
MAX_NEW_TOKENS, MAX_MODEL_LEN = 9216, 24576
# CP_KHONG_EP=1: không viết sẵn "<think> Thought:" ở đầu lời giải. CP_CRLF=1: giữ ký tự xuống dòng \r\n của đề như các lần chạy trong prompt_settings
KHONG_EP = os.environ.get('CP_KHONG_EP', '0') == '1'; CRLF = os.environ.get('CP_CRLF', '0') == '1'
CO_CONG_CU = {'cong_cu', 'vi_du_cong_cu', 'huong_dan_cong_cu', 'react_calculator'}
THIET_LAP = os.environ.get('CP_THIET_LAP', 'react_calculator,huong_dan_cong_cu,vi_du_cong_cu,cong_cu,huong_dan_vi_du,huong_dan_vi_du_chung,huong_dan,vi_du,vi_du_chung').split(',')
# giới hạn số lượt gọi, ẩn tự do và máy tính của từng dạng, như trong notebook ReAct-Calculator gốc
DANG = {123: (25, {'x', 'y'}, 'a'), 126: (35, {'t'}, 'a'), 135: (35, {'m'}, 'a'), 136: (30, set(), 'b'), 138: (50, set(), 'b'),
        139: (25, set(), 'a'), 140: (35, {'t'}, 'a'), 141: (25, set(), 'a'), 142: (25, set(), 'a')}
# không có hướng dẫn giải thì mô hình tự chọn cách đặt ẩn, nên máy tính phải nhận các ẩn thường dùng
AN_THUC, AN_PHUC = {'x', 'y', 't', 'm', 'a', 'b', 'c', 'd', 'theta'}, {'z', 'w', 'z1', 'z2', 'z3'}
STOP = 'Observation:'
ACTION_INPUT_RE = re.compile(r'Action Input:[ \t]*(.*)')
KET_LUAN = [r'final\s+answer\s*(?:is|:|=)?\s*\**\s*(?:\\boxed\{\s*)?\(?\s*([A-D])\b', r'\\boxed\{\s*(?:\\text\{)?\s*([A-D])\b',
            r'(?:correct\s+)?answer\s*(?:is|:|=)?\s*\**\s*\(?\s*([A-D])\b', r'đáp\s*án\s*(?:đúng|cuối\s*cùng)?\s*(?:là)?\s*[:\-]?\s*\**\s*\(?\s*([A-D])\b']

class QuaGio(BaseException): pass
def _bao(*a): raise QuaGio()
def tinh(may, bt):
    """Gọi máy tính, quá 60 giây thì báo lỗi để một biểu thức khó không làm treo cả lô."""
    if not hasattr(signal, 'SIGALRM'): return may.tinh(bt)
    cu = signal.signal(signal.SIGALRM, _bao); signal.alarm(60)
    try: return may.tinh(bt)
    except QuaGio: return None, 'computation timed out (the expression is too complex). Try a different, smaller step instead'
    finally: signal.alarm(0); signal.signal(signal.SIGALRM, cu)

ZERO_SHOT = r'''Bạn hãy giải bài toán trắc nghiệm sau đây.

Yêu cầu trình bày:
- Giải chi tiết từng bước bằng tiếng Việt.
- Viết dưới dạng Markdown, dùng LaTeX cho công thức toán (đặt công thức trong dấu $...$).
- Không xuống dòng quá nhiều lần trong một biểu thức (ví dụ ngoặc vuông, phân số) vì sẽ khó đọc.
- Sau khi giải xong, kết luận rõ ràng ở dòng cuối cùng: "Đáp án đúng: X" (X là A, B, C hoặc D).

Đề bài:
{de_bai}
'''

def lay_dap_an(text):
    """Phương án được kết luận sau </think>; chưa đóng </think> thì chưa có kết luận (KXĐ)."""
    m = re.search(r'Final Answer:\s*\\boxed\{([A-D])\}\s*(?:</think>\s*)?$', text)      # kết luận nằm ngay cuối lời giải, trước thẻ đóng hoặc quên thẻ đóng
    if m: return m.group(1)
    if '</think>' not in text: return ''
    body, vt, chu = text.split('</think>')[-1], -1, ''
    for p in KET_LUAN:
        for m in re.finditer(p, body, flags=re.I):
            if m.end() > vt: vt, chu = m.end(), m.group(1).upper()
    return chu

class Cau:
    def __init__(s, q, prompt, cc, thiet_lap):
        s.q, s.prompt, s.cc = q, prompt, cc
        s.text = '<think>\nThought:' if cc and not KHONG_EP else ''           # như notebook gốc: ReAct bắt đầu bằng Thought
        s.tok = s.calls = s.loi = 0; s.xong = s.chot = False; s.ly_do = ''; s.nhat_ky = []
        s.max_calls, an, may = DANG[q['dang']]
        if thiet_lap in ('cong_cu', 'vi_du_cong_cu', 'huong_dan_cong_cu'): an = AN_THUC | AN_PHUC   # không có hướng dẫn giải: ẩn được nêu trong prompt
        s.may = (may_tinh_a if may == 'a' else may_tinh_b).MayTinh(an_so_tu_do=an) if cc else None
        if cc and thiet_lap in ('cong_cu', 'vi_du_cong_cu', 'huong_dan_cong_cu'): s.may.ns.update({n: sp.Symbol(n, complex=True) for n in AN_PHUC})

def chuan_bi(s, tok, SP):
    """Lượt sinh kế tiếp của một câu, hoặc None nếu đã hết token."""
    if s.xong: return None
    if not hasattr(s, 'dau'): s.dau = list(tok(s.prompt, add_special_tokens=False).input_ids)          # prompt chỉ tách token một lần
    ids = s.dau + list(tok(s.text, add_special_tokens=False).input_ids if s.text else []); n = min(MAX_NEW_TOKENS - s.tok, MAX_MODEL_LEN - len(ids) - 8)
    if n <= 0: s.xong, s.ly_do = True, 'het_token'; return None
    p = SP(**CAU_HINH, top_p=TOP_P, top_k=TOP_K, max_tokens=n, stop=[STOP] if s.cc and not s.chot else None)
    if CHI_CUOI is not None: p.output_kind = CHI_CUOI         # chỉ nhận kết quả khi xong lượt, không nhận từng token
    return ids, p

def nhan(s, o):
    """Ghi nhận một lượt sinh; nếu mô hình gọi công cụ thì tính và nối kết quả vào lời giải."""
    s.text += o.text; s.tok += len(o.token_ids)
    if s.chot or not s.cc or o.stop_reason != STOP:
        s.xong, s.ly_do = True, ('het_luot_goi' if s.chot else 'ket_thuc' if o.finish_reason == 'stop' else 'het_token'); return
    s.calls += 1
    k = ACTION_INPUT_RE.findall(o.text); bt = k[-1].strip() if k else ''
    if not bt: kq, loi = None, 'no "Action Input:" line found. Write a Thought, then "Action: Calculator", then "Action Input: <expression>"'
    else: kq, loi = tinh(s.may, bt)
    if loi:
        s.loi += 1
        obs = f'ERROR: {loi}.' if not bt else (f'ERROR: {loi}. Fix the syntax and try again (use I for the imaginary unit, sqrt() for roots, '
                                               '** for powers, Abs()/conjugate(), Eq(a,b) to compare).')
    else: obs = kq
    s.nhat_ky.append(f'{bt} -> {obs}'); s.text += f'{STOP} {obs}\n'
    if s.calls >= s.max_calls:
        s.text += '\n[SYSTEM: tool-call limit reached - give your Final Answer now, with no further Action.]\n'; s.chot = True

def giai(cau, llm, tok, SP):
    """Mỗi câu chạy độc lập: xong một lượt thì gửi ngay lượt kế tiếp, không chờ các câu khác, nên GPU luôn có việc."""
    may, cho, dem, t0, bao = llm.llm_engine, {}, 0, time.time(), time.time(); hang = list(cau)[::-1]; vao = lai = luot = 0
    # số câu chạy cùng lúc: quá nhiều thì bộ nhớ đệm bị đẩy ra, GPU phải đọc lại prompt; câu không dùng công cụ chỉ có một lượt nên không giới hạn
    CUNG_LUC = int(os.environ.get('CP_CUNG_LUC', '64')) if any(s.cc for s in cau) else len(cau)
    def gui(s):
        nonlocal dem
        v = chuan_bi(s, tok, SP)
        if v: dem += 1; cho[str(dem)] = s; may.add_request(str(dem), {'prompt_token_ids': v[0]}, v[1])
    while cho or hang:
        while hang and len(cho) < CUNG_LUC: gui(hang.pop())
        for o in may.step():
            if o.finished:
                luot += 1; vao += len(getattr(o, 'prompt_token_ids', None) or []); lai += getattr(o, 'num_cached_tokens', None) or 0
                s = cho.pop(str(o.request_id)); nhan(s, o.outputs[0]); gui(s)
        if time.time() - bao > 60:
            bao = time.time(); print(f'   {bao-t0:.0f} s: xong {sum(s.xong for s in cau)}/{len(cau)} cau, {sum(s.tok for s in cau)/(bao-t0):.0f} token/giay, {luot/(bao-t0):.1f} luot/giay, dung lai {100*lai/max(vao,1):.0f}% dau vao', flush=True)

def main():
    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    from vllm.sampling_params import RequestOutputKind
    global CHI_CUOI; CHI_CUOI = RequestOutputKind.FINAL_ONLY
    import torch, vllm
    prompts = json.load(open(f'{HERE}/prompts.json', encoding='utf-8')); cau_hoi = json.load(open(f'{HERE}/cau_hoi_810.json', encoding='utf-8'))
    tok = AutoTokenizer.from_pretrained(MODEL); g = torch.cuda.device_count()
    llm = LLM(model=MODEL, tensor_parallel_size=2 if g >= 2 else 1, dtype='float16', max_model_len=MAX_MODEL_LEN,
              gpu_memory_utilization=0.90, enforce_eager=os.environ.get('CP_EAGER', '0') == '1', seed=SEED)
    print('vLLM', vllm.__version__, '| GPU', g, '| quick', QUICK, '|', THIET_LAP, flush=True)
    for t, p, sd in THAM_SO or [(TEMPERATURE, 0.0, SEED)]:
        CAU_HINH.update(temperature=t, presence_penalty=p, seed=sd)
        mot_cau_hinh(f'{OUT}/t{t}_p{p}_s{sd}' if THAM_SO else OUT, llm, tok, SamplingParams, prompts, cau_hoi)
    print('XONG')

def mot_cau_hinh(OUT, llm, tok, SamplingParams, prompts, cau_hoi):
    print('==', OUT, CAU_HINH, flush=True)
    tep = lambda tl, d: f'{OUT}/{tl}/Dang_{d}.csv'
    dg = list(DANG)
    # mỗi lô gồm CP_NHOM dạng của một thiết lập; chạy thử thì gộp mọi thiết lập thành một lô
    B = int(os.environ.get('CP_NHOM', '3'))                 # GPU ít bộ nhớ thì đặt 1: các câu cùng dạng dùng chung phần đầu của prompt
    lo = [(THIET_LAP, dg)] if QUICK else [([tl], dg[i:i + B]) for tl in THIET_LAP for i in range(0, len(dg), B)]
    for tls, ds_dang in lo:
        viec = [(tl, d) for tl in tls for d in ds_dang if not os.path.exists(tep(tl, d))]
        if not viec: print('da co', tls, ds_dang, flush=True); continue
        t0 = time.time(); ds = []
        for tl, d in viec:
            for q in [q for q in cau_hoi if q['dang'] == d][::max(1, 90 // SO_CAU)][:1 if QUICK else None]:
                de = (ZERO_SHOT if tl == 'zero_shot' else prompts[str(d)][tl]).replace('{de_bai}', (q['de_bai'] if CRLF else q['de_bai'].replace('\r', '')).strip())
                p = tok.apply_chat_template([{'role': 'user', 'content': de}], tokenize=False, add_generation_prompt=True, enable_thinking=True)
                if tl in CO_CONG_CU and not KHONG_EP and p.rstrip().endswith('<think>'): p = p.rstrip()[:-len('<think>')]      # lời giải ReAct tự mở thẻ <think>
                c = Cau(q, p, tl in CO_CONG_CU, tl)
                c.tl = tl; ds.append(c)
        giai(ds, llm, tok, SamplingParams); giay = time.time() - t0; r = []
        for s in ds:
            c = lay_dap_an(s.text)
            if not c and KHONG_SUY_LUAN and not s.cc: c = lay_dap_an('</think>' + s.text)
            r.append(dict(thiet_lap=s.tl, stt=s.q['stt'], dang=s.q['dang'], loai_so=s.q['loai_so'], dap_an=s.q['dap_an'], chon=c, ket_qua='KXĐ' if not c else 'Đúng' if c == s.q['dap_an'] else 'Sai',
                          token=s.tok, luot_goi=s.calls, luot_loi=s.loi, ly_do_dung=s.ly_do, nhat_ky=' | '.join(s.nhat_ky), loi_giai=s.text))
        df = pd.DataFrame(r)
        for tl, d in viec:
            os.makedirs(f'{OUT}/{tl}', exist_ok=True)
            df[(df.thiet_lap == tl) & (df.dang == d)].to_csv(tep(tl, d) + '.tmp', index=False, encoding='utf-8-sig'); os.replace(tep(tl, d) + '.tmp', tep(tl, d))
        for (tl, d), x in df.groupby(['thiet_lap', 'dang'] if not QUICK else ['thiet_lap', lambda i: 'tat ca'], sort=False):
            print(f'{tl:22s} Dang {d}: {(x.ket_qua == "Đúng").sum()}/{len(x)} dung, KXD {(x.ket_qua == "KXĐ").sum()}, {x.token.mean():.0f} token/cau, '
                  f'{x.luot_goi.mean():.1f} luot goi, loi {x.luot_loi.sum()}', flush=True)
        print(f'   lo nay {giay/60:.1f} phut, {df.token.sum()/giay:.0f} token/giay', flush=True)

if __name__ == '__main__': main()
