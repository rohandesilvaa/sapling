# Runs every probe: 1 greedy answer + 4 sampled answers (temperature 0.7, top_p 0.9,
# repetition penalty 1.1, the web chat defaults). Writes results.jsonl, one line per probe.
# Usage (from the Sapling folder): python3 logs/sft_v1_eval/run_probes.py [weight_file] [results_file]
# e.g. python3 logs/sft_v1_eval/run_probes.py out/full_sft_768.pth results_v2.jsonl
import json, os, sys, time
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
os.chdir(ROOT)
from transformers import AutoTokenizer
from model.model_sapling import SaplingConfig, SaplingForCausalLM
from probes import PROBES

WEIGHT = sys.argv[1] if len(sys.argv) > 1 else "out/full_sft_768.pth"
OUT = os.path.join(HERE, sys.argv[2] if len(sys.argv) > 2 else "results.jsonl")
MAX_NEW, SAMPLES = 300, 4

tok = AutoTokenizer.from_pretrained("model")
model = SaplingForCausalLM(SaplingConfig(hidden_size=768, num_hidden_layers=12))
model.load_state_dict(torch.load(WEIGHT, map_location="cpu"), strict=True)
model = model.float().eval()
torch.set_grad_enabled(False)
EOS = tok.eos_token_id


def generate(convo, sample, n=1, seed=0):
    text = tok.apply_chat_template(convo, tokenize=False, add_generation_prompt=True)
    ids = tok(text, return_tensors="pt")
    torch.manual_seed(seed)
    out = model.generate(inputs=ids["input_ids"], attention_mask=ids["attention_mask"], max_new_tokens=MAX_NEW,
                         do_sample=sample, temperature=0.7, top_p=0.9, repetition_penalty=1.1,
                         num_return_sequences=n, pad_token_id=tok.pad_token_id, eos_token_id=EOS)
    plen = ids["input_ids"].shape[1]
    answers = []
    for row in out:
        gen = row[plen:].tolist()
        n_tok = gen.index(EOS) if EOS in gen else len(gen)
        answers.append({"text": tok.decode(gen[:n_tok], skip_special_tokens=True).strip(),
                        "tokens": n_tok, "hit_max": EOS not in gen})
    return answers


done = set()
if os.path.exists(OUT):
    done = {json.loads(l)["id"] for l in open(OUT, encoding="utf-8")}
start = time.time()
with open(OUT, "a", encoding="utf-8") as f:
    for i, p in enumerate(PROBES):
        if p["id"] in done:
            continue
        convo = [{"role": "system", "content": p["system"]}] if p.get("system") else []
        history = []
        for turn in p["turns"][:-1]:                      # earlier turns: greedy answers
            convo.append({"role": "user", "content": turn})
            a = generate(convo, sample=False)[0]["text"]
            convo.append({"role": "assistant", "content": a})
            history.append({"user": turn, "assistant": a})
        convo.append({"role": "user", "content": p["turns"][-1]})
        answers = generate(convo, sample=False) + generate(convo, sample=True, n=SAMPLES, seed=i)
        rec = {**p, "history": history, "answers": answers}
        f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
        print(f"[{i + 1}/{len(PROBES)}] {time.time() - start:5.0f}s  {p['id']}", flush=True)
print("done")
