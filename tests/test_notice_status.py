"""Seventh review (19/12/2026): the end of a recall is no recall, and an allergen list names every family.

- A lift or a closure published as a notice of its own (Italian "Revoca", Slovenian "PREKLIC OBVESTILA", Dutch
  "ingetrokken", Norwegian "kalles ikke tilbake likevel") is tied to the recall it ends, which takes its status, or
  leaves the graph; a recall rewritten as cancelled ("ANNULLERET") is lifted in place.
- A lifted recall counts nowhere: no plant count (p.recalls), no "recalled" marker on a sister product, no sister to
  check, no rings. A closed one counts.
- Allergen families by species ("orge et anchois" is gluten and fish), only in the list of the reason: the food that
  carries the allergen is not one more allergen.
- A germ named in the reason wins over a collector's allergen class taken from the product's name (milk of a cheese).
"""
import json

import pytest

import build


def rec(id, date, title, category="", reason="", lots=(), marks=(), gtins=(), source="salute", country="IT"):
    return {"id": id, "date": date, "title": title, "category": category, "reason": reason, "lots": list(lots),
            "health_marks": list(marks), "gtins": list(gtins), "source": source, "country": country,
            "url": f"https://example.org/{id}"}


# ---------------------------------------------------------------- what a status notice is
@pytest.mark.parametrize("category,reason,kind", [
    ("Revoca per scadenza prodotto", "", "closed"),
    ("Revoca per analisi di revisione favorevole", "RASFF 2020.3791 Annullamento richiamo per esito favorevole", "lifted"),
    ("Altro motivo di revoca", "REVOCA DEL RICHIAMO DOPO CAMPIONAMENTO UFFICIALE CON ESITO CONFORME", "lifted"),
    ("Altro motivo di revoca", "", "closed"),                    # no cause given: the recall is presumed real
    ("Altro motivo di revoca", "PRESENZA DI LATTOSIO IN PRODOTTO SENZA LATTOSIO", "closed"),
    ("Revoca richiamo", "", "closed"),
    ("Revoca richiamo", "L'irregolarità, presenza di Listeria, era stata riscontrata in campioni manipolati ed "
                        "analizzati in autocontrollo da un soggetto terzo.", "lifted"),
])
def test_italian_revocations(category, reason, kind):
    assert build.notice_status(rec("it-x", "2020-01-01", "Prodotto", category, reason)) == (kind, "notice")


def test_italian_recall_is_no_status_notice():
    assert build.notice_status(rec("it-y", "2020-01-01", "Prodotto", "Richiamo per rischio microbiologico",
                                   "PRESENZA DI LISTERIA MONOCYTOGENES")) == ("", "")


def test_status_notices_of_other_sources():
    si = rec("si-1", "2026-04-30", "Zeliščni liker - PREKLIC OBVESTILA", reason="Živilo je skladno.", source="uvhvvr")
    no = rec("no-1", "2024-12-19", "Manna Økologiske Dadler uten stein kalles ikke tilbake likevel", source="mattilsynet")
    nl = rec("nl-1", "2025-11-18", "ingetrokken - Salami van Picnic en ALDI", source="nvwa")
    assert build.notice_status(si) == ("lifted", "notice")
    assert build.notice_status(no) == ("lifted", "notice")
    assert build.notice_status(nl) == ("lifted", "notice")
    dk = rec("dk-1", "2021-11-05", "ANNULLERET - Udeklareret allergen i grønne oliven", source="fvst",
             reason="Opdateret d. 08.11.2021: Produktet har ikke været udbudt til salg i Danmark.")
    assert build.notice_status(dk) == ("lifted", "in_place")
    left, log = build.apply_notice_status([dk])
    assert left == [dk] and dk["status"] == "lifted" and dk["status_date"] == "2021-11-08"
    assert dk["status_url"] == dk["url"] and log[0]["outcome"] == "in_place"


def test_recall_word_preklic_alone_is_no_lift():
    # "opoziv", "preklic" inside a sentence, "élevée de", "granulated": no status
    assert build.notice_status(rec("si-2", "2026-01-01", "Odpoklic piškotov", reason="teneur élevée de sel",
                                   source="uvhvvr")) == ("", "")


# ---------------------------------------------------------------- tying a status notice to the recall it ends
def test_lift_tied_on_lot_and_product():
    orig = rec("it-4dcb7432", "2017-10-06", "Tacchino Arrosto LiberaMente", "Richiamo per rischio microbiologico",
               "PRESENZA DI LISTERIA MONOCYTOGENES", lots=["141117"], marks=["IT 823 L"])
    lift = rec("it-861107ee", "2017-10-25", "Tacchino Arrosto Liberamente", "Revoca richiamo",
               "L'irregolarità, presenza di Listeria, era stata riscontrata in campioni manipolati ed analizzati in "
               "autocontrollo da un soggetto terzo.", lots=["141117"], marks=["IT 823 L"])
    other = rec("it-other", "2017-10-10", "Mortadella", "Richiamo per rischio microbiologico", lots=["999"])
    left, log = build.apply_notice_status([orig, lift, other])
    assert [r["id"] for r in left] == ["it-4dcb7432", "it-other"]          # the lift is no node of its own
    assert orig["status"] == "lifted" and orig["status_date"] == "2017-10-25"
    assert orig["status_url"] == lift["url"] and orig["status_reason"].startswith("Revoca richiamo: ")
    assert other["status"] == ""
    assert log == [dict(log[0], id="it-861107ee", status="lifted", outcome="tied", tied_to=["it-4dcb7432"])]


def test_lift_without_its_recall_leaves_the_graph():
    # DK-1746 (Polar Salmon): two lift notices, same lot 19152282, same RASFF 2020.3791, the recall itself not published
    lifts = [rec(f"it-{k}", "2020-10-01", "Salmone Selvaggio Sockeye affumicato 100 g",
                 "Revoca per analisi di revisione favorevole",
                 "RASFF 2020.3791 Annullamento richiamo per esito favorevole in revisione di analisi.",
                 lots=["19152282"], marks=["DK-1746"]) for k in ("b23089d4", "e4db3793")]
    left, log = build.apply_notice_status(lifts)
    assert left == [] and {x["outcome"] for x in log} == {"left_out"}


def test_lift_never_tied_on_the_name_alone():
    orig = rec("it-a", "2021-01-10", "TONNO IN OLIO DI GIRASOLE 1750 gr.", "Richiamo per rischio microbiologico")
    lift = rec("it-b", "2021-02-12", "TONNO IN OLIO DI GIRASOLE 1750 gr.", "Revoca per analisi di revisione favorevole",
               "REVOCA RICHIAMO PER POSSIBILE RISCHIO MICROBIOLOGICO PER ANALISI FAVOREVOLI")
    left, log = build.apply_notice_status([orig, lift])
    assert [r["id"] for r in left] == ["it-a"] and orig["status"] == "" and log[0]["outcome"] == "left_out"
    # a closure may be (same name, no lot printed, within 60 days): it does not take the recall out of the counts
    close = rec("it-c", "2021-02-12", "TONNO IN OLIO DI GIRASOLE 1750 gr.", "Revoca per scadenza prodotto")
    orig["status"] = ""
    left, log = build.apply_notice_status([orig, close])
    assert orig["status"] == "closed" and log[0]["tied_to"] == ["it-a"]


def test_same_lot_other_product_is_not_tied():
    orig = rec("it-m", "2022-03-01", "MIELE DI FIORI", "Richiamo per rischio chimico", lots=["L123"])
    lift = rec("it-n", "2022-04-01", "MIELNESS CREMA SPALMABILE", "Revoca per analisi di revisione favorevole",
               "esito favorevole", lots=["L123"])
    build.apply_notice_status([orig, lift])
    assert orig["status"] == ""


def test_published_before_the_recall_is_not_tied():
    lift = rec("it-p", "2022-01-01", "Salame", "Revoca per scadenza prodotto", lots=["777"])
    orig = rec("it-q", "2022-02-01", "Salame", "Richiamo per rischio microbiologico", lots=["777"])
    build.apply_notice_status([orig, lift])
    assert orig["status"] == ""


def test_a_lift_wins_over_a_closure():
    orig = rec("it-r", "2023-01-01", "Robiola", "Richiamo per rischio microbiologico", lots=["R1234"])
    close = rec("it-s", "2023-03-01", "Robiola", "Revoca per scadenza prodotto", lots=["R1234"])
    lift = rec("it-t", "2023-02-01", "Robiola", "Revoca per analisi di revisione favorevole", "esito favorevole",
               lots=["R1234"])
    build.apply_notice_status([orig, close, lift])
    assert orig["status"] == "lifted" and orig["status_date"] == "2023-02-01"


def test_plant_count_leaves_lifted_recalls_out():
    # p.recalls (n_recalls): a lifted recall is none; a closed one is (it took place)
    recalls = {"a": {"status": ""}, "b": {"status": "lifted"}, "c": {"status": "closed"}}
    counts = build.plant_recall_ids(recalls, [("a", "FR-1"), ("b", "FR-1"), ("c", "FR-1"), ("b", "FR-2")])
    assert counts["FR-1"] == {"a", "c"} and not counts["FR-2"]


# ---------------------------------------------------------------- allergen families
@pytest.mark.parametrize("text,known,lang,want", [
    # 9557: barley and anchovies
    ("défaut étiquetage: présence des allergènes orge et anchois dans le produit et étiqueté comme traces éventuelles",
     "", "fr", "gluten,fish"),
    # Jumbo wrap: wheat gluten and fish
    ("Hierdoor staat niet vermeld dat het product tarwegluten en vis bevat.", "gluten", "nl", "gluten,fish"),
    # Salling Cordon Bleu: wheat, barley, milk, whey protein and egg
    ("Allergenerne hvede, byg, mælk, valleprotein og æg fremgår derfor ikke af produkternes mærkning.", "gluten", "da",
     "milk,gluten,eggs"),
    ("Allergens: Almonds, Cashew Nuts, Cereals containing Gluten, Hazelnuts, Milk, Peanuts, Soya.", "nuts", "en",
     "milk,gluten,soybeans,nuts,peanuts"),
    ("Allergènes non mentionnés sur l'étiquette : Blé, oeuf, lait, soja", "", "fr", "milk,gluten,eggs,soybeans"),
    ("PRESENZA DI ALLERGENI SOIA E SENAPE NON INDICATI IN ETICHETTA", "soybeans", "it", "soybeans,mustard"),
    ("ne mentionne pas la présence de crevette et de céleri", "", "fr", "celery,crustaceans"),
    ("Not declared allergen shrimp, lobster, fish and celery in cheese croquette", "crustaceans", "en",
     "fish,celery,crustaceans"),
    ("Contamination with Aflatoxin and undeclared allergens in milk chocolate (findings: peanut - undeclared - "
     "allergens - faulty labelling or claims; Aflatoxin - mycotoxins; hazelnut - undeclared - allergens)", "milk", "en",
     "milk,nuts,peanuts"),
    # the food is not one more allergen
    ("High sulfite content in frozen shrimp (findings: E220- sulfur dioxide - undeclared - allergens)",
     "sulphur-dioxide-and-sulphites", "en", "sulphur-dioxide-and-sulphites"),
    ("undeclared mustard in pasteurized cow's milk cream cheese", "mustard", "en", "mustard"),
    ("Unlabelled allergen soja in whey protein isolate (findings: soya - presence - allergens)", "soybeans", "en",
     "soybeans"),
    ("undeclared allergen sulphite (sulfur dioxide; E220) in coconut milk, from Thailand",
     "sulphur-dioxide-and-sulphites", "en", "sulphur-dioxide-and-sulphites"),
    ("Undeclared allergen (mustard) in scrambled egg substitute from Germany", "mustard", "en", "mustard"),
    ("Presencia del alérgeno (huevo) en langostinos rebozados de Vietnam.", "eggs", "es", "eggs"),
    ("Undeclared Allergen (albumin) in tuna from Ecuador", "", "en", ""),
    ("Undeclared ingredient anchovy extract in frozen ready meal", "", "en", "fish"),
    # 3326: a scallop spread under the back label of a dab rillettes: the fish is the wrong label, not the allergen
    ("substances allergisantes non déclarées | erreur étiquetage: contre-étiquette de la rillettes de limande citron "
     "poivre de malabar 90g", "", "fr", ""),
    # 24380: shrimp nems packed as pork nems, the allergen word is in the risk field, beside the reason
    ("substances allergisantes non déclarées | erreur d'étiquetage du fournisseur : nems aux crevettes ont été "
     "conditionnés et étiquetés à la place des nems au porc.", "", "fr", "crustaceans"),
])
def test_allergen_families_listed(text, known, lang, want):
    known = known or build.allergens_in(text.lower(), species=False)
    assert build.allergens_listed(text, known, lang) == want


def test_rappelconso_allergens_by_species():
    assert build.classify_hazard("substances allergisantes non déclarées | présence des allergènes orge et anchois") \
        == ("allergen", "", "gluten,fish")
    assert build.allergens_in("noix de saint-jacques") == "molluscs"        # a scallop, not a nut
    assert build.allergens_in("salmonella") == "" and build.allergens_in("lachsschinken") == ""


def _eu(tmp_path, **r):
    folder = tmp_path / "eu"
    folder.mkdir(exist_ok=True)
    base = {"id": "pl-gis-x", "country": "PL", "source": "gis", "date": "2020-07-16", "lang": "pl",
            "url": "https://www.gov.pl/x", "title": "", "reason": "", "hazard": "", "allergen": []}
    base.update(r)
    (folder / "pl-gis.jsonl").write_text(json.dumps(base, ensure_ascii=False) + "\n", encoding="utf-8")
    recs, _ = build.eu_records(str(folder))
    return recs[0]


def test_germ_wins_over_a_collector_allergen_from_the_name(tmp_path):
    # pl-gis-65b628fb20bd: Listeria in a raw cow's milk cheese, filed as milk by the collector
    r = _eu(tmp_path, title="Wycofanie z obrotu partii produktu pn. SER KORYCIŃSKI, Ser dojrzewający z surowego, "
                            "pełnego mleka krowiego", hazard="allergen", allergen=["milk"],
            reason="Obecność bakterii Listeria monocytogenes wykryto w trakcie badań urzędowych w 3 z 5 badanych "
                   "próbek.")
    assert (r["hazard"], r["pathogen"], r["allergen"]) == ("microbiological", "listeria", "")
    # an undeclared allergen the reason names stays one, even beside a germ
    r = _eu(tmp_path, title="Ciastka", hazard="allergen", allergen=["milk"],
            reason="Niezadeklarowany alergen: mleko. Produkt wolny od Salmonella.")
    assert r["hazard"] == "allergen"
    # Alternaria toxins are a mycotoxin, not a mould or an allergen
    r = _eu(tmp_path, title="Sól sezamowa", hazard="allergen", allergen=["sesame-seeds"],
            reason="wycofaniu soli sezamowej ze względu na możliwą obecność toksyn Alternaria w produkcie")
    assert r["hazard"] == "chemical"


def test_collector_list_completed_by_the_reason(tmp_path):
    r = _eu(tmp_path, id="nl-nvwa-x", country="NL", source="nvwa", lang="nl", hazard="allergen", allergen=["gluten"],
            title="Jumbo wraphapje gerookte zalm met roomkaas (allergenen)",
            reason="Op het product zit mogelijk een verkeerd etiket. Hierdoor staat niet vermeld dat het product "
                   "tarwegluten en vis bevat.")
    assert r["allergen"] == "gluten,fish"


# ---------------------------------------------------------------- the API (example store, statuses set in the test)
def _set_status(app, ids, status):
    with app._lock:
        app._exec.submit(lambda: list(app._db.execute(
            "MATCH (r:Recall) WHERE r.id IN $ids SET r.status = $s, r.status_date = $d, r.status_reason = $w, "
            "r.status_url = $u", {"ids": ids, "s": status, "d": "2025-03-01" if status else "",
                                  "w": "esito favorevole" if status else "", "u": "https://example.org/lift" if status
                                  else ""}))).result()
    app._cache.clear()
    app._NOTICE_STATUS = None


def _data(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def test_api_status_fields_everywhere(client, app_module):
    d = _data(client.get("/api/recall/17265"))
    assert {k: d["recall"][k] for k in app_module.STATUS_FIELDS} == dict.fromkeys(app_module.STATUS_FIELDS, "")
    d = _data(client.get("/api/plant/FR-25-155-001"))
    assert d["recalls"] and all(set(app_module.STATUS_FIELDS) <= set(r) for r in d["recalls"])
    d = _data(client.get("/api/recalls?limit=5"))
    assert all(r["status"] == "" for r in d["recalls"]) and d["listed"] >= d["total"]


def test_api_lifted_sister_notices_mark_nothing(client, app_module):
    """A sister product whose only notices are lifted is not marked recalled: siblings, why, product, rings."""
    before = _data(client.get("/api/recall/17265"))["sibling_totals"]
    try:
        _set_status(app_module, ["17473", "17495"], "lifted")
        d = _data(client.get("/api/recall/17265"))
        sib = next(s for s in d["siblings"] if s["code"] == "3760074963249")
        assert sib["own_recalls"] == [] and sib["status"] == "check"
        assert d["sibling_totals"]["with_own"] < before["with_own"]
        assert d["sibling_totals"]["total"] == before["total"]
        w = _data(client.get("/api/why/17265/3760074963249"))
        assert w["own_notices"] == []
        p = _data(client.get("/api/product/3760074963249"))
        assert {r["id"]: r["status"] for r in p["own_recalls"]} == {"17473": "lifted", "17495": "lifted"}
        rings = _data(client.get("/api/recall/17265/rings"))
        for ring in rings["rings"]:
            for e in ring["examples"]:
                assert not {"17473", "17495"} & set(e["own_recalls"])
        pl = _data(client.get("/api/plant/FR-25-155-001"))
        assert {r["id"]: r["status"] for r in pl["recalls"] if r["id"] in ("17473", "17495")} == \
            {"17473": "lifted", "17495": "lifted"}
        assert next(r for r in pl["recalls"] if r["id"] == "17473")["status_url"] == "https://example.org/lift"
        # closed: it took place, the marker stays
        _set_status(app_module, ["17473", "17495"], "closed")
        assert _data(client.get("/api/why/17265/3760074963249"))["own_notices"]
    finally:
        _set_status(app_module, ["17473", "17495"], "")


def test_api_lifted_recall_has_no_sisters_and_no_rings(client, app_module):
    fr_before = next(c for c in _data(client.get("/api/stats"))["recall_countries"] if c["code"] == "FR")["notices"]
    try:
        _set_status(app_module, ["17265"], "lifted")
        d = _data(client.get("/api/recall/17265"))
        assert d["recall"]["status"] == "lifted" and d["recall"]["status_date"] == "2025-03-01"
        assert d["siblings"] == [] and d["sibling_totals"]["total"] == 0 and d["cascade"] is None
        rings = _data(client.get("/api/recall/17265/rings"))
        assert rings["rings"] == [] and rings["lifted"] is True
        assert client.get("/api/why/17265/3760074963249").status_code == 404
        top = _data(client.get("/api/recalls/top"))
        assert "17265" not in [r["id"] for r in top["recalls"]]
        lst = _data(client.get("/api/recalls?country=FR&limit=100"))
        assert lst["listed"] == lst["total"] + 1
        st = _data(client.get("/api/stats"))
        assert next(c for c in st["recall_countries"] if c["code"] == "FR")["notices"] == fr_before - 1
    finally:
        _set_status(app_module, ["17265"], "")
