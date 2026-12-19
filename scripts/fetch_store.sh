#!/usr/bin/env bash
# Download the full Whopakit graph (one Relate file, store v11: 130 MB, 45 MB gzipped) from the GitHub release, check
# it, unpack it.
#
# Usage: ./scripts/fetch_store.sh [out.rl]        default: store/sameplant.rl (where app.py looks for it)
# Release v1.3.0 holds store v11 (notices up to 18 December 2026, group and ingredient layers, rings). While that
# release is not published, the script falls back to v1.2.0 (store v10, notices up to 8 December 2026) and says so.
# WHOPAKIT_RELEASE=<tag> asks for one tag only (v1.3.0, v1.2.0 or v1.1.0, store v9 without rings), without fallback.
# Its French part can be rebuilt from the committed extracts instead: python build.py (about 2 minutes); the
# notices of the other European authorities and the two layers come with the release only (docs/EUROPE.md).
# Needs curl (or the GitHub CLI, gh, while the repository is private) and gunzip; sha256sum or shasum.
set -euo pipefail
cd "$(dirname "$0")/.."

REPO="${WHOPAKIT_REPO:-MisterBD/whopakit}"
ASSET="whopakit.rl.gz"
OUT="${1:-store/sameplant.rl}"
V11_TAG="v1.3.0"   # store v11
V10_TAG="v1.2.0"   # store v10, the fallback
V9_TAG="v1.1.0"    # store v9 (no layers, no rings), on request only
release() {  # release v11|v10|v9: the tag, the sha256 of the gzipped asset and of the unpacked store
  case "$1" in
    v11) TAG="$V11_TAG"
         GZ_SHA256="8c04adcd464dd1bd171031cfb3a7bac9f3497c4555971a0fe5e2f5c286c1d28b"
         RL_SHA256="dd6db617cc3ce8d735415adb337456aab1d63b3788fc92a29896d5ead69f4a19" ;;
    v10) TAG="$V10_TAG"
         GZ_SHA256="25589cc0f8fdc004bac5e06c376df9098e00170fa4752c9f5b24d5ff3e91db6c"
         RL_SHA256="14b23fed2d2c081be6ce3483836b52eff2d6a0be5938fa52993ca7de531bd009" ;;
    v9)  TAG="$V9_TAG"
         GZ_SHA256="4786c3ebb81c67fb84a05e7dc5d89d32152d9a9f12013324d3b947d872d876f7"
         RL_SHA256="e968902c673244b4d1c1d603a9c463a7d9b30aac5a3d10ac8bf2da61ade5e595" ;;
  esac
}

sha() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
get() {  # get <tag> <asset> <destination>: plain HTTPS first, then the GitHub CLI (works on a private repository)
  if curl -fsL --retry 3 -o "$3" "https://github.com/$REPO/releases/download/$1/$2"; then return 0; fi
  if command -v gh >/dev/null 2>&1; then gh release download "$1" -R "$REPO" -p "$2" -O "$3" --clobber 2>/dev/null && return 0; fi
  return 1
}
fetch() {  # fetch the release chosen by release(); returns 2 when its asset cannot be downloaded
  local tag="$TAG" gz="$GZ_SHA256" rl="$RL_SHA256" got tmp
  if [ -f "$OUT" ] && [ "$(sha "$OUT")" = "$rl" ]; then
    echo "$OUT is already there and checks out (release $tag, sha256 $rl)."
    return 0
  fi
  mkdir -p "$(dirname "$OUT")"
  tmp="$(dirname "$OUT")/.whopakit-download.rl.gz"
  echo "Downloading $ASSET from release $tag of $REPO ..."
  if ! get "$tag" "$ASSET" "$tmp"; then rm -f "$tmp"; return 2; fi
  got="$(sha "$tmp")"
  if [ "$got" != "$gz" ]; then echo "Checksum mismatch for $ASSET: $got" >&2; rm -f "$tmp"; exit 1; fi
  gunzip -c "$tmp" > "$OUT.part"
  rm -f "$tmp"
  got="$(sha "$OUT.part")"
  if [ "$got" != "$rl" ]; then echo "Checksum mismatch after unpacking: $got" >&2; rm -f "$OUT.part"; exit 1; fi
  mv "$OUT.part" "$OUT"
  if [ "$OUT" = "store/sameplant.rl" ]; then get "$tag" build-meta.json store/build-meta.json || true; fi
  echo "OK: $OUT ($(du -h "$OUT" | cut -f1), sha256 $rl)"
}

case "${WHOPAKIT_RELEASE:-}" in
  "") TRY="v11 v10" ;;
  "$V11_TAG") TRY="v11" ;;
  "$V10_TAG") TRY="v10" ;;
  "$V9_TAG") TRY="v9" ;;
  *) echo "WHOPAKIT_RELEASE: unknown tag $WHOPAKIT_RELEASE (use $V11_TAG, $V10_TAG or $V9_TAG)" >&2; exit 1 ;;
esac
done=""
for v in $TRY; do
  release "$v"
  rc=0; fetch || rc=$?
  if [ "$rc" -eq 0 ]; then done="$TAG"; break; fi
  if [ "$v" = v11 ] && [ "$TRY" != v11 ]; then
    echo "Release $V11_TAG (store v11) is not available yet: falling back to $V10_TAG (store v10, notices up to 8 December 2026)." >&2
  fi
done
if [ -z "$done" ]; then
  echo "Could not download $ASSET from $REPO (release not published yet, or a private repository: gh auth login)" >&2
  exit 1
fi
echo "Next: python scripts/verify.py $OUT   then   ./run.sh   (http://127.0.0.1:8000)"
