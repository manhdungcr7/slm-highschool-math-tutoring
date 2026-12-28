"""Chạy trên Modal (GPU A100):  modal run --detach modal_chay.py
Zero-shot của các mô hình trên 171 câu gốc (DeepSeek và Llama chạy thêm 93 câu từ đề thi),
và ReAct-Calculator của Qwen3-4B trên 810 câu khi không viết sẵn "Thought:". Kết quả nằm trong volume kltn-doi-chung."""
import os, subprocess, threading
from pathlib import Path
import modal

H = Path(__file__).parent; P = H.parent / 'prompt'
app = modal.App('kltn-doi-chung'); vol = modal.Volume.from_name('kltn-doi-chung', create_if_missing=True)
image = modal.Image.debian_slim(python_version='3.12').pip_install('vllm==0.36.0', 'pandas', 'sympy')
if modal.is_local():
    for f in ('chay.py', 'may_tinh_a.py', 'may_tinh_b.py', 'prompts.json', 'cau_hoi_810.json'): image = image.add_local_file(P / f, f'/root/cp/{f}')
    for f in ('zero_shot.py', 'cau_hoi_264.json'): image = image.add_local_file(H / f, f'/root/zs/{f}')
W = '/vol/doi_chung'
TU = dict(image=image, gpu='A100', cpu=4, memory=16384, timeout=3000, retries=0, volumes={'/vol': vol})

def chay(lenh, **env):
    stop = threading.Event()
    def luu():
        while not stop.wait(60): vol.commit()
    threading.Thread(target=luu, daemon=True).start()
    try: return subprocess.run(['python', lenh], env=dict(os.environ, PYTHONUNBUFFERED='1', TOKENIZERS_PARALLELISM='false', HF_HOME='/vol/hf', **env)).returncode
    finally: stop.set(); vol.commit()

@app.function(**TU)
def zero_shot(mo_hinh, tap):
    print('MA THOAT', mo_hinh, chay('/root/zs/zero_shot.py', CP_MODEL=mo_hinh, ZS_OUT=W + '/zero_shot', ZS_TAP=tap), flush=True)

@app.function(**TU)
def khong_ep():
    print('MA THOAT', chay('/root/cp/chay.py', CP_OUT=W + '/khong_ep_thought', CP_THIET_LAP='react_calculator', CP_THAM_SO='0.3/1.2/42', CP_KHONG_EP='1', CP_CRLF='1', CP_NHOM='3'), flush=True)

@app.local_entrypoint()
def main():
    for m in ('deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B', 'unsloth/Llama-3.2-3B-Instruct'): zero_shot.spawn(m, 'goc_171,de_thi_93')
    for m in ('HuggingFaceTB/SmolLM3-3B', 'microsoft/Phi-4-mini-reasoning', 'Qwen/Qwen3-4B', 'Qwen/Qwen3-8B'): zero_shot.spawn(m, 'goc_171')
    khong_ep.spawn()
