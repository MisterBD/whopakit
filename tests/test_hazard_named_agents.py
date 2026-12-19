"""Hazard class of a named agent (fourth review, 19/12/2026): toxins, cereulide, conservation faults, several germs."""
import build


def hz(text):
    return build.classify_hazard(text)[:2]


def test_a_mycotoxin_is_chemical_even_filed_under_biological():
    assert hz("autres contaminants biologiques | une analyse de contrôle a révélé la présence d'ochratoxine a "
              "à un niveau supérieur à la limite réglementaire.") == ("chemical", "")
    assert hz("autres contaminants biologiques | présence d'alcaloïdes d'ergot supérieurs à la limite") == ("chemical", "")
    for text in ("taux de patuline supérieur à la norme", "fumonisins in corn flour", "presenza di aflatossine",
                 "erhöhte gehalte des schimmelpilzgiftes ochratoxin a", "quantità di deossinivalenolo troppo elevata",
                 "dépassement des valeurs indicatives pour la mycotoxine alternaria (une moisissure)"):
        assert hz(text) == ("chemical", ""), text


def test_a_marine_biotoxin_is_chemical():
    assert hz("autres contaminants biologiques|biotoxines marines asp (toxines amnésiantes) | contient des toxines "
              "amnésiantes") == ("chemical", "")
    for text in ("présence de toxines lipophiles", "domoic acid in scallops", "azaspiracid toxins in oysters",
                 "ciguatera poisoning after eating red snapper"):
        assert hz(text) == ("chemical", ""), text


def test_a_toxin_beside_a_named_germ_stays_microbiological():
    assert hz("salmonella and ochratoxin a in pistachio nuts") == ("microbiological", "salmonella")


def test_cereulide_is_bacillus_cereus():
    assert hz("autre risque | laits infantiles dont la teneur en céréulide pourrait amener à un dépassement du seuil "
              "d'exposition") == ("microbiological", "bacillus_cereus")
    assert hz("cereulide in infant formula (findings: cereulide - natural toxins (other))") == \
        ("microbiological", "bacillus_cereus")
    # a lactic bacterium is not Bacillus cereus
    assert build.pathogens_in("limosilactobacillus fermentum and listeria") == "listeria"


def test_a_conservation_fault_is_microbiological_without_a_germ():
    cat = "défaut de fabrication, défaut d'étanchéité (ex: micro fuites, thermoscellage défectueux) ou anomalies de conditionnement"
    for reason in ("risque de lait caillé", "rupture potentielle de la chaine du froid",
                   "faible taux de sel pouvant entrainer une mauvaise conservation",
                   "suite à un défaut de conservation détecté dans l'élaboration de la recette",
                   "observation d'un gonflement des barquettes", "absence de garantie du process d'appertisation",
                   "une fermentation indésirable peut se produire dans certaines bouteilles"):
        assert hz(cat + " | " + reason) == ("microbiological", ""), reason
    assert hz("autre risque | rupture de la chaine du froid lors du transport") == ("microbiological", "")


def test_what_is_not_a_conservation_fault_keeps_its_class():
    # a bottle that may burst is an injury; a life jacket that inflates too slowly is no food pack
    assert hz("blessures | refermentation excessive en bouteille pouvant entraîner une surpression")[0] == "physical"
    assert hz("arrêt respiratoire | risque potentiel de gonflement ralenti du gilet")[0] == "physical"
    assert hz("autre risque | problème possible d'étanchéité du contenant")[0] == "physical"
    assert hz("dépassement de seuils de sécurité | défaut d'emballage pouvant entrainer la migration de contaminants")[0] \
        == "chemical"
    assert hz("modifications organoleptiques|autre risque | ddm dépassée")[0] == "labelling"


def test_every_named_germ_is_kept():
    assert build.pathogens_in("listeria monocytogenes|salmonella spp | présence de listéria et de salmonelle") == \
        "listeria,salmonella"
    assert build.pathogens_in("escherichia coli shiga toxinogène (stec)|listeria monocytogenes") == "listeria,e_coli"
    assert hz("escherichia coli shiga toxinogène (stec)|listeria monocytogenes | rappel de précaution") == \
        ("microbiological", "listeria")


def test_a_named_toxin_decides_over_the_collector_class(tmp_path):
    import json
    rows = [{"id": "x-1", "country": "ES", "hazard": "labelling", "reason": "posible presencia de cereulida en fórmula infantil"},
            {"id": "x-2", "country": "DE", "hazard": "microbiological", "pathogen": "mould",
             "reason": "erhöhte gehalte an ochratoxin a (ota, schimmelpilzgift)"},
            {"id": "x-3", "country": "DE", "hazard": "allergen", "allergen": "milk",
             "reason": "contamination with aflatoxin and undeclared allergens (milk)"},
            {"id": "x-4", "country": "BE", "hazard": "microbiological", "pathogen": "salmonella",
             "reason": "salmonella and too high count of e. coli in mussels"}]
    (tmp_path / "x-test.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    got = {r["id"]: (r["hazard"], r["pathogen"], r["pathogens"]) for r in build.eu_records(str(tmp_path))[0]}
    assert got["x-1"] == ("microbiological", "bacillus_cereus", "bacillus_cereus")
    assert got["x-2"] == ("chemical", "", "")
    assert got["x-3"] == ("allergen", "", "")  # the allergen the collector saw is in the text too
    assert got["x-4"] == ("microbiological", "salmonella", "salmonella,e_coli")
