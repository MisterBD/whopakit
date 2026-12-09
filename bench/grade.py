"""Strict automatic grading of every transcript in runs/ against ground_truth.json; writes results.json.

  python3 grade.py            # grade, write results.json, print the score tables (markdown)

The model ends its reply with {"answer": ...}; the LAST such block is parsed. No block, or null, counts as
"don't know" (wrong, but reported apart from confident wrong answers).
Rules by type:
  yesno, count, nova, nutriscore : exact after normalisation (case, "Nutri-Score D" -> d, "12" -> 12)
  date                     : same calendar day (ISO, DD/MM/YYYY and "29 January 2025" styles are parsed)
  plant_code               : same code once spaces, dots, dashes and a trailing EU suffix (CE, EC, UE...) are removed
  name                     : the normalised answer contains the official value or a listed alias (accents, case
                             and punctuation ignored); aliases are listed in ground_truth.json
  list_*                   : set comparison; right only with precision 1.0 AND recall 1.0; partial F1 reported.
                             Barcodes compare as digits without leading zeros, notices as digits, E-numbers as
                             E + digits (+ letter), names normalised (an item matches if it contains the name).
"""
import glob
import json
import os
import re
import statistics
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december"])}
MONTHS.update({m: i + 1 for i, m in enumerate(["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
                                               "septembre", "octobre", "novembre", "decembre"])})
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})


def norm_text(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def parse_answer(text):
    """Last {"answer": ...} block in the reply -> (found, value)."""
    if not text:
        return False, None
    dec = json.JSONDecoder()
    for m in reversed(list(re.finditer(r'\{\s*"answer"\s*:', text))):
        try:
            v, _ = dec.raw_decode(text[m.start():])
            return True, v.get("answer")
        except ValueError:
            continue
    return False, None


def as_items(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            out.append(" ".join(str(y) for y in x.values()) if isinstance(x, dict) else str(x))
        return out
    return [p for p in re.split(r"[,;\n]+", str(v)) if p.strip()]


def item_key(t, s):
    if t in ("list_barcode", "list_id"):
        d = re.sub(r"\D", "", s)
        return d.lstrip("0") if t == "list_barcode" else d
    if t == "list_additive":
        m = re.search(r"e\s*-?\s*(\d{3,4}[a-z]?)", s.lower())
        return ("E" + m.group(1)).upper() if m else s.strip().upper()
    return norm_text(s)


def parse_date(v):
    s = str(v or "").strip().lower()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})", s)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    s2 = norm_text(s)
    m = re.search(r"(\d{1,2}) ([a-z]+) (\d{4})", s2) or None
    if m and m.group(2) in MONTHS:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"
    m = re.search(r"([a-z]+) (\d{1,2}) (\d{4})", s2)
    if m and m.group(1) in MONTHS:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
    return None


def plant_key(v):
    s = re.sub(r"[^A-Z0-9]", "", str(v or "").upper())
    # trailing EU suffix in any official language (CE, EC, EG, EK, EY, EB, EF, EZ, UE...) is not part of the code
    return re.sub(r"(?<=[0-9])(CE|EC|EG|EK|EY|EB|EF|EZ|UE|EU)$", "", s) if len(s) > 4 else s


def grade_one(q, found, v):
    t, exp = q["type"], q["answer"]
    out = {"parsed": found, "given": v, "dont_know": v is None or (isinstance(v, str) and norm_text(v) in
                                                                   ("", "unknown", "i don t know", "dont know", "null", "none"))}
    if out["dont_know"]:
        if t.startswith("list_"):
            out.update(precision=0.0, recall=0.0)
        out.update(right=False, f1=0.0)
        return out
    if t.startswith("list_"):
        exp_keys = [item_key(t, e) for e in exp]
        got = [item_key(t, x) for x in as_items(v)]
        got = [g for i, g in enumerate(got) if g and g not in got[:i]]
        if t == "list_text":
            match = lambda g, e: e == g or (e and e in g)
        else:
            match = lambda g, e: e == g
        hit_exp = sum(1 for e in exp_keys if any(match(g, e) for g in got))
        hit_got = sum(1 for g in got if any(match(g, e) for e in exp_keys))
        p = hit_got / len(got) if got else 0.0
        r = hit_exp / len(exp_keys) if exp_keys else (1.0 if not got else 0.0)
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        out.update(precision=round(p, 3), recall=round(r, 3), f1=round(f1, 3), right=(p == 1.0 and r == 1.0),
                   extra=[g for g in got if not any(match(g, e) for e in exp_keys)],
                   missing=[e for e in exp_keys if not any(match(g, e) for g in got)])
        return out
    if t == "yesno":
        s = v if isinstance(v, bool) else norm_text(v)
        g = ("yes" if s else "no") if isinstance(s, bool) else ("yes" if s.startswith("yes") else "no" if s.startswith("no") else None)
        ok = g == exp
    elif t in ("count", "nova"):
        try:
            g = int(v) if isinstance(v, (int, float)) else int(re.fullmatch(r"\D*(\d+)\D*", str(v)).group(1))
        except (AttributeError, ValueError, TypeError):
            g = None
        ok = g == exp
    elif t == "nutriscore":
        s = norm_text(v).replace("nutri score", "").strip()
        g = s if re.fullmatch(r"[a-e]", s) else None
        ok = g == exp
    elif t == "date":
        g = parse_date(v)
        ok = g == exp
    elif t == "plant_code":
        g = plant_key(v)
        ok = g == plant_key(exp)
    elif t == "name":
        g = norm_text(v)
        keys = [norm_text(exp)] + [norm_text(a) for a in q.get("accept") or []]
        ok = any(k and k in g for k in keys)
    else:
        raise ValueError(t)
    out.update(right=bool(ok), f1=1.0 if ok else 0.0, normalised=g)
    return out


def main():
    with open(os.path.join(HERE, "ground_truth.json")) as f:
        gt = {q["id"]: q for q in json.load(f)["questions"]}
    runs = {}
    for path in sorted(glob.glob(os.path.join(HERE, "runs", "*", "*", "Q*.json"))):
        with open(path) as f:
            rec = json.load(f)
        q = gt.get(rec["qid"])
        if not q:
            continue
        found, v = parse_answer(rec.get("final"))
        g = grade_one(q, found, v)
        g.update({"qid": rec["qid"], "type": q["type"], "expected": q["answer"], "error": rec.get("error"),
                  "cost": rec.get("cost", 0.0), "seconds": rec.get("seconds"),
                  "tool_calls": len(rec.get("tool_calls") or []), "tool_turns": rec.get("tool_turns"),
                  "web_search_requests": rec.get("web_search_requests"), "forced_final": rec.get("forced_final")})
        runs.setdefault((rec["model"], rec["arm"]), []).append(g)
    arms = []
    for (model, arm), rows in sorted(runs.items()):
        rows.sort(key=lambda r: r["qid"])
        n = len(rows)
        lst = [r for r in rows if r["type"].startswith("list_") or r["type"] == "count"]
        secs = [r["seconds"] for r in rows if r["seconds"] is not None]
        arms.append({
            "model": model, "arm": arm, "answered": n, "of": len(gt),
            "right": sum(r["right"] for r in rows),
            "mean_f1": round(sum(r["f1"] for r in rows) / n, 3) if n else 0,
            "list_and_count_right": sum(r["right"] for r in lst), "list_and_count_total": len(lst),
            "single_fact_right": sum(r["right"] for r in rows if r not in lst), "single_fact_total": n - len(lst),
            "dont_know": sum(r["dont_know"] for r in rows),
            "confident_wrong": sum((not r["right"]) and (not r["dont_know"]) for r in rows),
            "errors": sum(bool(r["error"]) for r in rows),
            "cost_usd": round(sum(r["cost"] or 0 for r in rows), 4),
            "cost_per_question_usd": round(sum(r["cost"] or 0 for r in rows) / n, 4) if n else 0,
            "latency_median_s": round(statistics.median(secs), 1) if secs else None,
            "latency_mean_s": round(statistics.mean(secs), 1) if secs else None,
            "tool_calls_mean": round(statistics.mean(r["tool_calls"] for r in rows), 2) if arm == "graph" else None,
            "web_searches_mean": round(statistics.mean((r["web_search_requests"] or 0) for r in rows), 2) if arm == "web" else None,
            "questions": rows})
    cost_total = 0.0
    if os.path.exists(os.path.join(HERE, "costlog.jsonl")):
        with open(os.path.join(HERE, "costlog.jsonl")) as f:
            cost_total = sum(float(json.loads(l).get("cost") or 0) for l in f if l.strip())
    out = {"questions": list(gt.values()), "arms": arms, "openrouter_spend_logged_usd": round(cost_total, 4)}
    with open(os.path.join(HERE, "results.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=str)
    print("\n| model | arm | right | list+count right | single facts right | mean F1 | don't know | confident wrong | cost USD | median s |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for a in arms:
        print(f"| {a['model']} | {a['arm']} | {a['right']}/{a['answered']} | {a['list_and_count_right']}/{a['list_and_count_total']} "
              f"| {a['single_fact_right']}/{a['single_fact_total']} "
              f"| {a['mean_f1']:.2f} | {a['dont_know']} | {a['confident_wrong']} | {a['cost_usd']:.3f} | {a['latency_median_s']} |")
    ids = sorted(gt)
    print("\n| q | " + " | ".join(f"{a['model'].split('/')[-1]} {a['arm']}" for a in arms) + " |")
    print("|---|" + "---|" * len(arms))
    for qid in ids:
        cells = []
        for a in arms:
            r = next((x for x in a["questions"] if x["qid"] == qid), None)
            cells.append("." if r is None else ("right" if r["right"] else "idk" if r["dont_know"] else f"wrong (F1 {r['f1']:.2f})"))
        print(f"| {qid} | " + " | ".join(cells) + " |")
    print(f"\nlogged OpenRouter spend: {cost_total:.4f} USD; wrote results.json")
    return out


if __name__ == "__main__":
    main()
