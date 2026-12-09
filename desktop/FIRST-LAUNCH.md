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

**macOS.** Unzip, then move `Whopakit.app` to Applications if you like.
- Right-click (or Control-click) `Whopakit.app`, choose **Open**, then **Open** again.
- On macOS 15 Sequoia and later: double-click once and close the warning, then open **System Settings > Privacy &
  Security**, scroll down and click **Open Anyway**.
- Or in Terminal: `xattr -dr com.apple.quarantine /Applications/Whopakit.app`

**Windows.** Right-click the zip, **Extract All**, then double-click `Whopakit.exe` inside the extracted folder (keep
the `_internal` folder next to it). If SmartScreen says "Windows protected your PC", click **More info**, then
**Run anyway**. The window uses Microsoft Edge WebView2, already part of Windows 10 and 11; without it, Whopakit opens
in your browser.

**Linux.** `tar xzf Whopakit-Linux-x64.tar.gz && ./Whopakit/Whopakit`. If no window can open (for example a missing
system library), Whopakit opens in your browser instead; stop it with Ctrl+C, or it stops by itself after two hours
without use.

## Good to know

- The graph opens in a few seconds. Closing the window stops everything. Launching it twice brings the window back.
- Offline, everything that comes from the graph works: recalls, plants, sister products, search, scores, galaxy,
  Relate in the browser, the pitch deck, and the MCP tools at `http://127.0.0.1:47631/tools/mcp` (that port unless
  it is busy).
- What needs the internet is skipped quietly: product photos, brand logos shown live from Wikimedia Commons (the
  others are in the app), barcodes that are not in the graph (live Open Food Facts lookup) and the map. The agent page
  plays recorded runs: live questions need an AI provider key, try them on the website.
- Logs: `~/Library/Application Support/Whopakit/logs` (macOS), `%LOCALAPPDATA%\Whopakit\logs` (Windows),
  `~/.local/share/whopakit/logs` (Linux). `--browser` opens it in your browser, `--serve` only serves.
- Data: Open Food Facts (ODbL) and RappelConso (Licence Ouverte 2.0), as of the graph's build date. Trademarks belong
  to their owners.
