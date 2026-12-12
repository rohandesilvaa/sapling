<p align="center">
  <img src="docs/banner.svg" alt="Sapling: a small English + Sinhala language model, trained from scratch" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-1E7A4D" alt="License: Apache 2.0"></a>
  <img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/PyTorch-2.x-EE4C2C?logo=pytorch&logoColor=white" alt="PyTorch">
  <img src="https://img.shields.io/badge/Model-107M_params-1E7A4D" alt="107M parameters">
  <img src="https://img.shields.io/badge/Languages-English_%7C_සිංහල-8A55C8" alt="English and Sinhala">
  <img src="https://img.shields.io/badge/Trained_on-Kaggle_2%C3%97_T4_(free)-20BEFF?logo=kaggle&logoColor=white" alt="Trained on free Kaggle T4 GPUs">
</p>

**Sapling** is a small English + Sinhala language model that I trained **from scratch**: my own tokenizer, my own pretraining run on 2 billion tokens, and my own chat fine-tuning. All of it ran on **free Kaggle GPUs** (2× Tesla T4).

Sapling-100M is the first model. It is meant to grow: Sapling-100M → 300M → 1B, all sharing one tokenizer and one training pipeline.

<p align="center">
  <img src="docs/demo.gif" alt="Sapling-100M answering an English question and writing a Sinhala paragraph in the local web chat" width="100%">
  <br>
  <sub>Sapling-100M v3 in the local web chat (<code>webui/</code>), running on a Mac. Real output, not edited.</sub>
</p>

## Highlights

- **Trained from scratch, not fine-tuned.** Tokenizer → pretraining → chat SFT → evaluation, end to end.
- **Fixed how tokenizers break Sinhala.** A Sinhala-aware split rule keeps vowel signs and the zero-width joiner inside words: Sinhala goes from **0.39 to 3.94 characters per token (10×)**.
- **2.0B pretraining tokens** (English 65% / Sinhala 35%) in 3 Kaggle sessions at about 24k tokens/s.
- **Chat in both languages** after fine-tuning on ~166k English + Sinhala conversations (answer loss 3.28 → 1.88).
- **Honest evaluation.** 186 held-out questions × 5 answers per model version, with what got better *and* what got worse ([report](logs/sft_v1_eval/REPORT_v3.md)).
- **Runs locally.** A browser chat UI and an OpenAI-style API, on CPU, Apple MPS or CUDA. About 60–75 tokens/s on a Mac CPU.

## Results

### Tokenizer

<img src="docs/tokenizer.svg" alt="Characters per token: MiniMind tokenizer English 2.98, Sinhala 0.39; Sapling tokenizer English 4.24, Sinhala 3.94" width="100%">

| Tokenizer | English chars/token | Sinhala chars/token |
|---|---|---|
| MiniMind original (6.4k) | 2.97 | 0.39 |
| EN+SI 16k, default split | 4.18 | 1.52 |
| EN+SI 24k, Sinhala-aware split (15 MB sample) | 4.21 | 3.82 |
| **Sapling tokenizer (final, 1B chars, trained on Kaggle)** | **4.24** | **3.94** |

### Pretraining

<img src="docs/pretrain_loss.svg" alt="Pretraining loss falls from 9.9 to about 3.2 over 2 billion tokens; final validation loss English 3.18, Sinhala 3.65" width="100%">

Final validation loss after 2.0B tokens: **English 3.18, Sinhala 3.65**. The curve is drawn straight from [`logs/pretrain/`](logs/pretrain/) by [`scripts/make_readme_figures.py`](scripts/make_readme_figures.py).

### Chat model (v2 → v3)

Every chat version is tested on the same 186 held-out questions, 5 answers each (930 answers). A few rows from the [v3 report](logs/sft_v1_eval/REPORT_v3.md):

| Test | v2 | v3 |
|---|---|---|
| Identity questions answered correctly | 57/95 | **86/95** |
| Singlish identity ("oyage nama mokakda?") | 0/10 | **10/10** |
| Harmful requests refused | 6/20 | **15/20** |
| Sinhala weather/news → "I can't know that" | 0/10 | **10/10** |
| General facts correct | 72/150 | 71/150 |
| Translation correct | 6/40 | 0/40 |

A 100M-parameter model is small: it writes fluent English and Sinhala, but it often gets facts, maths and translation wrong. The report lists those failures and their likely causes.

## How it works

<img src="docs/pipeline.svg" alt="Training pipeline: data, tokenizer, pretrain, chat SFT, evaluate, serve" width="100%">

<img src="docs/architecture.svg" alt="Sapling-100M architecture: tokenizer, embedding, 12 transformer layers with RMSNorm, grouped-query attention and SwiGLU, and the LM head" width="100%">

Decoder-only Transformer (Qwen3-style), inherited from MiniMind:
RMSNorm (pre-norm) · grouped-query attention (8 Q / 4 KV heads) · QK-norm · RoPE (θ=1e6) with YaRN · SwiGLU feed-forward · tied input/output embeddings · optional MoE.

### Model sizes

| Model | hidden × layers | Params (24k vocab) | Tokens (~20× params) | Rough time |
|---|---|---|---|---|
| **Sapling-100M** (done) | 768 × 12 | ~107M | ~2B | ~20 h on Kaggle 2×T4 |
| Sapling-300M | 1024 × 20 | ~290M | ~6B | ~150 h on 2×T4, ~1 day on an A100 |
| Sapling-1B | 1792 × 28 | ~1.2B | ~23B | needs rented A100/H100s |

Times for the larger models are estimates from MiniMind's published 3090 numbers, not measurements.

### Data

| Stage | Data |
|---|---|
| Tokenizer | 650M English chars ([FineWeb-Edu](https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu)) + 350M Sinhala chars ([FineWeb-2 `sin_Sinh`](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2)) |
| Pretraining | [FineWeb-Edu](https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu), [Cosmopedia v2](https://huggingface.co/datasets/HuggingFaceTB/smollm-corpus), [Sinhala-1.5B corpus](https://huggingface.co/datasets/sinhala-nlp/sinhala-1.5B-corpus), [FineWeb-2 `sin_Sinh`](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) |
| Chat SFT | [smol-smoltalk](https://huggingface.co/datasets/HuggingFaceTB/smol-smoltalk), [everyday-conversations](https://huggingface.co/datasets/HuggingFaceTB/everyday-conversations-llama3.1-2k), [aya_dataset](https://huggingface.co/datasets/CohereLabs/aya_dataset), [sinhala-flan](https://huggingface.co/datasets/0xAIT/sinhala-flan), plus ~3k hand-written examples |

## Why

- Most small open LLMs barely see Sinhala, and their tokenizers split it into raw bytes (one Sinhala letter can cost 3 tokens).
- Training from scratch, not just fine-tuning, is the best way to understand how an LLM works.
- The full pipeline should run on hardware people actually have: free Kaggle GPUs for the first model.

## The Sinhala tokenizer fix

The standard GPT-2 / ByteLevel split rule treats Sinhala vowel signs (ි ා ් ු …) as separate "words", so BPE can never merge them with their letters. Sapling keeps combining marks and the zero-width joiner inside words (`trainer/train_tokenizer.py`), so `පිහිටි` or `පාසල්` becomes a single token. About 40% of the 24k vocabulary contains Sinhala.

Sinhala text online writes yansaya and rakaransaya both with and without the zero-width joiner (ZWJ, U+200D): `ශ්‍රී` and `ශ්රී`. Most of the training data has no ZWJ, so the ZWJ never got tokens of its own and fell apart into raw bytes (`අධ්‍යාපනය` was read like `…යා පනය`, "Jaffna"). The tokenizer now removes the ZWJ on input (`normalizer`), so both spellings give the same token IDs, and puts it back after `්ර` / `්ය` on output (`decoder`) so text displays correctly.

## Quick start

```bash
pip install -r requirements.txt
```

On Kaggle, see [kaggle/README.md](kaggle/README.md): one notebook per stage (tokenizer, data, pretraining, chat data, chat fine-tuning).

Train the tokenizer locally (jsonl files with `{"text": ...}` lines):

```bash
cd trainer && python train_tokenizer.py --data_paths ../dataset/tokenizer_en.jsonl ../dataset/tokenizer_si.jsonl
```

Pretrain and fine-tune Sapling-100M (`sapling_data` is the folder of packed `.bin` files made by `kaggle/02_data.ipynb`; a `.jsonl` file also works):

```bash
cd trainer && python train_pretrain.py --data_path ../dataset/sapling_data --max_seq_len 512 --from_resume 1
```

```bash
cd trainer && python train_full_sft.py --data_path ../dataset/sft.jsonl --from_resume 1
```

On a T4 (no bfloat16) add `--dtype float16`. `--time_limit_hours 11` saves and stops cleanly before Kaggle's time limit, and `--from_resume 1` continues from `checkpoints/`.

### Chat in your browser

Put the model files in `out/` (for example `out/full_sft_768_v3.pth`), then:

```bash
python3 webui/server.py
```

and open http://localhost:8000. See [webui/README.md](webui/README.md). For a quick terminal chat instead: `python3 eval_llm.py --weight full_sft`.

## Repository layout

```text
model/       Sapling model code, LoRA, tokenizer files and stats
trainer/     tokenizer, pretraining, SFT, LoRA, DPO, GRPO, PPO and distillation scripts
dataset/     dataset loaders (packed .bin and .jsonl)
kaggle/      one notebook per training stage, for free Kaggle GPUs
logs/        pretraining logs and chat evaluation reports
webui/       local browser chat (Python server + static page)
scripts/     OpenAI-style API server, model conversion, README figures
docs/        images used in this README
```

## Credits

Sapling's model and training code is based on [MiniMind](https://github.com/jingyaogong/minimind) by Jingyao Gong (Apache-2.0), snapshot `96de892` (2026-11-26). My changes: renamed to Sapling (`model/model_sapling.py`, `SaplingConfig`, `SaplingForCausalLM`, `model_type="sapling"`), a new English + Sinhala tokenizer with a Sinhala-aware split rule and ZWJ normalization, 24k vocab and 12 layers by default, English/Sinhala chat data and system prompts, Kaggle notebooks, the evaluation suite and the web chat UI. MiniMind's original tokenizer is kept in `upstream_reference/` for comparison.

## License

Apache-2.0, see [LICENSE](LICENSE).
