# Running Sapling on Kaggle

## One-time setup: upload the code

1. On your computer, pack the code (no data, no checkpoints):
   ```bash
   ./kaggle/make_code_zip.sh
   ```
2. On Kaggle: **Datasets → New Dataset**, upload `kaggle/sapling-code.zip`, name it **`sapling-code`**. Kaggle unzips it for you.
3. When the code changes, run the script again and upload the zip as a **new version** of the same dataset.

Once the GitHub repo is public, you can skip this and set `SAPLING_GIT` in the notebook instead.

## Step 0: tokenizer (`01_tokenizer.ipynb`)

1. **Code → Import Notebook**, pick `kaggle/01_tokenizer.ipynb`.
2. Right panel:
   - **Accelerator: None** (CPU only, saves GPU hours)
   - **Internet: On** (needs a phone-verified Kaggle account)
   - **Add Input → Datasets → `sapling-code`**
3. Optional: set `QUICK_TEST = True` first for a few-minute dry run, then set it back to `False`.
4. **Save Version → Save & Run All (Commit)**. It runs in the background, so the browser can be closed.
5. When it finishes, open the version's **Output** tab and download `sapling_tokenizer/`:
   `tokenizer.json`, `tokenizer_config.json`, `tokenizer_stats.json`.
6. Copy `tokenizer.json` and `tokenizer_config.json` into `Sapling/model/`.

Check `tokenizer_stats.json`: English should be about 4+ chars/token, Sinhala about 3.5+, and 0 round-trip failures.

## Step 1: pretraining data (`02_data.ipynb`)

Makes the ~2B-token English + Sinhala dataset for Sapling-100M as packed `.bin` files.

1. First rebuild the code zip (it must now contain `model/tokenizer.json`) and upload it as a **new version** of `sapling-code`.
2. Import `kaggle/02_data.ipynb`. Settings: **Accelerator: None**, **Internet: On**, **Add Input → `sapling-code`**.
3. Optional dry run with `QUICK_TEST = True`, then set it back to `False`.
4. **Save Version → Save & Run All (Commit)**. Expect roughly 1–3 hours.
5. Check the last cells: `meta.json` file sizes, the decoded text samples, and the English/Sinhala share (about 65% / 35%).

Output: `sapling_data/` (~4 GB): `en_train.bin`, `si_train.bin`, `en_val.bin`, `si_val.bin`, `meta.json`. No need to download it: the pretraining notebook reads it directly as an input.

| Language | Train tokens | Sources |
|---|---|---|
| English | ~1.3B | FineWeb-Edu `sample-10BT` |
| Sinhala | ~0.7B | FineWeb-2 `sin_Sinh`, then HPLT 2.0 `sin_Sinh` (exact duplicates removed, docs must be at least half Sinhala script) |

## Step 2: pretraining (`03_pretrain.ipynb`)

Trains Sapling-100M on the `02_data` output. One full run is about 2 sessions of 11 hours (estimate), which fits in Kaggle's 30 GPU hours per week.

1. Rebuild the code zip and upload it as a **new version** of `sapling-code` (it has the new `--time_limit_hours` option).
2. Import `kaggle/03_pretrain.ipynb`. Settings: **Accelerator: GPU T4 x2**, **Internet: On**.
3. **Add Input**: `sapling-code` (Datasets) and your `02_data` notebook (**Your Work → Notebooks**).
4. Recommended first: `QUICK_TEST = True` and **Run All** in the editor (about 10 minutes). It checks GPU memory and prints the real speed (tokens/s) and how many sessions the full run needs. Then set it back to `False`.
5. **Save Version → Save & Run All (Commit)**. It trains for 11 hours, saves, and stops cleanly.
6. Next session: **Edit → Add Input → Your Work → Notebooks → this notebook** (latest version), then **Save & Run All** again. Cell 2 should print `Continuing: …% done`. Repeat until it prints `Pretraining finished`.

Each session also prints the English and Sinhala validation loss and a few generated samples, and keeps a history in `eval_history.json`. If you get "CUDA out of memory", set `BATCH_PER_GPU = 8` and `ACCUM = 32` (same tokens per update).

Output: `Sapling/out/pretrain_768.pth` (the model, fp16) and `Sapling/checkpoints/` (resume state).

## Step 3: chat data (`04_sft_data.ipynb`)

Builds the English + Sinhala chat examples for fine-tuning (SFT), about 170k conversations.

1. Make sure `sapling-code` is the latest version (it has the ZWJ tokenizer fix). The notebook stops with a message if it finds the old tokenizer.
2. Import `kaggle/04_sft_data.ipynb`. Settings: **Accelerator: None**, **Internet: On**, **Add Input → `sapling-code`**.
3. Cell 1 has the creator details Sapling gives when asked "Who made you?" or "Who is Rohan?" (`CREATOR`, `CREATOR_ABOUT` and their Sinhala versions). Change them there if needed.
4. Optional dry run with `QUICK_TEST = True`, then set it back to `False`.
5. **Save Version → Save & Run All (Commit)**. Expect roughly 15–30 minutes.
6. Check cell 7 (examples per language and source) and cell 8 (samples: the part in 【 】 is what the model learns to write).

| Language | Source | License |
|---|---|---|
| English | smol-smoltalk (~70k) | Apache-2.0 |
| Sinhala | Aya, Sinhala part, written by people (~14k) | Apache-2.0 |
| Sinhala | sinhala-instruction-finetune-large (~60k, translated) | MIT (built from translated datasets, some non-commercial) |
| Sinhala | Serendip SFT Sinhala (~25k) | Apache-2.0 |
| Both | "Who are you?" examples made in the notebook | — |

Every conversation fits in 512 tokens. Output: `sapling_sft/` with `sft_train.jsonl`, `sft_val.jsonl`, `meta.json`.

### Step 3 v2: better chat data (`04_sft_data_v2.ipynb`)

Testing the first chat model (`logs/sft_v1_eval/REPORT.md`, 186 questions × 5 answers) found mistakes that come from the chat data: the "I'm Sapling / Rohan made me" answer leaking into other questions, "As an AI…" refusals, `&quot;` codes, English questions answered in Sinhala, no translation, no small talk, made-up answers about the time or weather, and answers to harmful requests. Version 2 fixes the data:

- "Who are you?" examples 3 copies instead of 12, without "Tell me about yourself" or "Hi → I'm Sapling", plus "Who is <someone else>?" → "I don't know them".
- Removes "As an AI…" answers, `_URL_` placeholders and question/answer language mismatches; decodes HTML codes; caps Serendip's news-article tasks.
- Adds everyday-conversations (English small talk), English ↔ Sinhala translation (hand-written pairs + filtered OPUS-100), exact-format practice (one word, yes/no, "list 3"), small sums, binary conversions, short multi-turn chats, "I can't know that" answers, short refusals for harmful requests, and a checked list of Sri Lanka, general and ICT facts in both languages (cells 6 and 7, easy to edit).
- The 186 test questions are kept out of training, so the same test can measure v2 fairly.

Run it like Step 3 (CPU, Internet on, latest `sapling-code`). Then in `05_sft.ipynb` replace the v1 chat-data input with the v2 output and run Step 4 again. To compare, run the test on the new model: `python3 logs/sft_v1_eval/run_probes.py out/full_sft_768.pth results_v2.jsonl`, then `python3 logs/sft_v1_eval/analyze.py results_v2.jsonl`.

### Step 3 v3: chat data fixes after testing v2 (`04_sft_data_v3.ipynb`)

The v2 model was much better (`logs/sft_v1_eval/REPORT_v2.md`), but English identity questions got worse ("Who is Rohan De Silva?" → "I don't have reliable information"), "How are you?" still got the "I'm Sapling" answer, and Sinhala harmful requests were still answered. Version 3 changes only the hand-written and generated examples:

- The "Who is <someone else>?" names no longer start with the creator's first name, and the answer has several wordings.
- More ways to ask about Sapling ("Which company made you?", "Who is your father?", "Where are you from?", "How old are you?", "What is Trelviq AI?") plus a few in Singlish; `IDENTITY_COPIES` 3 → 2, so the total stays about the same.
- More greetings and small talk (English, Sinhala, Singlish), more "I can't know the weather/news" questions, more one-word and yes/no practice.
- More refusals for harmful requests in both languages, used 4 times (`SAFETY_COPIES`).
- OPUS-100 is off (`OPUS_PAIRS = 0`): its film-subtitle pairs taught the style, not the meaning. More hand-written sentence pairs and single-word translations instead.

Run it like Step 3. In `05_sft.ipynb` replace the v2 chat-data input with the v3 output and run Step 4 again (it starts from the pretrained model). The validation set is the same as v2's, so the answer losses can be compared. Save the downloaded model as `out/full_sft_768_v3.pth` and test it: `python3 logs/sft_v1_eval/run_probes.py out/full_sft_768_v3.pth results_v3.jsonl`, then `python3 logs/sft_v1_eval/analyze.py results_v3.jsonl`.

## Step 4: chat fine-tuning (`05_sft.ipynb`)

Turns the pretrained Sapling-100M into a chat model, using the `04_sft_data` output. One session, about 2–2.5 hours of GPU (estimate).

1. Import `kaggle/05_sft.ipynb`. Settings: **Accelerator: GPU T4 x2**, **Internet: On**.
2. **Add Input** (3 inputs):
   - `sapling-code` (Datasets, latest version)
   - your `04_sft_data` notebook (**Your Work → Notebooks**)
   - your `03_pretrain` notebook (the finished version, for `pretrain_768.pth`)
3. Optional: `QUICK_TEST = True` and **Run All** in the editor (about 5 minutes) to check the inputs and GPU memory. Then set it back to `False`.
4. **Save Version → Save & Run All (Commit)**, then stop the editor session.
5. Check cell 4 (loss start → end), and cell 5:
   - **Answer loss** on the held-out conversations, before SFT and after. After should be clearly lower.
   - Chat answers to 10 English and Sinhala questions ("Who are you?", "රොහාන් කවුද?"…).

Settings: 2 epochs, 64 conversations per update, learning rate 1e-4 (pretraining ended at 6e-5), 512 tokens. If you get "CUDA out of memory", set `BATCH_PER_GPU = 8` and `ACCUM = 4`.

Optional experiment: `LENGTH_BUCKETS = "128,256,384"` (like Lyra-326M) groups chats of similar length, so short chats are not padded to 512 tokens. In a small local test it was about 3× faster, but the held-out loss was slightly worse (6.25 vs 6.13), so it is off by default. To try it, upload the latest `sapling-code`, run once with it on, and compare cell 5's answer loss with a run without it.

Output: `Sapling/out/full_sft_768.pth` (the chat model, fp16, ~250 MB), `train_log.txt`, `sft_eval.json`.
To chat on your computer: put the file in `Sapling/out/` and run `python eval_llm.py --weight full_sft`.

## Next steps

- Workshop notebook (Sapling-25M, trained by students in about 3 hours) and a demo notebook.
