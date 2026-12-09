"""English titles for the European recall notices that are neither in English nor in French, for the build (title_en).

Usage: python scripts/translate_titles.py [eu folder] [--max-usd 2.0] [--dry]
Reads every <cc>-<source>.jsonl of the European recall files (default: SP_RECALLS_EU or data/raw/recalls-eu/, see
docs/EUROPE.md), translates the
titles not already in the cache with a cheap model through OpenRouter, and writes data/recall_titles_en.json:
  {"model": ..., "titles": {"<notice id>": {"src": "<title as published>", "en": "<English title>"}}}
A title is translated again only when its published text changed. Every call is logged with its cost (cost log next to
the cache, recall_titles_en.cost.jsonl), and the run stops before the HARD BUDGET (all runs added up) is reached.
The OpenRouter key comes from OPENROUTER_API_KEY, or from the file named by OPENROUTER_API_KEY_FILE; it is never
printed nor written anywhere.
"""
import json, os, re, sys, time, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "data", "recall_titles_en.json")
COST_LOG = os.path.join(HERE, "data", "recall_titles_en.cost.jsonl")
EU = os.path.join(HERE, "data", "raw", "recalls-eu")
MODEL = "google/gemini-3.1-flash-lite"
PRICE_IN, PRICE_OUT = 0.25e-6, 1.5e-6     # USD per token, used only when the answer carries no cost
BATCH = 40
EXCLUDED_SOURCES = {"at-ages", "lu-securite-alimentaire"}   # left out of the graph (re-use terms), see build.py
SKIP_LANGS = {"en", "fr"}
LANG_NAMES = {"de": "German", "nl": "Dutch", "es": "Spanish", "it": "Italian", "pl": "Polish", "da": "Danish",
              "sv": "Swedish", "fi": "Finnish", "no": "Norwegian", "nb": "Norwegian", "nn": "Norwegian", "pt": "Portuguese",
              "cs": "Czech", "sk": "Slovak", "sl": "Slovenian", "hr": "Croatian", "hu": "Hungarian", "el": "Greek",
              "bs": "Bosnian", "sr": "Serbian", "mk": "Macedonian", "ro": "Romanian", "bg": "Bulgarian", "et": "Estonian",
              "lv": "Latvian", "lt": "Lithuanian", "is": "Icelandic", "mt": "Maltese", "lb": "Luxembourgish"}


def notices(folder):
    out = {}
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".jsonl") or fn.endswith(".links.jsonl") or fn.split(".", 1)[0] in EXCLUDED_SOURCES:
            continue
        with open(os.path.join(folder, fn), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                rid, title = str(r.get("id") or "").strip(), str(r.get("title") or r.get("product") or "").strip()[:200]
                lang = str(r.get("lang") or "").strip().lower()[:2]
                if rid and title and lang not in SKIP_LANGS and re.search(r"[^\W\d_]", title):
                    out[rid] = (title, lang)
    return out


def clean(s):
    s = re.sub(r"\s*[\u2014\u2013]\s*", " - ", str(s or "")).strip()   # no em or en dashes in our texts
    return re.sub(r"\s+", " ", s)[:220]


def call(key, items):
    """items: [(lang, title)] -> ([English titles], usage dict)."""
    lines = "\n".join(f"{i + 1}. [{LANG_NAMES.get(l, l or 'unknown language')}] {t}" for i, (l, t) in enumerate(items))
    prompt = ("Translate these titles of official food recall notices into plain English. Keep brand names, product "
              "names, numbers, weights and batch codes as written. Do not add explanations. Answer with JSON only: "
              '{"t": ["title 1 in English", ...]} with exactly ' + str(len(items)) + " strings, in the same order.\n\n" + lines)
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0,
            "response_format": {"type": "json_object"}, "usage": {"include": True}}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                          "X-Title": "Whopakit research (open data, non-commercial)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        j = json.load(r)
    usage = j.get("usage") or {}
    txt = j["choices"][0]["message"]["content"]
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip())
    res = json.loads(txt).get("t")
    if not isinstance(res, list) or len(res) != len(items):
        raise ValueError(f"expected {len(items)} titles, got {len(res) if isinstance(res, list) else type(res).__name__}")
    return [clean(x) for x in res], usage


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    folder = args[0] if args else (os.environ.get("SP_RECALLS_EU") or EU)
    max_usd = float(sys.argv[sys.argv.index("--max-usd") + 1]) if "--max-usd" in sys.argv else 2.0
    dry = "--dry" in sys.argv
    cache = {"model": MODEL, "titles": {}}
    if os.path.exists(OUT):
        cache = json.load(open(OUT, encoding="utf-8"))
    spent = 0.0
    if os.path.exists(COST_LOG):
        for line in open(COST_LOG):
            try:
                spent += float(json.loads(line).get("cost_usd") or 0)
            except ValueError:
                pass
    found = notices(folder)
    # a notice whose id changed (the collectors re-keyed DE and NL) keeps the translation of the same published title
    by_src = {v.get("src"): v.get("en") for v in cache["titles"].values() if v.get("src") and v.get("en")}
    reused = 0
    for rid, (t, l) in found.items():
        if (cache["titles"].get(rid) or {}).get("src") != t and by_src.get(t):
            cache["titles"][rid] = {"src": t, "en": by_src[t]}
            reused += 1
    if reused and not dry:
        json.dump(cache, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{reused} translations reused from the same title under an older id")
    todo = [(rid, t, l) for rid, (t, l) in found.items()
            if (cache["titles"].get(rid) or {}).get("src") != t]
    print(f"{len(todo)} titles to translate, {len(cache['titles'])} in the cache, {spent:.4f} USD spent so far "
          f"(budget {max_usd} USD)")
    if dry or not todo:
        return
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key and os.environ.get("OPENROUTER_API_KEY_FILE"):
        with open(os.environ["OPENROUTER_API_KEY_FILE"], encoding="utf-8") as f:
            key = f.read().strip()
    if not key:
        sys.exit("set OPENROUTER_API_KEY (or OPENROUTER_API_KEY_FILE) to translate; --dry counts what is left")
    done, i, size, fails = 0, 0, BATCH, 0
    while i < len(todo):
        chunk = todo[i:i + size]
        est = (sum(len(t) for _, t, _ in chunk) / 3 + 300) * PRICE_IN + sum(len(t) for _, t, _ in chunk) / 2.5 * PRICE_OUT
        if spent + 2 * est > max_usd:
            print(f"budget reached: {spent:.4f} USD spent, next call estimated {est:.4f} USD; stopping")
            break
        t0 = time.time()
        try:
            res, usage = call(key, [(l, t) for _, t, l in chunk])
        except Exception as e:
            print(f"  batch at {i} ({len(chunk)} titles) failed: {type(e).__name__}: {str(e)[:120]}")
            fails += 1
            if getattr(e, "code", None) in (401, 402, 403) or fails >= 5:
                print("stopping: the key is refused (spending limit or rights) or the service keeps failing; "
                      "the cache keeps what was translated, run again later")
                break
            if size > 5:
                size = max(5, size // 2)   # retry smaller
                continue
            i += len(chunk); size = BATCH
            continue
        fails = 0
        cost = usage.get("cost")
        if cost is None:
            cost = usage.get("prompt_tokens", 0) * PRICE_IN + usage.get("completion_tokens", 0) * PRICE_OUT
        spent += float(cost)
        with open(COST_LOG, "a") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": MODEL, "titles": len(chunk),
                                "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
                                "cost_usd": round(float(cost), 6), "total_usd": round(spent, 6)}) + "\n")
        for (rid, t, _), en in zip(chunk, res):
            cache["titles"][rid] = {"src": t, "en": en}
        done += len(chunk); i += len(chunk); size = BATCH
        cache["model"] = MODEL
        json.dump(cache, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print(f"  {done}/{len(todo)} translated, {spent:.4f} USD, {time.time() - t0:.1f}s")
        time.sleep(0.6)   # polite: under 2 requests per second
    print(f"done: {done} titles translated this run, {len(cache['titles'])} in the cache, {spent:.4f} USD spent in all")


if __name__ == "__main__":
    main()
