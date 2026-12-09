# Whopakit desktop: the whole graph on your computer, offline

Download the file for your system, unpack it, double-click. Nothing else to install: the app carries its own copy of
the graph (one Relate file), the web pages, the fonts and the scripts. It runs on your computer only (127.0.0.1) and
works without internet. The live site is https://whopakit.org.

| System | File |
|---|---|
| macOS, Apple Silicon (M1 and later) | `Whopakit-macOS-arm64.zip` |
| macOS, Intel | `Whopakit-macOS-x64.zip` |
| Windows 10 or 11, 64-bit | `Whopakit-Windows-x64.zip` |
| Linux, 64-bit (glibc 2.35 or newer: Ubuntu 22.04, Debian 12, Fedora 36 and later) | `Whopakit-Linux-x64.tar.gz` |

## First launch

The builds are not signed with a paid certificate, so your system warns you the first time. That is expected.

**macOS.** The easiest way: before unzipping, clear the download flag of the zip in Terminal, then unzip and
double-click `Whopakit.app` (move it to Applications first if you like). macOS then opens it without a warning.
```
xattr -d com.apple.quarantine ~/Downloads/Whopakit-macOS-arm64.zip
```
(`Whopakit-macOS-x64.zip` on an Intel Mac.) Without that step, macOS refuses the first double-click: close the
message, open **System Settings > Privacy & Security**, scroll down and click **Open Anyway**. Once macOS has refused
the app, `xattr` on the app itself can answer "Operation not permitted": use **Open Anyway**, or delete the app and
unzip it again from the cleared zip. On macOS 14 and earlier, right-click > **Open** also works.

**Windows.** The easiest way: right-click the zip > **Properties**, tick **Unblock** at the bottom, **OK**; then
right-click > **Extract All** and double-click `Whopakit.exe` in the extracted folder (keep the `_internal` folder next
to it). Windows then opens it without a warning. Without **Unblock**, SmartScreen says "Windows protected your PC":
click **More info**, then **Run anyway**. If Smart App Control is on, Windows may block the app with no Run anyway
button; use the website then. The first launch can take 15 seconds while the antivirus checks the files. The window
uses Microsoft Edge WebView2, already part of Windows 10 and 11; without it, Whopakit opens in your browser.

**Linux.** `tar xzf Whopakit-Linux-x64.tar.gz && ./Whopakit/Whopakit`. If no window can open (for example a missing
system library), Whopakit opens in your browser instead; stop it with Ctrl+C, or it stops by itself after two hours
without use.

## Good to know

- The graph opens in a few seconds. Closing the window stops everything. Launching it twice brings the window back.
- Offline, everything that comes from the graph works: recalls (France and 23 other European countries), plants,
  sister products, brand pages, backtests, search, scores, galaxy, Relate in the browser (the whole graph), the pitch deck, and the MCP tools at `http://127.0.0.1:47631/tools/mcp` (that port unless
  it is busy).
- The brand logos are all in the app, including the ones the website shows live from Wikimedia Commons (licence and
  page of each in `logos.json` and `files/commons/CREDITS.tsv`, under `static/assets/logos/` inside the app).
- What needs the internet is skipped quietly: product photos, barcodes that are not in the graph (live Open Food Facts
  lookup) and the map. The agent page plays recorded runs: live questions need an AI provider key, try them on the
  website.
- Logs: `~/Library/Application Support/Whopakit/logs` (macOS), `%LOCALAPPDATA%\Whopakit\logs` (Windows),
  `~/.local/share/whopakit/logs` (Linux). `--browser` opens it in your browser, `--serve` only serves.
- To remove it: delete the app and its data folder (the one that holds `logs`, above), and on macOS also
  `~/Library/WebKit/org.whopakit.desktop`.
- Data: Open Food Facts (ODbL), RappelConso (Licence Ouverte 2.0) and the recall notices of other European food safety
  authorities, each under its own terms (docs/EUROPE.md in the repository), as of the graph's build date. Logos: Wikimedia
  Commons via Wikidata, and brand websites. Trademarks belong to their owners.
