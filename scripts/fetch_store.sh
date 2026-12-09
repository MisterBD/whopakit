#!/usr/bin/env bash
# Download the full Whopakit graph (one Relate file, 115 MB, 36 MB gzipped) from the GitHub release, check it, unpack it.
#
# Usage: ./scripts/fetch_store.sh [out.rl]        default: store/sameplant.rl (where app.py looks for it)
# The same file can be rebuilt from the committed extracts instead: python build.py (about 2 minutes).
# Needs curl (or the GitHub CLI, gh, while the repository is private) and gunzip; sha256sum or shasum.
set -euo pipefail
cd "$(dirname "$0")/.."

REPO="${WHOPAKIT_REPO:-MisterBD/whopakit}"
TAG="${WHOPAKIT_RELEASE:-v1.0.0-hackathon}"
ASSET="whopakit.rl.gz"
GZ_SHA256="063d9f0f59a65ba8a2bf4f5fd6a47b3d67819bf4b1a697761d0ebf4c578b94d8"
RL_SHA256="f75c81a175c91260a781ae4fc5ff30b81b9cb5ff6beabcd3efe2f8d074122409"
OUT="${1:-store/sameplant.rl}"
BASE="https://github.com/$REPO/releases/download/$TAG"

sha() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
get() {  # get <asset> <destination>: plain HTTPS first, then the GitHub CLI (works on a private repository)
  if curl -fsSL --retry 3 -o "$2" "$BASE/$1"; then return 0; fi
  if command -v gh >/dev/null 2>&1; then gh release download "$TAG" -R "$REPO" -p "$1" -O "$2" --clobber && return 0; fi
  echo "Could not download $BASE/$1 (private repository? log in with: gh auth login)" >&2
  return 1
}

if [ -f "$OUT" ] && [ "$(sha "$OUT")" = "$RL_SHA256" ]; then
  echo "$OUT is already there and checks out (sha256 $RL_SHA256)."
  exit 0
fi
mkdir -p "$(dirname "$OUT")"
TMP="$(dirname "$OUT")/.whopakit-download.rl.gz"
echo "Downloading $ASSET from release $TAG of $REPO ..."
get "$ASSET" "$TMP"
got="$(sha "$TMP")"
if [ "$got" != "$GZ_SHA256" ]; then echo "Checksum mismatch for $ASSET: $got" >&2; rm -f "$TMP"; exit 1; fi
gunzip -c "$TMP" > "$OUT.part"
rm -f "$TMP"
got="$(sha "$OUT.part")"
if [ "$got" != "$RL_SHA256" ]; then echo "Checksum mismatch after unpacking: $got" >&2; rm -f "$OUT.part"; exit 1; fi
mv "$OUT.part" "$OUT"
if [ "$OUT" = "store/sameplant.rl" ]; then get build-meta.json store/build-meta.json || true; fi
echo "OK: $OUT ($(du -h "$OUT" | cut -f1), sha256 $RL_SHA256)"
echo "Next: python scripts/verify.py $OUT   then   ./run.sh   (http://127.0.0.1:8000)"
