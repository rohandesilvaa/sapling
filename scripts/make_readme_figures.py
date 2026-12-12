"""Build the README figures for Sapling as standalone SVG files.

Usage: python3 scripts/make_readme_figures.py
Reads logs/pretrain/*.json|txt and model/tokenizer_stats.json, writes docs/*.svg.
"""
import json
import re
import sys
from pathlib import Path
from html import escape

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
OUT.mkdir(exist_ok=True)

# Brand (from webui/static/style.css)
BG = "#F9FBF9"
LINE = "#D2DCD5"
GRID = "#E3EAE5"
INK = "#14281F"
INK2 = "#4E6258"
EN = "#1E7A4D"      # validated pair with SI (dataviz validator: all checks pass)
SI = "#8A55C8"
NEUTRAL = "#A9B6AF"
LEAF = "#2E9A63"
SHOOT = "#C6E07A"
FONT = "ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"

LOGO = """
  <g transform="translate(-2.4 -1.2)">
    <path d="M30.1 53.4 C30.4 46.2 30.9 39.6 32.4 34.6 C32.75 39.8 32.95 46.6 33.3 53.4 A1.6 1.6 0 0 1 30.1 53.4 Z" fill="{stem}"/>
    <g transform="translate(32.4 34.6) rotate(-42)">
      <path fill-rule="evenodd" fill="{leaf}" d="M0 0 C7.6 -11.6 23.6 -12 31.5 -0.6 C23.4 9.6 8 9.4 0 0 Z M2.6 -0.55 C9.5 -1.75 17.4 -1.65 25.2 -0.62 C17.4 -0.3 9.5 0.3 2.6 0.55 A0.55 0.55 0 0 1 2.6 -0.55 Z"/>
    </g>
    <g transform="translate(32 36.2) rotate(-150) scale(1 -1)">
      <path fill-rule="evenodd" fill="{shoot}" d="M0 0 C5.6 -8.6 17.4 -8.9 23.2 -0.45 C17.2 7.1 5.9 6.9 0 0 Z M2.2 -0.45 C7.1 -1.35 12.8 -1.3 18.5 -0.5 C12.8 -0.25 7.1 0.25 2.2 0.45 A0.45 0.45 0 0 1 2.2 -0.45 Z"/>
    </g>
  </g>"""


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{escape(title)}" font-family="{FONT}">\n'
            f'<title>{escape(title)}</title>\n'
            f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{BG}" stroke="{LINE}"/>\n'
            f'{body}\n</svg>\n')


def text(x, y, s, size=13, fill=INK, weight=400, anchor="start", family=None, extra=""):
    fam = f' font-family="{family}"' if family else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}"{fam} {extra}>{escape(s)}</text>')


# ------------------------------------------------------------------ banner
def banner():
    w, h = 1200, 330
    b = [f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
         f'<stop offset="0" stop-color="#F3F8F4"/><stop offset="1" stop-color="#E4EFE7"/></linearGradient></defs>',
         f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="url(#g)" stroke="{LINE}"/>',
         # faint large mark on the right
         f'<g transform="translate(905 20) scale(4.6)" opacity="0.10">' + LOGO.format(stem=INK, leaf=INK, shoot=INK) + '</g>',
         f'<g transform="translate(56 54) scale(1.55)">' + LOGO.format(stem="#17603E", leaf="#1E7B4E", shoot="#8FC255") + '</g>',
         text(160, 118, "Sapling", 62, INK, 700, extra='letter-spacing="-1.5"'),
         text(160, 156, "A small English + Sinhala language model, trained from scratch.", 22, INK2),
         text(160, 186, "ඉංග්‍රීසි සහ සිංහල භාෂා දෙකම තේරෙන, මුල සිටම පුහුණු කළ කුඩා භාෂා ආකෘතියක්.", 17, INK2,
              extra='font-family="\'Noto Sans Sinhala\', \'Iskoola Pota\', \'Sinhala Sangam MN\', sans-serif"')]
    stats = [("107M", "parameters"), ("2.0B", "pretraining tokens"), ("24k", "EN + SI vocab"),
             ("10×", "Sinhala tokenizer gain"), ("$0", "compute: free Kaggle T4s")]
    x0, y0, cw, gap = 56, 226, 206, 14
    for i, (big, small) in enumerate(stats):
        x = x0 + i * (cw + gap)
        b.append(f'<rect x="{x}" y="{y0}" width="{cw}" height="70" rx="10" fill="#FFFFFF" fill-opacity="0.75" stroke="{LINE}"/>')
        b.append(text(x + 18, y0 + 38, big, 27, EN if i != 3 else SI, 700))
        b.append(text(x + 18, y0 + 58, small, 13, INK2))
    s = svg(w, h, "\n".join(b), "Sapling: a small English and Sinhala language model trained from scratch")
    s = s.replace(f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{BG}" stroke="{LINE}"/>\n', "", 1)
    (OUT / "banner.svg").write_text(s)


# ------------------------------------------------------------------ pipeline
def pipeline():
    w, h = 1200, 300
    stages = [
        ("1", "Data", ["FineWeb-Edu", "Cosmopedia v2", "FineWeb-2 + Sinhala-1.5B"]),
        ("2", "Tokenizer", ["Byte-level BPE, 24k", "Sinhala-aware split", "+ ZWJ normalizer"]),
        ("3", "Pretrain", ["2.0B tokens", "EN 65% · SI 35%", "3 sessions, ~24k tok/s"]),
        ("4", "Chat SFT", ["~166k EN + SI chats", "1.9 h on 2× T4", "answer loss 3.28 → 1.88"]),
        ("5", "Evaluate", ["186 probes × 5 answers", "v1 → v2 → v3", "honest error report"]),
        ("6", "Serve", ["Local web chat UI", "OpenAI-style API", "CPU / MPS / CUDA"]),
    ]
    b = [text(40, 48, "Training pipeline", 20, INK, 700),
         text(40, 72, "Everything from raw text to a chat model runs on free Kaggle GPUs (2× Tesla T4).", 14, INK2)]
    n = len(stages)
    bw, bh, gap, y = 170, 150, 22, 104
    x0 = (w - (n * bw + (n - 1) * gap)) / 2
    for i, (num, name, lines) in enumerate(stages):
        x = x0 + i * (bw + gap)
        accent = SI if name == "Tokenizer" else EN
        b.append(f'<rect x="{x:.1f}" y="{y}" width="{bw}" height="{bh}" rx="12" fill="#FFFFFF" stroke="{LINE}"/>')
        b.append(f'<rect x="{x:.1f}" y="{y}" width="{bw}" height="5" rx="2.5" fill="{accent}"/>')
        b.append(f'<circle cx="{x+26:.1f}" cy="{y+34}" r="13" fill="{accent}"/>')
        b.append(text(x + 26, y + 39, num, 13, "#FFFFFF", 700, "middle"))
        b.append(text(x + 48, y + 40, name, 17, INK, 700))
        for j, ln in enumerate(lines):
            b.append(text(x + 16, y + 76 + j * 22, ln, 12.5, INK2))
        if i < n - 1:
            ax = x + bw + 3
            b.append(f'<path d="M{ax:.1f} {y+bh/2} h{gap-8}" stroke="{NEUTRAL}" stroke-width="2" stroke-linecap="round"/>')
            b.append(f'<path d="M{ax+gap-11:.1f} {y+bh/2-4} l5 4 l-5 4" fill="none" stroke="{NEUTRAL}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')
    b.append(text(w / 2, 284, "Purple marks the Sinhala-specific work; green is the standard LLM pipeline.", 12.5, INK2, anchor="middle"))
    (OUT / "pipeline.svg").write_text(svg(w, h, "\n".join(b), "Sapling training pipeline"))


# ------------------------------------------------------------------ architecture
def architecture():
    w, h = 1200, 680
    b = [text(40, 48, "Model architecture: Sapling-100M", 20, INK, 700),
         text(40, 72, "Decoder-only Transformer (Qwen3-style), 12 layers × 768 hidden, ~107M parameters.", 14, INK2)]
    cx, bw = 330, 340
    x = cx - bw / 2

    def box(top, hgt, label, sub=None, fill="#FFFFFF", stroke=LINE, color=INK, size=15):
        out = [f'<rect x="{x:.1f}" y="{top:.1f}" width="{bw}" height="{hgt}" rx="10" fill="{fill}" stroke="{stroke}"/>']
        if sub:
            out.append(text(cx, top + hgt / 2 - 3, label, size, color, 700, "middle"))
            out.append(text(cx, top + hgt / 2 + 15, sub, 12, INK2, 400, "middle"))
        else:
            out.append(text(cx, top + hgt / 2 + 5, label, size, color, 700, "middle"))
        return out

    def up(y_from, y_to, xx=None):
        xx = cx if xx is None else xx
        return [f'<path d="M{xx} {y_from:.1f} V{y_to+1:.1f}" stroke="{NEUTRAL}" stroke-width="2"/>',
                f'<path d="M{xx-5} {y_to+7:.1f} L{xx} {y_to+1:.1f} L{xx+5} {y_to+7:.1f}" fill="none" stroke="{NEUTRAL}" '
                f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>']

    def plus(yc):
        return [f'<circle cx="{cx}" cy="{yc:.1f}" r="9" fill="{BG}" stroke="{LEAF}" stroke-width="1.75"/>',
                f'<path d="M{cx-4.5} {yc:.1f} H{cx+4.5} M{cx} {yc-4.5:.1f} V{yc+4.5:.1f}" stroke="{LEAF}" stroke-width="1.75" stroke-linecap="round"/>']

    # bottom stack
    inp_t, inp_h = 616, 44
    tok_t, tok_h = 548, 46
    emb_t, emb_h = 480, 46
    b += box(inp_t, inp_h, "Input text (English / සිංහල)", size=14)
    b += up(inp_t, tok_t + tok_h)
    b += box(tok_t, tok_h, "Sapling tokenizer", "byte-level BPE · 24k vocab · Sinhala-aware",
             fill="#F4EFFB", stroke="#D9C9EE", color=SI)
    b += up(tok_t, emb_t + emb_h)
    b += box(emb_t, emb_h, "Token embedding", "24,000 × 768 (tied with output head)")

    # transformer block, laid out bottom-up
    Bk = 458
    y_a = Bk - 16
    r1b = y_a - 10; r1t = r1b - 26
    atb = r1t - 14; att = atb - 50
    y_b = att - 17
    r2b = y_b - 17; r2t = r2b - 26
    ffb = r2t - 14; fft = ffb - 50
    y_c = fft - 17
    Tk = y_c - 28
    b.append(f'<rect x="{x-34:.1f}" y="{Tk:.1f}" width="{bw+68}" height="{Bk-Tk:.1f}" rx="14" fill="#EEF5F0" stroke="{EN}"/>')
    b.append(text(x - 20, Tk + 22, "× 12 layers", 13, EN, 700))
    b += up(emb_t, y_a - 3)                       # embedding → block entry
    b.append(f'<circle cx="{cx}" cy="{y_a}" r="3.5" fill="{LEAF}"/>')
    b += up(y_a, r1b)
    b += box(r1t, 26, "RMSNorm", size=13)
    b += up(r1t, atb)
    b += box(att, 50, "Grouped-query attention", "8 query / 4 KV heads · QK-norm · RoPE + YaRN", size=14)
    b += up(att, y_b + 9)
    b += plus(y_b)
    b += up(y_b - 9, r2b)
    b += box(r2t, 26, "RMSNorm", size=13)
    b += up(r2t, ffb)
    b += box(fft, 50, "SwiGLU feed-forward", "gated MLP · 768 → 2,048 → 768", size=14)
    b += up(fft, y_c + 9)
    b += plus(y_c)
    # residual 1 (right side): y_a → y_b
    rx = x + bw + 18
    b.append(f'<path d="M{cx} {y_a} H{rx} V{y_b} H{cx+9}" fill="none" stroke="{LEAF}" stroke-width="1.5" stroke-linejoin="round"/>')
    # residual 2 (left side): y_b → y_c
    lx = x - 18
    b.append(f'<path d="M{cx-9} {y_b} H{lx} V{y_c} H{cx-9}" fill="none" stroke="{LEAF}" stroke-width="1.5" stroke-linejoin="round"/>')
    b.append(text(rx + 10, (y_a + y_b) / 2 + 4, "residual", 11.5, LEAF))
    b.append(text(lx - 10, (y_b + y_c) / 2 + 4, "residual", 11.5, LEAF, anchor="end"))
    # head
    head_t, head_h = 94, 40
    b += up(y_c - 9, head_t + head_h)
    b += box(head_t, head_h, "RMSNorm → LM head → next token", size=13)

    # specs table
    tx, ty2 = 640, 104
    rows = [("Parameters", "~107M"), ("Layers × hidden", "12 × 768"), ("Attention", "GQA, 8 Q / 4 KV heads, QK-norm"),
            ("Position", "RoPE (θ = 1e6) with YaRN scaling"), ("Feed-forward", "SwiGLU"), ("Norm", "RMSNorm, pre-norm"),
            ("Vocab", "24,000 (≈40% contain Sinhala)"), ("Context", "512 tokens in pretraining"),
            ("Embeddings", "Input / output weights tied"), ("Also in trainer/", "LoRA, DPO, GRPO, PPO, distillation")]
    b.append(f'<rect x="{tx}" y="{ty2}" width="520" height="{len(rows)*40+20}" rx="12" fill="#FFFFFF" stroke="{LINE}"/>')
    for i, (k, v) in enumerate(rows):
        yy = ty2 + 38 + i * 40
        if i:
            b.append(f'<path d="M{tx+18} {yy-25} H{tx+502}" stroke="{GRID}"/>')
        b.append(text(tx + 22, yy, k, 13.5, INK2))
        b.append(text(tx + 190, yy, v, 13.5, INK, 600))
    b.append(text(tx, 562, "Planned growth: Sapling-300M (1024 × 20) → Sapling-1B (1792 × 28),", 13, INK2))
    b.append(text(tx, 582, "sharing the same tokenizer and training pipeline.", 13, INK2))
    (OUT / "architecture.svg").write_text(svg(w, h, "\n".join(b), "Sapling-100M model architecture"))


# ------------------------------------------------------------------ loss curve
def loss_curve():
    pts = []
    for line in open(ROOT / "logs/pretrain/train_log.txt", encoding="utf-8"):
        m = re.search(r"\((\d+)/(\d+)\), loss: ([\d.]+)", line)
        if m:
            pts.append((int(m.group(1)), float(m.group(3))))
    prog = json.load(open(ROOT / "logs/pretrain/pretrain_768_progress.json"))
    tok_per_step = prog["tokens_seen"] / prog["step"]
    k = 15
    sm = []
    for i in range(len(pts)):
        win = pts[max(0, i - k + 1): i + 1]
        sm.append((pts[i][0] * tok_per_step / 1e9, sum(p[1] for p in win) / len(win)))
    ev = json.load(open(ROOT / "logs/pretrain/eval_history.json"))

    w, h = 1200, 480
    L, R, T, B = 86, 230, 104, 404
    xmax, ymin, ymax = 2.0, 2.5, 6.5

    def X(v): return L + (v / xmax) * (w - L - R)
    def Y(v): return T + (ymax - v) / (ymax - ymin) * (B - T)

    b = [text(40, 48, "Pretraining loss: Sapling-100M", 20, INK, 700),
         text(40, 72, "Training loss (moving average) over 2.0B tokens, and held-out validation loss for each language.", 14, INK2),
         f'<defs><clipPath id="plot"><rect x="{L}" y="{T-2}" width="{w-L-R}" height="{B-T+2}"/></clipPath></defs>']
    for v in [3, 4, 5, 6]:
        b.append(f'<path d="M{L} {Y(v):.1f} H{w-R}" stroke="{GRID}"/>')
        b.append(text(L - 12, Y(v) + 4, f"{v}", 12, INK2, anchor="end"))
    for v in [0, 0.5, 1.0, 1.5, 2.0]:
        b.append(text(X(v), B + 24, f"{v:g}B" if v else "0", 12, INK2, anchor="middle"))
    b.append(f'<path d="M{L} {B} H{w-R}" stroke="{LINE}"/>')
    b.append(text((L + w - R) / 2, B + 50, "Tokens seen", 12.5, INK2, anchor="middle"))
    b.append(text(L - 50, (T + B) / 2, "Loss", 12.5, INK2, anchor="middle", extra=f'transform="rotate(-90 {L-50} {(T+B)/2})"'))
    d = "M" + " L".join(f"{X(a):.1f} {Y(c):.1f}" for a, c in sm)
    b.append(f'<path d="{d}" fill="none" stroke="{INK2}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" clip-path="url(#plot)"/>')
    b.append(text(X(0.075), T + 14, f"↑ starts at {pts[0][1]:.1f}", 12, INK2))
    # label the training line where it is flat
    i_lab = min(range(len(sm)), key=lambda i: abs(sm[i][0] - 0.45))
    b.append(text(X(sm[i_lab][0]), Y(sm[i_lab][1]) - 30, "training loss (EN + SI mix)", 12.5, INK2, 600, "middle"))
    for key, col, name in [("en_val_loss", EN, "English"), ("si_val_loss", SI, "Sinhala")]:
        xs = [(e["tokens_seen"] / 1e9, e[key]) for e in ev]
        d = "M" + " L".join(f"{X(a):.1f} {Y(c):.1f}" for a, c in xs)
        b.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2" stroke-linecap="round"/>')
        for a, c in xs:
            b.append(f'<circle cx="{X(a):.1f}" cy="{Y(c):.1f}" r="5" fill="{col}" stroke="{BG}" stroke-width="2"/>')
        a, c = xs[-1]
        b.append(text(X(a) + 16, Y(c) + 5, f"{name} val loss  {c:.2f}", 13.5, INK, 700))
    b.append(text(w - 40, B + 50, "Data: logs/pretrain/", 11.5, INK2, anchor="end", family=MONO))
    (OUT / "pretrain_loss.svg").write_text(svg(w, h, "\n".join(b), "Sapling-100M pretraining loss curve"))


# ------------------------------------------------------------------ tokenizer
def tokenizer_chart():
    st = json.load(open(ROOT / "model/tokenizer_stats.json"))
    rows = [("English", st["english_chars_per_token_minimind"], st["english_chars_per_token"]),
            ("Sinhala", st["sinhala_chars_per_token_minimind"], st["sinhala_chars_per_token"])]
    w, h = 1200, 356
    L, R = 250, 210
    T = 118
    vmax = 5.0

    def X(v): return L + v / vmax * (w - L - R)

    b = [text(40, 48, "Tokenizer efficiency: characters per token (higher is better)", 20, INK, 700),
         text(40, 72, "Sapling's Sinhala-aware split keeps vowel signs and ZWJ inside words, so Sinhala needs 10× fewer tokens.", 14, INK2)]
    # legend
    b.append(f'<rect x="{w-R-260}" y="88" width="12" height="12" rx="3" fill="{NEUTRAL}"/>')
    b.append(text(w - R - 242, 99, "MiniMind tokenizer (6.4k)", 12.5, INK2))
    b.append(f'<rect x="{w-R-60}" y="88" width="12" height="12" rx="3" fill="{EN}"/>')
    b.append(text(w - R - 42, 99, "Sapling (24k)", 12.5, INK2))
    for v in [0, 1, 2, 3, 4, 5]:
        b.append(f'<path d="M{X(v):.1f} {T} V{T+178}" stroke="{GRID}"/>')
        b.append(text(X(v), T + 198, f"{v}", 12, INK2, anchor="middle"))
    bar = 22
    for i, (lang, a, s) in enumerate(rows):
        y = T + 18 + i * 86
        b.append(text(L - 20, y + bar + 6, lang, 15, INK, 700, "end"))
        for j, (v, col) in enumerate([(a, NEUTRAL), (s, EN)]):
            yy = y + j * (bar + 2)
            wpx = X(v) - L
            b.append(f'<path d="M{L} {yy} H{L+wpx-4:.1f} a4 4 0 0 1 4 4 V{yy+bar-4} a4 4 0 0 1 -4 4 H{L} Z" fill="{col}"/>')
            b.append(text(L + wpx + 8, yy + 16, f"{v:.2f}", 13, INK, 600))
        if lang == "Sinhala":
            b.append(text(X(s) + 52, y + 40, f"{s/a:.0f}× more text per token", 13.5, INK, 700))
    b.append(text(w - 40, h - 14, "Data: model/tokenizer_stats.json", 11.5, INK2, anchor="end", family=MONO))
    (OUT / "tokenizer.svg").write_text(svg(w, h, "\n".join(b), "Tokenizer characters per token, MiniMind vs Sapling"))


banner()
pipeline()
architecture()
loss_curve()
tokenizer_chart()
print("wrote", sorted(p.name for p in OUT.glob("*.svg")))
