# Sapling AI: chat in your browser

A local web chat for Sapling models. Everything runs on your own computer, and no internet is needed (fonts fall back to the system fonts when offline).

## Start it

From the `Sapling` folder:

```bash
python3 webui/server.py
```

Then open **http://localhost:8000**. Press `Ctrl+C` in the terminal to stop it.

| Option | What it does |
|---|---|
| `--port 8080` | Use another port |
| `--device cpu` / `cuda` / `mps` | Choose where the model runs (default: an NVIDIA GPU if there is one, otherwise the CPU) |
| `--host 0.0.0.0` | Let other computers on the same Wi-Fi open it at `http://<this computer's IP>:8000` |

On a Mac CPU, Sapling-100M writes about 60–75 tokens per second.

## Add a model

**The easy way:** copy the `.pth` file into the `out` folder (or a folder inside it, such as `out/sapling-25m/`). Then open the model list in the page, and it appears there. The server reads the model size (hidden size, layers, heads) from the file, so nothing else needs to change.

Files whose name has `pretrain` in it are shown as **Base** models (they continue your text). All others are shown as **Chat** models.

**To give it a proper name and description**, add it to `webui/models.json`:

```json
{
  "id": "sapling-25m-chat",
  "name": "Sapling-25M",
  "file": "out/sapling-25m/full_sft_512.pth",
  "type": "chat",
  "about": "The workshop model. Trained by students in one afternoon."
}
```

| Field | Meaning |
|---|---|
| `id` | Any short unique name |
| `name` | Shown in the page |
| `file` | Path from the `Sapling` folder |
| `type` | `chat` (answers questions) or `base` (continues text) |
| `about` | One sentence shown in the model list |
| `tokenizer` | Optional. Folder with the tokenizer, default `model` |
| `context` | Optional. How many tokens of the conversation the model sees, default 1024 |

The list is sorted by size, and each model's plant icon grows with its number of parameters.

## Hide a model

Open **Settings** (the sliders button, top right) → **Models in the list**, and turn a model's switch off. It leaves the model list but its file stays in `out`. Turn it back on any time. At least one model always stays in the list. This is saved in the browser, so each computer has its own choice.

## Files

| File | What it is |
|---|---|
| `server.py` | Loads the models (at most 2 at once) and streams answers to the page |
| `models.json` | The model list |
| `static/index.html`, `style.css`, `app.js` | The chat page |
| `static/logo-mark.svg` | The Sapling AI logo: one stem with two leaves, for English and Sinhala |
| `static/app-icon.svg` | The logo on a dark rounded square, for icons |
| `static/favicon.svg`, `favicon.ico`, `favicon-32.png` | Browser tab icon: a simpler version (no veins, bigger mark) that stays clear at 16 px |
| `static/apple-touch-icon.png` | iPhone / iPad home screen icon (180 px) |
| `static/icon-192.png`, `icon-512.png`, `site.webmanifest` | Android home screen icon and app name |
| `static/icon-square.svg` | Square icon without rounded corners (phones round them) |
| `static/brand.html` | The logo sheet: open http://localhost:8000/brand.html |

PNG copies (1024 × 1024, transparent) for Kaggle, Hugging Face or slides are in the top-level `brand/` folder.

Chats are saved in the browser (localStorage) on the computer you use, and are never sent anywhere else.
