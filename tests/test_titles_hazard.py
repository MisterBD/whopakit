"""Title of a RappelConso notice and the labelling class (third review, 18/12/2026)."""
import build


def test_title_comes_from_the_label_not_a_placeholder():
    assert build.rc_title("fromapac", "morbier aop lait cru", "nc") == "fromapac morbier aop lait cru"
    assert build.rc_title("jean brient", "saucisson à l'ail", "néant") == "jean brient saucisson à l'ail"
    assert build.rc_title("eco+", "bloc de jambon cuit vpf", "350g") == "eco+ bloc de jambon cuit vpf"
    assert build.rc_title("eco+", "epaule cuite standard 8 tranches vpf", "8 tranches") == \
        "eco+ epaule cuite standard 8 tranches vpf"
    assert build.rc_title("eco+", "dés de jambon vpf", "sous atmosphère modifiée") == "eco+ dés de jambon vpf"


def test_reference_completes_the_name():
    assert build.rc_title("petit prix", "morbier aop", "morbier aop lait cru 180g") == "petit prix morbier aop (lait cru 180g)"
    assert build.rc_title("haldy", "chaussons au jambon", "vendus au rayon traditionnel") == \
        "haldy chaussons au jambon (vendus au rayon traditionnel)"
    # the reference that only repeats the label, a date or a barcode adds nothing
    assert build.rc_title("si bio", "nectar abricot bio 75 cl", "nectar abricot bio 75 cl") == "si bio nectar abricot bio 75 cl"
    assert build.rc_title("valpibio", "grand bio", "ddm entre 24-06-2021 et 26-10-2021") == "valpibio grand bio"


def test_poor_label_takes_the_first_reference_that_names_a_product():
    assert build.rc_title("thiriet", "500ml 1902", "cerise noire¤framboise") == "thiriet cerise noire (framboise)"


def test_brand_kept_in_front_once():
    assert build.rc_title("volandrie", "haché de dinde 350g \u2013 volandrie", "") == "volandrie haché de dinde 350g"
    assert build.rc_title("netto", "netto sundae 4x150ml caramel", "") == "netto sundae 4x150ml caramel"


def test_a_lot_date_is_not_a_labelling_issue():
    text = ("modifications organoleptiques | avis de rappel : sibio rappelle le nectar d'abricot bio (lot fb6808x, "
            "ddm 08/01/2029) pour un défaut de pasteurisation entraînant une fermentation.")
    assert build.classify_hazard(text)[0] == "microbiological"
    assert build.classify_hazard("qualité | poulet label rouge (lot 1, dlc 12/12/2026)")[0] == "other"


def test_a_wrong_or_missing_date_stays_labelling():
    for text in ("autre risque | erreur de dlc", "anomalie | lot et ddm non présents sur le produit",
                 "date limite de consommation (dlc) erronée", "autre risque | dlc dépassée au moment de la livraison",
                 "incorrect use by date (ubd) on a chicken salad", "op de verpakking ontbreekt de houdbaarheidsdatum"):
        assert build.classify_hazard(text)[0] == "labelling", text
