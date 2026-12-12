#!/usr/bin/env python3
"""Sapling AI: a local web chat for Sapling models.

Run from the Sapling folder:
    python3 webui/server.py
then open http://localhost:8000

Models come from webui/models.json. Any other .pth file under out/ is added
automatically, so a newly trained model only needs to be copied into out/.
The model size (hidden size, layers, heads) is read from the file itself.
"""
import argparse
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
STATIC = WEB / "static"
MODELS_JSON = WEB / "models.json"
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402
from transformers import AutoTokenizer, TextIteratorStreamer  # noqa: E402
from model.model_sapling import SaplingConfig, SaplingForCausalLM  # noqa: E402

DEFAULT_CONTEXT = 1024   # tokens of conversation the model sees (prompt + answer)
MAX_LOADED = 2           # models kept in memory at once

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
    ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json",
    ".woff2": "font/woff2",
    ".webmanifest": "application/manifest+json",
}


# ----------------------------------------------------------------------------
# Model list
# ----------------------------------------------------------------------------
_shape_cache = {}  # path -> (mtime, info)


def read_shape(path: Path):
    """Read the model's size from the weight file without building the model."""
    mtime = path.stat().st_mtime
    hit = _shape_cache.get(str(path))
    if hit and hit[0] == mtime:
        return hit[1]
    sd = torch.load(path, map_location="cpu", mmap=True, weights_only=True)
    vocab, hidden = sd["model.embed_tokens.weight"].shape
    layers = 1 + max(int(k.split(".")[2]) for k in sd if k.startswith("model.layers."))
    head_dim = sd["model.layers.0.self_attn.q_norm.weight"].shape[0]
    heads = sd["model.layers.0.self_attn.q_proj.weight"].shape[0] // head_dim
    kv_heads = sd["model.layers.0.self_attn.k_proj.weight"].shape[0] // head_dim
    use_moe = any(".experts." in k for k in sd)
    gate = sd.get("model.layers.0.mlp.gate_proj.weight")
    tied = "lm_head.weight" not in sd or torch.equal(sd["lm_head.weight"], sd["model.embed_tokens.weight"])
    params = sum(v.numel() for k, v in sd.items() if not (tied and k == "lm_head.weight"))
    info = {
        "config": {
            "hidden_size": hidden, "num_hidden_layers": layers, "vocab_size": vocab,
            "num_attention_heads": heads, "num_key_value_heads": kv_heads, "head_dim": head_dim,
            "use_moe": use_moe, "tie_word_embeddings": tied,
            **({"intermediate_size": gate.shape[0]} if gate is not None else {}),
        },
        "params": params,
    }
    del sd
    _shape_cache[str(path)] = (mtime, info)
    return info


def list_models():
    """models.json entries first, then any other .pth found under out/."""
    entries = []
    try:
        entries = json.loads(MODELS_JSON.read_text(encoding="utf-8")).get("models", [])
    except FileNotFoundError:
        pass
    except json.JSONDecodeError as e:
        print(f"⚠️  webui/models.json has a mistake and was skipped: {e}")

    listed = {(ROOT / e["file"]).resolve() for e in entries if "file" in e}
    for path in sorted((ROOT / "out").rglob("*.pth")):
        if path.resolve() in listed or "checkpoint" in str(path) or "resume" in path.name:
            continue
        rel = path.relative_to(ROOT).as_posix()
        entries.append({
            "id": rel, "name": path.stem, "file": rel,
            "type": "base" if "pretrain" in path.stem else "chat",
            "about": "Found in the out folder. Give it a name in webui/models.json.",
        })

    models = []
    for e in entries:
        path = ROOT / e["file"]
        m = {
            "id": e.get("id", e["file"]), "name": e.get("name", Path(e["file"]).stem),
            "type": e.get("type", "chat"), "about": e.get("about", ""), "file": e["file"],
            "tokenizer": e.get("tokenizer", "model"), "context": e.get("context", DEFAULT_CONTEXT),
            "available": path.is_file(),
        }
        if m["available"]:
            try:
                shape = read_shape(path)
                m["params"] = shape["params"]
                m["config"] = {**shape["config"], **e.get("config", {})}
                m["size_mb"] = round(path.stat().st_size / 1e6, 1)
            except Exception as err:  # noqa: BLE001
                m["available"] = False
                m["problem"] = f"Could not read the file: {err}"
        else:
            m["problem"] = f"File not found: {e['file']}"
        m["loaded"] = m["id"] in _loaded
        models.append(m)
    return models


# ----------------------------------------------------------------------------
# Loading and generation
# ----------------------------------------------------------------------------
_loaded = {}        # id -> model (in order of last use)
_tokenizers = {}
_load_lock = threading.Lock()
_gen_lock = threading.Lock()   # one answer at a time (one shared computer)
DEVICE = "cpu"


def get_tokenizer(path):
    if path not in _tokenizers:
        _tokenizers[path] = AutoTokenizer.from_pretrained(str(ROOT / path))
    return _tokenizers[path]


def get_model(info):
    with _load_lock:
        if info["id"] in _loaded:
            _loaded[info["id"]] = _loaded.pop(info["id"])   # mark as recently used
            return _loaded[info["id"]]
        while len(_loaded) >= MAX_LOADED:
            old = next(iter(_loaded))
            del _loaded[old]
            print(f"   unloaded {old}")
        t = time.time()
        model = SaplingForCausalLM(SaplingConfig(**info["config"]))
        sd = torch.load(ROOT / info["file"], map_location="cpu", weights_only=True)
        model.load_state_dict(sd, strict=True)
        model = (model.half() if DEVICE == "cuda" else model.float()).eval().to(DEVICE)
        _loaded[info["id"]] = model
        print(f"   loaded {info['name']} on {DEVICE} in {time.time() - t:.1f}s")
        return model


class Stopped(Exception):
    pass


class StopStreamer(TextIteratorStreamer):
    """Streams text, counts new tokens, and stops when the browser presses Stop."""

    def __init__(self, tokenizer, stop_event):
        super().__init__(tokenizer, skip_prompt=True, skip_special_tokens=True)
        self.stop_event, self.count = stop_event, 0

    def put(self, value):
        if self.stop_event.is_set():
            raise Stopped()
        if not self.next_tokens_are_prompt:
            self.count += value.numel()
        super().put(value)


def build_prompt(info, tok, messages, max_new):
    """Chat models get the chat template with as much history as fits; base models
    just continue the last message's text."""
    if info["type"] == "base":
        return tok.bos_token + messages[-1]["content"]
    budget = max(128, info["context"] - max_new)
    convo = []
    for msg in reversed(messages):
        trial = [msg] + convo
        text = tok.apply_chat_template(trial, tokenize=False, add_generation_prompt=True)
        if convo and len(tok(text)["input_ids"]) > budget:
            break
        convo = trial
    if convo and convo[0]["role"] == "assistant":
        convo = convo[1:]
    return tok.apply_chat_template(convo, tokenize=False, add_generation_prompt=True)


# ----------------------------------------------------------------------------
# Web server
# ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "SaplingAI/1.0"

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/models":
            return self.send_json({"models": list_models(), "device": DEVICE})
        if path == "/":
            path = "/index.html"
        file = (STATIC / path.lstrip("/")).resolve()
        if STATIC not in file.parents or not file.is_file():
            return self.send_json({"error": "Not found"}, 404)
        body = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(file.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/chat":
            return self.send_json({"error": "Not found"}, 404)
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            messages = [m for m in req["messages"] if m.get("content", "").strip()]
            assert messages and messages[-1]["role"] == "user"
        except Exception:  # noqa: BLE001
            return self.send_json({"error": "Send a model id and a list of messages ending with the user's."}, 400)
        info = next((m for m in list_models() if m["id"] == req.get("model")), None)
        if info is None or not info["available"]:
            return self.send_json({"error": (info or {}).get("problem", "That model is not in the list.")}, 404)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        def emit(data):
            self.wfile.write(f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()

        stop = threading.Event()
        try:
            if not info["loaded"]:
                emit({"status": "loading"})
            model, tok = get_model(info), get_tokenizer(info["tokenizer"])
            max_new = int(min(max(req.get("max_new_tokens", 300), 16), 2048))
            prompt = build_prompt(info, tok, messages, max_new)
            ids = tok(prompt, return_tensors="pt").to(DEVICE)
            streamer = StopStreamer(tok, stop)
            result = {}

            def run():
                try:
                    model.generate(
                        inputs=ids["input_ids"], attention_mask=ids["attention_mask"],
                        max_new_tokens=max_new, do_sample=True, streamer=streamer,
                        temperature=float(min(max(req.get("temperature", 0.7), 0.05), 2.0)),
                        top_p=float(min(max(req.get("top_p", 0.9), 0.05), 1.0)),
                        repetition_penalty=float(min(max(req.get("repetition_penalty", 1.1), 1.0), 2.0)),
                        pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id,
                    )
                except Stopped:
                    result["stopped"] = True
                except Exception as err:  # noqa: BLE001
                    result["error"] = str(err)
                    streamer.end()

            with _gen_lock:
                emit({"status": "thinking"})
                start = time.time()
                worker = threading.Thread(target=run, daemon=True)
                worker.start()
                try:
                    for piece in streamer:
                        if piece:
                            emit({"text": piece})
                except (BrokenPipeError, ConnectionResetError):
                    stop.set()           # browser pressed Stop or closed the tab
                    worker.join()
                    return
                worker.join()
                secs = time.time() - start
                if "error" in result:
                    emit({"error": result["error"]})
                emit({"done": True, "tokens": streamer.count, "seconds": round(secs, 2),
                      "tps": round(streamer.count / secs, 1) if secs > 0 else 0,
                      "prompt_tokens": ids["input_ids"].shape[1]})
        except (BrokenPipeError, ConnectionResetError):
            stop.set()
        except Exception as err:  # noqa: BLE001
            try:
                emit({"error": str(err)})
            except Exception:  # noqa: BLE001
                pass


def pick_device(choice):
    if choice != "auto":
        return choice
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def main():
    global DEVICE
    ap = argparse.ArgumentParser(description="Sapling AI web chat")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets other computers on the same Wi-Fi open it")
    ap.add_argument("--device", default="auto", help="auto, cpu, cuda or mps")
    args = ap.parse_args()
    DEVICE = pick_device(args.device)
    torch.set_grad_enabled(False)

    print("\n🌱 Sapling AI")
    for m in list_models():
        mark = "✓" if m["available"] else "✗"
        size = f"{m['params'] / 1e6:.1f}M params" if m["available"] else m["problem"]
        print(f"   {mark} {m['name']:<24} {size}")
    print(f"\n   Device: {DEVICE}")
    print(f"   Open http://localhost:{args.port} in your browser (Ctrl+C to stop)\n")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
