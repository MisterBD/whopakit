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


def test_cereulide_is_a_toxin_not_the_germ():
    # sixth review: the notices speak of a content of cereulide, not of the bacterium (21198, 21125, 21060)
    for text in ("autre risque | par application du principe de précaution, nous procédons au rappel de lots de laits "
                 "infantiles dont la teneur en céréulide pourrait amener à un dépassement du seuil d'exposition.",
                 "autre risque | en raison de l'abaissement par les autorités du seuil autorisé de céréulide",
                 "cereulide in infant formula (findings: cereulide - natural toxins (other))",
                 "presence of cereulide (toxin) in the products listed above. cereulide is a toxin produced by some "
                 "strains of bacillus cereus.",
                 "toksin bacilus cereusa u hrani za dojenčad",
                 "potencjalną obecność cereulidyny, substancji wytwarzanej przez mikroorganizm bacillus cereus",
                 "in een van de grondstoffen is cereulide aangetroffen. deze stof wordt door de bacterie bacillus "
                 "cereus geproduceerd."):
        assert hz(text) == ("chemical", ""), text
    # Bacillus cereus named as found keeps the notice microbiological, with that germ
    assert hz("bacillus cereus | présence de bacillus cereus au dessus du seuil d'alerte") == \
        ("microbiological", "bacillus_cereus")
    assert hz("bacillus cereus | suspicion de présence de toxine de bacillus cereus") == \
        ("microbiological", "bacillus_cereus")   # the risk field names the germ
    assert hz("enterotoxin producing bacillus cereus (6300 - 7100 cfu/g) in cocoa powder") == \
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
    rows = [{"id": "x-1", "country": "ES", "hazard": "microbiological", "pathogen": "bacillus_cereus",
             "reason": "posible presencia de cereulida en fórmula infantil"},
            {"id": "x-2", "country": "DE", "hazard": "microbiological", "pathogen": "mould",
             "reason": "erhöhte gehalte an ochratoxin a (ota, schimmelpilzgift)"},
            {"id": "x-3", "country": "DE", "hazard": "allergen", "allergen": "milk",
             "reason": "contamination with aflatoxin and undeclared allergens (milk)"},
            {"id": "x-4", "country": "BE", "hazard": "microbiological", "pathogen": "salmonella",
             "reason": "salmonella and too high count of e. coli in mussels"}]
    (tmp_path / "x-test.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    got = {r["id"]: (r["hazard"], r["pathogen"], r["pathogens"]) for r in build.eu_records(str(tmp_path))[0]}
    assert got["x-1"] == ("chemical", "", "")  # cereulide is the toxin, not the germ (sixth review)
    assert got["x-2"] == ("chemical", "", "")
    assert got["x-3"] == ("allergen", "", "")  # the allergen the collector saw is in the text too
    assert got["x-4"] == ("microbiological", "salmonella", "salmonella,e_coli")


# fifth review (19/12/2026): histamine and the plant toxins are named agents too, a "microbiologique" reason does not
# outweigh a toxin named in the risk field, and a histamine poisoning "like an allergy" is no allergen


def test_histamine_is_chemical_whatever_category_it_was_filed_under():
    for text in ("autres contaminants biologiques | contamination à l'histamine",
                 "toxines endogènes : histamine | un contrôle microbiologique a mis en évidence la présence d'histamine",
                 "substances allergisantes non déclarées | présence d'histamine",
                 "toxines endogènes : histamine | présence d'histamine, risque d'allergie aiguë",
                 "histamine in frozen tuna (findings: histamine - biological contaminants)",
                 "increased content of biogenic amines in dried fish", "scombroid syndrome / suspected tuna",
                 "presenza di istamina in sardine salate"):
        assert hz(text) == ("chemical", ""), text
    # a germ named beside it keeps the notice microbiological, with that germ
    assert hz("salmonella spp (agent responsable de la salmonellose)|toxines endogènes : histamine | présence "
              "d'histamine") == ("microbiological", "salmonella")


def test_a_plant_toxin_is_chemical():
    for text in ("autres contaminants biologiques | teneur en alcaloïdes du datura supérieure au seuil réglementaire",
                 "autres contaminants biologiques|autre risque|risque microbiologique | teneur en alcaloïdes du datura",
                 "autres contaminants biologiques | teneur en alcaloïdes tropaniques dépasse la limite",
                 "datura (alcaloïdes tropaniques) | risque de présence d'un corps étranger végétal (datura)",
                 "autre risque | taux d'acide cyanhydrique supérieur à la réglementation",
                 "high level of hydrogen cyanide in cassava flour (findings: cyanide - biological contaminants)",
                 "pyrrolizidine alkoids in oregano", "high morphine content in poppy seeds",
                 "erucic acid in mustard oil", "grayanotoxin in honey", "high amount of lectins in kidney beans",
                 "motivul rechemarii: nivelul de alcaloizi pirolizidinici este peste limita admisa"):
        assert hz(text) == ("chemical", ""), text
    # "saldatura" (a weld) holds the letters of datura; an anthocyanidin is no cyanide
    assert hz("difetto saldatura del coperchio")[0] != "chemical"
    assert not __import__("re").search(build.NAMED_TOXIN, "anthocyanidin extract")


def test_a_toxin_in_the_risk_field_outweighs_a_microbiological_reason():
    # notice 446: DSP toxins named in the risk field, "(microbiologique)" at the end of the reason
    assert hz("biotoxines marines dsp (toxines diarrhéiques)|défaut de fabrication, défaut d'étanchéité (ex: micro "
              "fuites, thermoscellage défectueux) ou anomalies de conditionnement | risque sanitaire, lié au manque de "
              "test de stabilité. (microbiologique)") == ("chemical", "")


def test_an_undeclared_allergen_beside_a_toxin_stays_an_allergen():
    assert build.classify_hazard("substances allergisantes non déclarées|autres contaminants chimiques | détection "
                                 "d'alcaloïdes opioïdes au-delà de la teneur maximale autorisée. suspicion de traces "
                                 "d'allergène moutarde non étiquetées") == ("allergen", "", "mustard")


def test_histamine_like_an_allergy_is_no_allergen_for_a_collector(tmp_path):
    import json
    rows = [{"id": "y-1", "country": "IE", "hazard": "allergen", "allergen": "milk",
             "reason": "raw milk cheese is being recalled due to elevated levels of histamine. in some people, elevated "
                       "levels of histamine can cause symptoms which are similar to those of an allergic reaction"},
            {"id": "y-2", "country": "CZ", "hazard": "allergen", "allergen": "fish",
             "reason": "histamin. ve výrobku byl překročen limit pro obsah histaminu. histamin u ryb vzniká jako "
                       "důsledek mikrobiální kontaminace"},
            {"id": "y-3", "country": "EU", "hazard": "allergen", "allergen": "mustard",
             "reason": "opioid alkaloids and mustard allergens in burger buns"},
            {"id": "y-4", "country": "EU", "hazard": "microbiological",
             "reason": "high content of hydrocyanic acid in apricot kernels (findings: cyanide - biological contaminants)"}]
    (tmp_path / "y-test.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    got = {r["id"]: (r["hazard"], r["allergen"]) for r in build.eu_records(str(tmp_path))[0]}
    assert got["y-1"] == ("chemical", "")
    assert got["y-2"] == ("chemical", "")
    assert got["y-3"] == ("allergen", "mustard")
    assert got["y-4"] == ("chemical", "")


def test_arachidonic_acid_is_no_peanut():
    assert build.allergens_in("présence potentielle de céréulide provenant d'une huile riche en acide arachidonique") == ""
    assert build.allergens_in("traces d'arachide non déclarées") == "peanuts"


def test_a_cold_chain_break_abroad_is_microbiological(tmp_path):
    import json
    rows = [{"id": "z-1", "country": "DE", "hazard": "chemical",
             "reason": "Aufgrund einer möglichen Kühlkettenunterbrechung kann eine Gesundheitsgefahr nicht ausgeschlossen werden."},
            {"id": "z-2", "country": "BE", "hazard": "chemical",
             "reason": "Rupture de la chaine de froid qui nuit à la durée de conservation et à la sécurité du produit"},
            {"id": "z-3", "country": "BE", "hazard": "other", "reason": "Interruption de la chaîne du froid qui nuit à la durée de conservation"},
            {"id": "z-4", "country": "EU", "hazard": "other", "reason": "Poor temperature control in frozen tuna"},
            # the collector's class stands when the text supports it, or when a toxin is named
            {"id": "z-5", "country": "EU", "hazard": "labelling", "reason": "rotura de la cadena de frío y etiquetado defectuoso"},
            {"id": "z-6", "country": "EU", "hazard": "chemical", "reason": "pesticide residues and broken cold chain in peppers"},
            {"id": "z-7", "country": "CZ", "hazard": "other", "reason": "histamin. porušení chladícího řetězce, cold chain"}]
    (tmp_path / "z-test.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    got = {r["id"]: (r["hazard"], r["pathogen"]) for r in build.eu_records(str(tmp_path))[0]}
    for i in ("z-1", "z-2", "z-3", "z-4"):
        assert got[i] == ("microbiological", ""), i
    assert got["z-5"][0] == "labelling"
    assert got["z-6"][0] == "chemical"
    assert got["z-7"][0] == "chemical"
