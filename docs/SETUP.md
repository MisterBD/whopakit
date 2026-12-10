# Run Whopakit on your machine

Back to the [README](../README.md). To query the graph without cloning anything, see [TRY-WITHOUT-CLONE.md](TRY-WITHOUT-CLONE.md).

## Setup in 5 minutes

Python 3.10 or later (CI runs 3.12; also run on 3.14), `curl`, `gunzip`. No database server, no API key.

```bash
git clone https://github.com/MisterBD/whopakit.git && cd whopakit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt            # relate-db 1.5.0, fastapi, uvicorn
./scripts/fetch_store.sh                   # store/sameplant.rl, gzipped download, sha256 checked
python scripts/verify.py store/sameplant.rl
./run.sh                                   # http://127.0.0.1:8000 (PORT=... to change it)
```

`fetch_store.sh` ends with `OK: store/sameplant.rl (122M, sha256 14b23fed...)`; `verify.py` prints three `PASS` lines and `All checks passed.` <!-- PUBLIC: remove -->While the repository is private, the download goes through the GitHub CLI (`gh auth login` first).<!-- /PUBLIC: remove -->

**Or rebuild the store from the committed extracts** instead of downloading it (measured in a fresh copy: 2 min 14 s, 1.6 GB of memory at peak): `python build.py`. It reads `data/extract/` (Open Food Facts and RappelConso extracts) and `data/*.json` (additives, plant names), and gives the French part of the release file exactly: 229,111 nodes and 721,761 relationships, the same 8,206 French notices and their links. The notices of the other European authorities are not redistributed here: the release file adds them (3,318 notices, 1 country, 7,268 relationships), and `build.py` merges them when their files are in `data/raw/` ([EUROPE.md](EUROPE.md)). The release file also holds the group and ingredient layers; `SP_LAYERS=groups,ingredients python build.py` adds them from their own extracts (11 minutes on our shared server).

**Tests** (they run on a copy of the committed example store, no download needed):

```bash
pip install -r requirements-dev.txt
python -m pytest                                   # 136 passed
python scripts/crosscheck.py examples/morbier.rl   # 29 of 29 French recalls agree with the plain-Python recount
```

**Where the persistent store lives:** `store/sameplant.rl` (git-ignored), next to `store/build-meta.json`. The app opens it read-write because the agent writes its memory there (`(:AgentRun)` nodes); the agent itself queries a read-only copy, `store/agent-ro.rl`, made on first start. `SP_STORE=/path/to/file.rl ./run.sh` runs the app on another file, for example `examples/morbier.rl` (use a copy: the app keeps it open).

**Optional:** the live agent needs the [Relate CLI](https://relatedb.ai) (`curl -sSfL https://relatedb.ai/install.sh | bash`) and an OpenRouter key (`OPENROUTER_API_KEY`), or Claude Code (`AGENT_PROVIDER=claude ./run.sh`). Without them, the agent page replays recorded runs. Settings: [AGENT-API.md](AGENT-API.md).

## Download the desktop app

Prefer not to set anything up? The desktop app is the same web app with the whole graph inside, in its own window, fully offline (no account, no key, no server): download, unpack, double-click. Builds for macOS (Apple Silicon and Intel), Windows and Linux are on the [desktop release](https://github.com/MisterBD/whopakit/releases/tag/desktop-v1.1.0) (about 125 MB for macOS and Windows, 305 MB for Linux).

- **macOS:** before unzipping, `xattr -d com.apple.quarantine ~/Downloads/Whopakit-macOS-arm64.zip` in Terminal, then unzip and double-click; otherwise, after the first refusal: System Settings > Privacy & Security > **Open Anyway**.
- **Windows:** zip > Properties > tick **Unblock**, then Extract All and run `Whopakit.exe`; otherwise, on "Windows protected your PC": **More info** > **Run anyway**.
- **Linux:** `tar xzf Whopakit-Linux-x64.tar.gz && ./Whopakit/Whopakit` (glibc 2.35 or newer).

The builds are unsigned, hence these one-time warnings. All brand logos and the European recall notices are inside, and the playground opens the whole graph without a network; offline, product photos, live lookups of barcodes outside the graph and the map are skipped, and the agent page plays recorded runs. Details: [desktop/FIRST-LAUNCH.md](../desktop/FIRST-LAUNCH.md). Built by [.github/workflows/desktop.yml](../.github/workflows/desktop.yml) with PyInstaller and pywebview; to run the launcher from a checkout: `pip install -r desktop/requirements-desktop.txt && python desktop/whopakit_desktop.py`.
