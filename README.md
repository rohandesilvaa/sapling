# 🌱 Sapling

**A small English + Sinhala language model, trained from scratch.**

Sapling starts as a ~100M-parameter model that anyone can train on free GPUs (Kaggle), and is meant to grow: Sapling-100M → 300M → 1B, all sharing one tokenizer and one training pipeline.

> Status: tokenizer done (English 4.24, Sinhala 3.94 chars/token). Pretraining data built (2.0B tokens, English 65% / Sinhala 35%). Sapling-100M pretraining finished (2.0B tokens, 3 Kaggle sessions, ~24k tokens/s on 2×T4; validation loss English 3.18 / Sinhala 3.65). Chat data built (~166k English + Sinhala conversations, `kaggle/04_sft_data.ipynb`); chat fine-tuning finished (`kaggle/05_sft.ipynb`, 1.9 h on 2×T4; answer loss 3.28 → 1.88).

---

## Why

- Most small open LLMs barely see Sinhala, and their tokenizers split it into raw bytes (one Sinhala letter can cost 3 tokens).
- Training from scratch, not just fine-tuning, is the best way to understand how an LLM works.
- The full pipeline should run on hardware people actually have: free Kaggle GPUs for the first model.

## Plan

| Stage | What | Data (planned) |
|---|---|---|
| 0. Tokenizer | Byte-level BPE, 24k vocab, English + Sinhala | FineWeb-Edu + FineWeb-2 / Sinhala-1.5B corpus samples |
| 1. Pretrain | Next-token prediction, English ~65% / Sinhala ~35% | [FineWeb-Edu](https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu), [Cosmopedia v2](https://huggingface.co/datasets/HuggingFaceTB/smollm-corpus), [Sinhala-1.5B corpus](https://huggingface.co/datasets/sinhala-nlp/sinhala-1.5B-corpus), [FineWeb-2 `sin_Sinh`](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) |
| 2. SFT | Chat in both languages | [smol-smoltalk](https://huggingface.co/datasets/HuggingFaceTB/smol-smoltalk), [everyday-conversations](https://huggingface.co/datasets/HuggingFaceTB/everyday-conversations-llama3.1-2k), [aya_dataset](https://huggingface.co/datasets/CohereLabs/aya_dataset), [sinhala-flan](https://huggingface.co/datasets/0xAIT/sinhala-flan) |
| 3. Optional | LoRA, DPO, GRPO, tool use | later |

### Model sizes

| Model | hidden × layers | Params (24k vocab) | Tokens (~20× params) | Rough time |
|---|---|---|---|---|
| **Sapling-100M** | 768 × 12 | ~107M | ~2B | ~20 h on Kaggle 2×T4 |
| Sapling-300M | 1024 × 20 | ~290M | ~6B | ~150 h on 2×T4, ~1 day on an A100 |
| Sapling-1B | 1792 × 28 | ~1.2B | ~23B | needs rented A100/H100s |

Times are estimates from MiniMind's published 3090 numbers, not measurements.

## Architecture

Decoder-only Transformer (Qwen3-style), inherited from MiniMind:
RMSNorm (pre-norm) · grouped-query attention (8 Q / 4 KV heads) · QK-norm · RoPE (θ=1e6) with YaRN · SwiGLU feed-forward · tied input/output embeddings · optional MoE.

## The Sinhala tokenizer fix

The standard GPT-2 / ByteLevel split rule treats Sinhala vowel signs (ි ා ් ු …) as separate "words", so BPE can never merge them with their letters. On a held-out sample:

| Tokenizer | English chars/token | Sinhala chars/token |
|---|---|---|
| MiniMind original (6.4k) | 2.97 | 0.39 |
| EN+SI 16k, default split | 4.18 | 1.52 |
| EN+SI 24k, Sinhala-aware split (15 MB sample) | 4.21 | 3.82 |
| **Sapling tokenizer (final, 1B chars, trained on Kaggle)** | **4.24** | **3.94** |

The final tokenizer (`model/tokenizer.json`) was trained on 650M English characters (FineWeb-Edu) and 350M Sinhala characters (FineWeb-2 `sin_Sinh`); stats are in `model/tokenizer_stats.json`. About 40% of its 24k vocab contains Sinhala.

Sapling keeps combining marks and the zero-width joiner inside words (`trainer/train_tokenizer.py`), so `පිහිටි` or `පාසල්` becomes a single token.

Sinhala text online writes yansaya and rakaransaya both with and without the zero-width joiner (ZWJ, U+200D): `ශ්‍රී` and `ශ්රී`. Most of the training data has no ZWJ, so the ZWJ never got tokens of its own and fell apart into raw bytes (`අධ්‍යාපනය` was read like `…යා පනය`, "Jaffna"). The tokenizer now removes the ZWJ on input (`normalizer`), so both spellings give the same token IDs as before, and puts it back after `්ර` / `්ය` on output (`decoder`) so text displays correctly. The model itself did not change.

## Quick start

```bash
pip install -r requirements.txt
```

On Kaggle, see [kaggle/README.md](kaggle/README.md) (the tokenizer notebook streams its own data).

Train the tokenizer locally (jsonl files with `{"text": ...}` lines):
```bash
cd trainer && python train_tokenizer.py --data_paths ../dataset/tokenizer_en.jsonl ../dataset/tokenizer_si.jsonl
```

Pretrain and fine-tune Sapling-100M:
`sapling_data` is the folder of packed `.bin` files made by `kaggle/02_data.ipynb` (a `.jsonl` file also works).
```bash
cd trainer && python train_pretrain.py --data_path ../dataset/sapling_data --max_seq_len 512 --from_resume 1
```
```bash
cd trainer && python train_full_sft.py --data_path ../dataset/sft.jsonl --from_resume 1
```

On a T4 (no bfloat16) add `--dtype float16`. `--time_limit_hours 11` saves and stops cleanly before a time limit, and `--from_resume 1` continues from `checkpoints/`.

## Chat in your browser

Put the model files in `out/` (for example `out/full_sft_768.pth`), then:
```bash
python3 webui/server.py
```
and open http://localhost:8000. New models appear when their `.pth` file is copied into `out/`. See [webui/README.md](webui/README.md).

For a quick terminal chat instead: `python3 eval_llm.py --weight full_sft`.

## Credits

Sapling's model and training code is based on [MiniMind](https://github.com/jingyaogong/minimind) by Jingyao Gong (Apache-2.0), snapshot `96de892` (2026-11-26). Changes so far: renamed to Sapling (`model/model_sapling.py`, `SaplingConfig`, `SaplingForCausalLM`, `model_type="sapling"`), English + Sinhala tokenizer with a Sinhala-aware split rule, 24k vocab and 12 layers (Sapling-100M) by default, English/Sinhala system prompts. MiniMind's original tokenizer is kept in `upstream_reference/` for comparison.

## License

Apache-2.0, see [LICENSE](LICENSE).
