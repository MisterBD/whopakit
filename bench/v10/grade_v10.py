"""Strict automatic grading of the sealed v10 benchmark: every answer in answers/<arm>/pass<k>/<qid>.json against
ground_truth.json (sealed before any pass); writes results_v10.json and prints the tables (markdown).

  python3 grade_v10.py

Same rules as the v9 grader (../grade.py, imported as is), plus one answer type:
  list_plant : a list of health-mark codes, compared as codes once spaces, dots, dashes and the EU suffix are removed.
The LAST {"answer": ...} block of each reply is parsed; no block, or null, is "don't know" (wrong, reported apart
from confident wrong answers). A list is right only with precision 1.0 and recall 1.0; partial F1 is reported.
"""
import glob
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import grade as g9  # noqa: E402  (the v9 grader: parse_answer, grade_one, normalisation rules)


def grade_one(q, found, v):
    if q["type"] != "list_plant":
        return g9.grade_one(q, found, v)
    # list_plant: the list rules of the v9 grader, with plant codes as the item key
    out = {"parsed": found, "given": v, "dont_know": v is None or (isinstance(v, str) and g9.norm_text(v) in
                                                                   ("", "unknown", "i don t know", "dont know", "null", "none"))}
    if out["dont_know"]:
        out.update(precision=0.0, recall=0.0, right=False, f1=0.0)
        return out
    exp = [g9.plant_key(e) for e in q["answer"]]
    got = [g9.plant_key(x) for x in g9.as_items(v)]
    got = [x for i, x in enumerate(got) if x and x not in got[:i]]
    hit_exp = sum(1 for e in exp if e in got)
    hit_got = sum(1 for x in got if x in exp)
    p = hit_got / len(got) if got else 0.0
    r = hit_exp / len(exp) if exp else (1.0 if not got else 0.0)
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    out.update(precision=round(p, 3), recall=round(r, 3), f1=round(f1, 3), right=(p == 1.0 and r == 1.0),
               extra=[x for x in got if x not in exp], missing=[e for e in exp if e not in got])
    return out


def summary(rows):
    n = len(rows)
    lc = [r for r in rows if r["category"] == "list_or_count"]
    sf = [r for r in rows if r["category"] == "single_fact"]
    return {"n": n, "right": sum(r["right"] for r in rows),
            "pct_right": round(100 * sum(r["right"] for r in rows) / n, 1) if n else None,
            "list_or_count_right": sum(r["right"] for r in lc), "list_or_count_n": len(lc),
            "single_fact_right": sum(r["right"] for r in sf), "single_fact_n": len(sf),
            "mean_f1": round(sum(r["f1"] for r in rows) / n, 3) if n else None,
            "dont_know": sum(r["dont_know"] for r in rows),
            "confident_wrong": sum((not r["right"]) and (not r["dont_know"]) for r in rows)}


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return round(statistics.mean(xs), 2), (round(statistics.stdev(xs), 2) if len(xs) > 1 else 0.0)


def main():
    with open(os.path.join(HERE, "ground_truth.json")) as f:
        gtf = json.load(f)
    gt = {q["id"]: q for q in gtf["questions"]}
    graded = {}
    for path in sorted(glob.glob(os.path.join(HERE, "answers", "*", "pass*", "*.json"))):
        if path.endswith(".audit.json"):  # the audit notes written next to some answers are not answers
            continue
        with open(path) as f:
            rec = json.load(f)
        q = gt.get(rec["qid"])
        if not q:
            continue
        found, v = g9.parse_answer(rec.get("final"))
        g = grade_one(q, found, v)
        g.update({"qid": rec["qid"], "type": q["type"], "category": q["category"], "layer": q["layer"],
                  "expected": q["answer"], "arm": rec["arm"], "pass": rec["pass"], "seconds": rec.get("seconds"),
                  "calls": rec.get("calls"), "searches": rec.get("searches"), "fetches": rec.get("fetches"),
                  "packet": rec.get("packet")})
        graded.setdefault((rec["arm"], rec["pass"]), []).append(g)
    arms = sorted({a for a, _ in graded})
    out = {"store_sha256": gtf["store_sha256"], "ground_truth_computed_utc": gtf["computed_utc"], "arms": {}}
    for arm in arms:
        passes = sorted(p for a, p in graded if a == arm)
        per = {p: sorted(graded[(arm, p)], key=lambda r: r["qid"]) for p in passes}
        full = [p for p in passes if len(per[p]) == len(gt)]
        a = {"passes": {p: summary(per[p]) for p in passes}, "full_passes": full}
        for key in ("pct_right", "right", "list_or_count_right", "single_fact_right", "mean_f1", "dont_know", "confident_wrong"):
            a.setdefault("over_full_passes", {})[key] = mean_sd([a["passes"][p][key] for p in full])
        secs = [r["seconds"] for p in passes for r in per[p] if r["seconds"] is not None]
        a["seconds_per_question_mean"] = round(statistics.mean(secs), 1) if secs else None
        calls = [r["calls"] for p in passes for r in per[p] if r["calls"] is not None]
        a["calls_per_question_mean"] = round(statistics.mean(calls), 2) if calls else None
        a["web_searches_total"] = sum(r["searches"] or 0 for p in passes for r in per[p])
        a["web_fetches_total"] = sum(r["fetches"] or 0 for p in passes for r in per[p])
        a["answers"] = {p: per[p] for p in passes}
        out["arms"][arm] = a
    # questions answered by both arms in every pass: the like-for-like comparison when the web arm runs a subset
    if len(arms) == 2:
        common = None
        for arm in arms:
            for p, rows in out["arms"][arm]["answers"].items():
                ids = {r["qid"] for r in rows}
                common = ids if common is None else common & ids
        out["common_subset"] = sorted(common or [])
        for arm in arms:
            vals = []
            for p, rows in out["arms"][arm]["answers"].items():
                sub = [r for r in rows if r["qid"] in common]
                vals.append(summary(sub))
            out["arms"][arm]["common_subset_passes"] = vals
            out["arms"][arm]["common_subset_over_passes"] = {
                k: mean_sd([v[k] for v in vals]) for k in ("pct_right", "right", "list_or_count_right", "single_fact_right",
                                                            "dont_know", "confident_wrong")}
    with open(os.path.join(HERE, "results_v10.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=str)
        f.write("\n")
    # tables
    print("| arm | pass | right | list or count | single facts | mean F1 | don't know | confident wrong |")
    print("|---|---|---|---|---|---|---|---|")
    for arm in arms:
        for p, s in out["arms"][arm]["passes"].items():
            print(f"| {arm} | {p} | {s['right']}/{s['n']} | {s['list_or_count_right']}/{s['list_or_count_n']} | "
                  f"{s['single_fact_right']}/{s['single_fact_n']} | {s['mean_f1']:.2f} | {s['dont_know']} | {s['confident_wrong']} |")
    print()
    for arm in arms:
        a = out["arms"][arm]
        print(arm, "full passes", a["full_passes"], "mean, sd over full passes", json.dumps(a["over_full_passes"]),
              "| s/question", a["seconds_per_question_mean"], "| calls/question", a["calls_per_question_mean"],
              "| searches", a["web_searches_total"], "| fetches", a["web_fetches_total"])
        if "common_subset_over_passes" in a:
            print("   common subset", len(out["common_subset"]), json.dumps(a["common_subset_over_passes"]))
    print()
    ids = sorted(gt)
    cols = [(arm, p) for arm in arms for p in out["arms"][arm]["passes"]]
    print("| q | " + " | ".join(f"{a} {p}" for a, p in cols) + " |")
    print("|---|" + "---|" * len(cols))
    for qid in ids:
        cells = []
        for a, p in cols:
            r = next((x for x in out["arms"][a]["answers"][p] if x["qid"] == qid), None)
            cells.append("." if r is None else ("right" if r["right"] else "idk" if r["dont_know"] else f"wrong {r['f1']:.2f}"))
        print(f"| {qid} | " + " | ".join(cells) + " |")
    return out


if __name__ == "__main__":
    main()
