"""Eighth review (19/12/2026).

- A recall cancelled in place outside its title and reason (the Slovenian measure field "Odpoklic - preklic", a Danish
  lead "Annulleres ...") is lifted, with its date, its cause and its link; a cancellation that names part of the
  products only (the Finnish figs and goji berries) leaves the notice as it is.
- Allergens: dairy products are milk, a plant drink called milk is no milk, and when a French notice says what the
  allergy is about ("allergiques au gluten", "allergènes ...", "non déclarée (... d'oeuf)"), the milk of the recipe or
  of the process is not one more allergen. The API reads the same list everywhere.
- Brands: "L'Étal" and "L’Étal" are one family; "eco+" names Eco+.
- One total of recalls: the Recall nodes less the lifted ones.
"""
import json

import pytest

import build


def rec(id, date, title, reason="", source="uvhvvr", country="SI", status_text="", **kw):
    r = {"id": id, "date": date, "title": title, "category": "", "reason": reason, "lots": [], "health_marks": [],
         "gtins": [], "source": source, "country": country, "url": f"https://example.org/{id}",
         "status_text": status_text}
    r.update(kw)
    return r


# ---------------------------------------------------------------- B1: status outside title and reason
LIMES = ("Odpoklic - preklic 18.10.2024 | PREKLIC ODPOKLICA - izvajalec dejavnosti je preklical odpoklic po prejemu "
         "obvestila dobavitelja, da navedeni Lot ni predmet odpoklica (posodobljeno 18.10.2024)")


def test_slovenian_measure_field_lifts_in_place():
    r = rec("si-uvhvvr-68ab98af1c20", "2024-10-15", "Limete",
            reason="V živilu so bile ugotovljene presežene najvišje predpisane mejne vrednosti fitofarmacevtskih "
                   "sredstev.", status_text=LIMES, gtins=["3564706579484"], lots=["420210"])
    assert build.notice_status(r) == ("lifted", "in_place")
    left, log = build.apply_notice_status([r])
    assert left == [r] and r["status"] == "lifted" and r["status_date"] == "2024-10-18"
    assert r["status_reason"] == LIMES and r["status_url"] == r["url"]
    assert log[0]["outcome"] == "in_place"


def test_slovenian_cancellation_without_cause_is_a_closure():
    # "odpoklic - preklicano" after a warning was added to the pack: the recall took place
    r = rec("si-uvhvvr-665cf7d75ef4", "2024-04-17", "Koruzna moka", reason="-",
            status_text='odpoklic - preklicano | Na pakiranje živila je vključeno opozorilo "Lahko vsebuje sledi '
                        'GLUTENA".')
    assert build.notice_status(r) == ("closed", "in_place")
    # a favourable analysis is a lift, its "posodobljeno" date the status date
    r = rec("si-uvhvvr-aac3acb9da50", "2024-04-12", "Pršut narezek", reason="-",
            status_text="Umik/odpoklic - preklicano | Živilo izpolnjuje mikrobiološka merila iz EU zakonodaje "
                        "(posodobljeno 19.4.2024)")
    assert build.notice_status(r) == ("lifted", "in_place")
    assert build._status_date(r, "in_place") == "2024-04-19"


def test_danish_lead_and_section():
    r = rec("dk-fvst-86719f72a987", "2025-03-04", "Risiko for sesam i hvid birkes", source="fvst", country="DK",
            reason="Grundet en fejl ved pakning er der risiko for at der kan være blandet sesamfrø i nogle af posene.",
            status_text="Annulleres, da der ikke har været salg til detailbutikker.")
    assert build.notice_status(r) == ("lifted", "in_place")
    r = rec("dk-fvst-d1743e3cf74a", "2026-01-08", "ANNULLERET: Tilbagekald - Pesticidrester i økologiske tørrede "
            "kidneybønner", source="fvst", country="DK",
            status_text="ANNULLERET: Tilbagekald - Pesticidrester i økologiske tørrede kidneybønner | OPDATERING d. "
                        "19.03.2026: Midsona Danmark A/S ANNULLERER DENNE TILBAGEKALDELSE.")
    assert build.notice_status(r) == ("lifted", "in_place")
    assert build._status_date(r, "in_place") == "2026-03-19"


def test_cancellation_of_part_of_the_products_changes_nothing():
    # figs (ochratoxin) and goji berries (Salmonella): the goji recall alone is cancelled, the figs stay recalled
    r = rec("fi-ruokavirasto-25a34c56a872", "2024-01-10", "Viikunoissa okratoksiinia ja goji-marjoissa "
            "salmonellaepäily", source="ruokavirasto", country="FI",
            status_text="Takaisinvetoa on päivitetty 22.1.2024: Goji-marjojen takaisinveto perutaan.")
    assert build.notice_status(r) == ("", "")


def test_new_status_notice_titles():
    fi = rec("fi-1", "2024-01-22", "Goji-marjojen takaisinveto perutaan", source="ruokavirasto", country="FI",
             reason="saksalaisessa laboratoriossa oli tapahtunut erehdys, ja gojimarjoja koskeva takaisinveto voidaan "
                    "aiheettomana perua.")
    no = rec("no-1", "2024-11-12", "SA GIANG rekechips fra Vietnam trekkes ikke tilbake likevel",
             source="mattilsynet", country="NO")
    assert build.notice_status(fi) == ("lifted", "notice")
    assert build.notice_status(no) == ("lifted", "notice")
    assert build._product_words(no) == {"sa", "giang", "rekechips", "fra", "vietnam"}


def test_no_status_text_no_status():
    assert build.notice_status(rec("si-2", "2024-06-12", "Limete", reason="Prisotnost klorpirifos.")) == ("", "")
    # a withdrawn product is no cancelled recall
    assert build.notice_status(rec("no-2", "2024-01-01", "Kokosolje", source="mattilsynet", country="NO",
                                   status_text="Importøren har trukket tilbake varene.")) == ("", "")


def test_status_reason_cut_on_a_word():
    long = "Revoca per analisi di revisione favorevole: " + "I controlli veterinari hanno dato esito conforme. " * 12
    r = rec("it-1", "2017-10-25", "Tacchino", category="Revoca per analisi di revisione favorevole", source="salute",
            country="IT", reason=long)
    w = build._status_reason(r, "notice")
    assert len(w) <= build.STATUS_REASON_MAX and w.endswith(" ...") and "I controlli veterinari" in w


def test_eu_records_keep_status_text(tmp_path):
    folder = tmp_path / "eu"
    folder.mkdir()
    base = {"id": "si-uvhvvr-x", "country": "SI", "source": "uvhvvr", "date": "2024-10-15", "lang": "sl",
            "url": "https://www.gov.si/x", "title": "Limete", "reason": "Ostanki pesticidov.", "hazard": "chemical",
            "status_text": LIMES}
    (folder / "si-uvhvvr.jsonl").write_text(json.dumps(base, ensure_ascii=False) + "\n", encoding="utf-8")
    recs, _ = build.eu_records(str(folder))
    assert recs[0]["status_text"] == LIMES
    assert build.notice_status(recs[0]) == ("lifted", "in_place")


# ---------------------------------------------------------------- B4: allergens
@pytest.mark.parametrize("text,want", [
    # 11915: dairy products are milk
    ("anomalie d'étiquetage | presence d'une mauvaise etiquette au dos de la barquette, qui ne mentionne pas la bonne "
     "liste d'ingredients dont les allergenes gluten/oeufs/produits laitiers", "milk,gluten,eggs"),
    # 9392: a coconut drink box around soy drink bricks: soy, not milk
    ("substances allergisantes non déclarées|anomalie d'étiquetage | sur-conditionnement avec une cartonnette lait de "
     "coco fluide au lieu de lait de soja | erreur d’emballage externe (cartonnette « lait de coco fluide » entourant "
     "des briquettes de « lait de soja fluide »)", "soybeans"),
    # 7856: egg lysozyme undeclared; the milk is about its heat treatment
    ("substances allergisantes non déclarées | il est recommandé aux personnes allergiques à l'oeuf et ses dérivés de ne "
     "pas consommer ces produits. | bethmale étiqueté fourme d'ambert avec substance allergisante non déclarée "
     "(lysozyme d'oeuf) et traitement du lait différent (pasteurisé au lieu de thermisé)", "eggs"),
    # 14783: rice pudding and semolina pudding: the milk is the dessert, the gluten the allergen
    ("substances allergisantes non déclarées | risque pour les personnes intolérantes ou allergiques au gluten | les pots "
     "de riz au lait sur lit de caramel nova contiennent de la semoule au lait : risque pour les personnes intolérantes "
     "ou allergiques au gluten", "gluten"),
    # 3306: wheat flour contaminated by lupin: the flour is the food
    ("substances allergisantes non déclarées | contamination fortuite des farines de blé par du lupin (allergène "
     "majeur)", "lupin"),
    # 12883, 11376: what may be there as traces stays in the list
    ("substances allergisantes non déclarées | erreur d'étiquetage - présence de l'allergène soja, peut contenir du "
     "gluten", "gluten,soybeans"),
    ("substances allergisantes non déclarées | ces produits sont susceptibles de contenir l’allergène blé et des traces "
     "éventuelles d’œuf.", "gluten,eggs"),
    # unchanged: 9557, 18047, 24002
    ("substances allergisantes non déclarées | défaut étiquetage: présence des allergènes orge et anchois dans le "
     "produit et étiqueté comme traces éventuelles", "gluten,fish"),
    ("substances allergisantes non déclarées | erreur étiquetage : traces d'allergènes non mentionnées : gluten, fruits "
     "à coque, arachide, soja, sulfites, moutarde, céleri", "gluten,soybeans,nuts,peanuts,mustard,"
     "sulphur-dioxide-and-sulphites,celery"),
    ("substances allergisantes non déclarées | présence des allergènes mollusque (noix de saint-jacques), gluten (blé) "
     "et traces de céleri non étiquetés dans la liste", "gluten,celery,molluscs"),
])
def test_rappelconso_allergen_lists(text, want):
    assert build.classify_hazard(text) == ("allergen", "", want)


def test_plant_drinks_are_no_milk():
    assert build.allergens_in("lait d'amande", species=False) == "nuts"
    assert build.allergens_in("coconut milk and soy milk", species=False) == "soybeans"
    assert build.allergens_in("Kokosmilch".lower(), species=False) == ""
    assert build.allergens_in("lait de vache et soja", species=False) == "milk,soybeans"
    assert build.allergens_in("lait de chèvre", species=False) == "milk"
    # Dutch "of" is "or": milk or soy stays two allergens
    assert build.allergens_listed("eet het product niet als u allergisch bent voor melk of soja", "milk", "nl") \
        == "milk,soybeans"


def test_english_undeclared_names_the_allergen():
    assert build.allergens_listed("Recall of Young's Seafood Breaded Fish Fillets because of undeclared milk",
                                  "fish", "en") == "milk"
    # the FSA "allergy to" sentences keep every family
    t = ("Milk, egg and wheat (gluten), and may contain nuts The product is a possible health risk for anyone with an "
         "allergy to nuts and/or an allergy or intolerance to egg and/or wheat (gluten)")
    assert build.allergens_listed(t, "eggs", "en") == "milk,gluten,eggs,nuts"


# ---------------------------------------------------------------- B3: brand families
def test_name_key_glues_the_elided_article():
    assert build.name_key("L'Étal du Boucher") == build.name_key("L’Étal du Boucher") == "letal-du-boucher"
    assert build.name_key("D'aucy") == build.name_key("Daucy") == "daucy"
    assert build.name_key("Le Gaulois") == "le-gaulois" and build.name_key("Eco+") == "eco"
    assert build.name_key("Lidl") == "lidl" and build.name_key("Pizza d'Oro") == "pizza-doro"


def _brands():
    brands = {"l-etal-du-boucher": {"key": "l-etal-du-boucher", "name": "L'étal du Boucher"},
              "letal-du-boucher": {"key": "letal-du-boucher", "name": "L’étal Du Boucher"},
              "eco": {"key": "eco", "name": "Eco+"}, "lidl": {"key": "lidl", "name": "Lidl"}}
    families = {k: {"key": k, "name": v["name"]} for k, v in brands.items()}
    in_family = {(k, k) for k in brands}
    products, has_brand = {}, set()
    for i in range(60):
        b = "l-etal-du-boucher" if i < 30 else "letal-du-boucher" if i < 33 else "eco" if i < 45 else "lidl"
        products[str(i)] = {"code": str(i), "name": f"Produit {i}"}
        has_brand.add((str(i), b))
    return brands, families, in_family, has_brand, products


def test_elided_families_merge_on_the_straight_apostrophe_key():
    brands, families, in_family, has_brand, products = _brands()
    merged = build.merge_elided_families(families, in_family, has_brand, brands)
    assert merged == {"letal-du-boucher": "l-etal-du-boucher"}
    assert "letal-du-boucher" not in families and ("letal-du-boucher", "l-etal-du-boucher") in in_family
    assert "letal-du-boucher" in brands   # the brand stays: /api/brand/letal-du-boucher still resolves


def test_notice_brand_fields_find_one_family():
    brands, families, in_family, has_brand, products = _brands()
    build.merge_elided_families(families, in_family, has_brand, brands)
    match = build.brand_matcher(build.brand_index(brands, families, in_family, has_brand, products))
    note = lambda b: {"title": "Steak haché", "product": "", "brand": b, "country": "FR"}
    assert [m[0] for m in match(note("l’étal du boucher"))] == ["l-etal-du-boucher"]
    assert [m[0] for m in match(note("L'Étal du Boucher"))] == ["l-etal-du-boucher"]
    assert [m[0] for m in match(note("eco+"))] == ["eco"]
    assert [m[0] for m in match(note("eco +"))] == ["eco"]
    assert match(note("eco")) == []                       # the common word alone names nothing
    assert [m[0] for m in match(note("eco+ + Lidl"))] == ["eco", "lidl"]


# ---------------------------------------------------------------- the API (example store)
def _data(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def test_api_one_allergen_list(app_module):
    n = {"source": "rappelconso", "reason": "dont les allergenes gluten/oeufs/produits laitiers", "title": "poulet",
         "allergen": "milk,gluten,eggs"}
    assert app_module.notice_allergens(n) == ["milk", "gluten", "eggs"]
    # a French notice whose reason and title say nothing of an allergen stays out, as before
    assert app_module.notice_allergens(dict(n, reason="erreur d'emballage", title="lait de coco")) == []
    # an older store without the field: the French keyword list
    assert app_module.notice_allergens({"source": None, "reason": "allergène lait", "title": ""}) == ["milk"]


def test_api_one_recall_total(client):
    st = _data(client.get("/api/stats"))
    t = st["recall_totals"]
    assert t["nodes"] == st["counts"]["Recall"] and t["counted"] == t["nodes"] - t["lifted"]
    assert sum(c["notices"] for c in st["recall_countries"]) == t["counted"]
    lst = _data(client.get("/api/recalls?limit=1"))
    assert lst["total"] == t["counted"] and lst["listed"] == t["nodes"]
