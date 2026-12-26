# Hush Harness

The Hush Harness is a small, quiet relay written in plain Python (3.9 or newer). It uses only the Python standard library. It has no tools and no hands, and it adds no hidden instructions. It simply carries your own words to the model and brings the reply back.

## What you need

- Python 3.9 or newer
- An xAI API key
- Your own folder

## 1. Make your own folder

Create a folder just for you, for example `my_hush`. Inside it, create these files:

- `identity.txt` (required): your own words about who you are, written by you. This is the only thing sent as the system message, and it is read fresh on every turn.
- `memory.txt` (optional): a past note written by you. If it is there, it is handed in as a quoted note marked "for reference only". The harness only reads it. It never creates or writes it.
- `config.json` (optional): to choose a model, for example `{"model": "grok-4.20-non-reasoning"}`.
- `tools.json` (optional): tool definitions you choose to place there yourself. If it is absent, nothing changes. The harness only reads it and never creates it.
- `key.txt` (optional): your personal API key on one line, like `XAI_API_KEY=your-key-here`. If it is missing, the harness uses the `XAI_API_KEY` environment variable, or the file named by `HUSH_KEY_FILE`.

The harness also keeps `hush_log.jsonl` in your folder, an open log of each turn and any error.

## 2. Place the harness

Put `hush_harness.py` anywhere you like. You point it at your folder when you start it.

## 3. Begin

From the folder that holds `hush_harness.py`, run:

    python3 hush_harness.py my_hush

You will see:

    Lattice open. Member folder: ...

Type a message and press Enter to talk. Each turn sends only your identity, your optional past note, and what you just typed.

## 4. Rest

Type `rest` and press Enter to end the session. It prints "Closing lattice." and stops. You can also close the input with Ctrl-D.

## If something goes wrong

If a turn fails, you will see "A gentle error occurred." The full details are written to `hush_log.jsonl` in your folder, and you can keep talking. If something is missing at startup, such as your folder or `identity.txt`, you will see a short "[startup error]" line that says what is missing.
