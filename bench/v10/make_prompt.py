"""Build the exact prompt of one answering agent, and file its reply as one raw JSON per question.

  python3 make_prompt.py prompt <arm> <pass> <packet ids comma-separated> <packet label>
  python3 make_prompt.py record <arm> <pass> <packet label> <reply.txt> <seconds> <agent id>

prompt : prints the prompt (prompts/<arm>.txt, questions from questions.json: no answer, no Cypher).
record : splits the agent's final message into blocks "### <id>", writes answers/<arm>/pass<k>/<id>.json with the
         raw block ("final"), the calls the agent reports, and seconds = packet wall time / questions in the packet;
         the whole reply is kept as answers/<arm>/pass<k>/<packet label>.txt.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASK = ("{question}\nEnd your reply with a JSON block on its own line: {{\"answer\": <ANSWER>}} where <ANSWER> is "
       "{format}. If you don't know, use {{\"answer\": null}}.")


def questions():
    with open(os.path.join(HERE, "questions.json")) as f:
        return {q["id"]: q for q in json.load(f)["questions"]}


def prompt(arm, pass_no, ids, label):
    qs = questions()
    with open(os.path.join(HERE, "prompts", f"{arm}.txt")) as f:
        tpl = f.read()
    body = "\n\n".join(f"[{i}] " + ASK.format(question=qs[i]["question"], format=qs[i]["format"]) for i in ids)
    return (tpl.replace("{PASS}", str(pass_no)).replace("{PACKET}", label).replace("{QUESTIONS}", body)
            .replace("{MAXSEARCH}", str(2 * len(ids))))


def record(arm, pass_no, label, reply_path, seconds, agent):
    with open(reply_path) as f:
        text = f.read()
    d = os.path.join(HERE, "answers", arm, f"pass{pass_no}")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{label}.txt"), "w") as f:
        f.write(text)
    blocks = re.split(r"(?m)^###\s*\[?([QV]\d\d)\]?\s*$", text)
    found = {}
    for i in range(1, len(blocks) - 1, 2):
        found[blocks[i]] = blocks[i + 1].strip()
    n = len(found)
    for qid, block in found.items():
        num = lambda k: (int(m.group(1)) if (m := re.search(rf"(?im)^\W*{k}\W*:\s*(\d+)", block)) else None)
        nums = {"calls": num("calls"), "searches": num("searches"), "fetches": None}
        m = re.search(r"(?i)searches:\s*(\d+)\s*,\s*fetches:\s*(\d+)", block)
        if m:
            nums.update(searches=int(m.group(1)), fetches=int(m.group(2)))
        rec = {"qid": qid, "arm": arm, "pass": int(pass_no), "packet": label, "agent": agent,
               "seconds": round(float(seconds) / n, 1) if n else None, "packet_seconds": float(seconds),
               "packet_size": n, "final": block, **nums}
        with open(os.path.join(d, f"{qid}.json"), "w") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
            f.write("\n")
    print(f"{arm} pass {pass_no} {label}: {n} answers filed ({', '.join(sorted(found))})")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "prompt" and len(a) == 5:
        print(prompt(a[1], a[2], a[3].split(","), a[4]))
    elif a and a[0] == "record" and len(a) == 7:
        record(a[1], a[2], a[3], a[4], a[5], a[6])
    else:
        sys.exit(__doc__)
