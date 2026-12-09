"""Packets of questions handed to the answering agents, fixed before any pass (seeds below, sealed with the key).

  python3 packets.py            # prints plan.json content and writes plan.json

Each pass shuffles the 39 question ids with its own seed and cuts them into packets of at most 10 (one agent per
packet, at most 4 agents at a time). The web arm has a budget of 150 web searches for the whole benchmark: pass 1 asks
every question; passes 2 and 3 ask the first K ids of WEB_SUBSET_ORDER, a random order drawn here, K set after pass 1
from the searches left (K = floor(left / 2 / 2): two passes, at most 2 searches per question).
"""
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = {"1": 101, "2": 202, "3": 303}
WEB_SUBSET_SEED = 7
PACKET = 10


def ids():
    with open(os.path.join(HERE, "questions.json")) as f:
        return [q["id"] for q in json.load(f)["questions"]]


def cut(seq, n=PACKET):
    k = -(-len(seq) // n)                     # number of packets
    size = -(-len(seq) // k)                  # balanced sizes
    return [seq[i:i + size] for i in range(0, len(seq), size)]


def plan():
    all_ids = ids()
    out = {"packet_max": PACKET, "seeds": SEEDS, "web_subset_seed": WEB_SUBSET_SEED, "passes": {}}
    for p, seed in SEEDS.items():
        order = all_ids[:]
        random.Random(seed).shuffle(order)
        out["passes"][p] = {"order": order, "packets": cut(order)}
    sub = all_ids[:]
    random.Random(WEB_SUBSET_SEED).shuffle(sub)
    out["web_subset_order"] = sub
    return out


def web_subset_packets(k, pass_no):
    """Passes 2 and 3 of the web arm: the first k ids of the sealed random order, in the order of that pass."""
    pl = plan()
    chosen = set(pl["web_subset_order"][:k])
    order = [q for q in pl["passes"][str(pass_no)]["order"] if q in chosen]
    return cut(order)


if __name__ == "__main__":
    pl = plan()
    with open(os.path.join(HERE, "plan.json"), "w") as f:
        json.dump(pl, f, indent=1)
        f.write("\n")
    print(json.dumps(pl, indent=1))
