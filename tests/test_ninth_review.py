"""Ninth review (19/12/2026).

- An elided article is compared glued ("L'Étal" = "L’Étal" = "letal") only when both texts write it with its
  apostrophe, or when the data corroborates the pair: a product carrying both names, a plant making products of both,
  one owner group. "Loiseau" (Fromagerie Loiseau, notice 23567) is a family name: it names no family "L'oiseau".
"""
import build


def test_elided_written_needs_the_apostrophe():
    for t in ("L'Oiseau", "L’étal du boucher", "Grillon D’or", "Terre d¿Italia", "LAITERIE BIO D’ ARIÈGE",
              "dell'Orto", "cote d'or"):
        assert build.elided_written(t), t
    for t in ("loiseau", "Daucy", "Sainsbury's", "¿Qué?", "aujourd hui", "Ditalia"):
        assert not build.elided_written(t), t


def test_plain_keeps_the_apostrophe_as_a_separator():
    assert build.plain("L’étal") == build.plain("L'étal") == "l-etal"
    assert build.slug("L’étal") == "letal" and build.plain("Letal") == "letal"
    assert build.plain("Terre d¿Italia") == "terre-d-italia"


def _two(loiseau_texts=("Loiseau",), shared_product=False, shared_plant=False):
    """Auchan's L'oiseau (30 products) and a family Loiseau (2 products)."""
    brands = {"l-oiseau": {"key": "l-oiseau", "name": "L'oiseau", "texts": ["L'oiseau"]},
              "loiseau": {"key": "loiseau", "name": loiseau_texts[0], "texts": list(loiseau_texts)},
              "auchan": {"key": "auchan", "name": "Auchan"}}
    families = {k: {"key": k, "name": v["name"]} for k, v in brands.items()}
    in_family = {(k, k) for k in brands}
    products, has_brand, made_at = {}, set(), set()
    for i in range(40):
        b = "l-oiseau" if i < 30 else "loiseau" if i < 32 else "auchan"
        products[str(i)] = {"code": str(i), "name": f"Produit {i}"}
        has_brand.add((str(i), b))
        made_at.add((str(i), f"FR-00-000-{i:03d}"))
    if shared_product:
        has_brand.add(("30", "l-oiseau"))
    if shared_plant:
        made_at.add(("30", "FR-00-000-000"))
    return brands, families, in_family, has_brand, products, made_at


def test_a_name_without_apostrophe_is_not_merged_with_the_elided_one():
    brands, families, in_family, has_brand, products, made_at = _two()
    assert build.merge_elided_families(families, in_family, has_brand, brands, made_at) == {}
    assert "loiseau" in families and "l-oiseau" in families


def test_both_written_with_the_apostrophe_merge():
    brands, families, in_family, has_brand, products, made_at = _two(loiseau_texts=("L’oiseau",))
    why = {}
    assert build.merge_elided_families(families, in_family, has_brand, brands, made_at, why=why) == {
        "loiseau": "l-oiseau"}
    assert why == {"loiseau": "apostrophe"}


def test_a_corroboration_merges_without_the_apostrophe():
    for kw, reason in (({"shared_product": True}, "barcode"), ({"shared_plant": True}, "plant")):
        brands, families, in_family, has_brand, products, made_at = _two(**kw)
        why = {}
        assert build.merge_elided_families(families, in_family, has_brand, brands, made_at, why=why) == {
            "loiseau": "l-oiseau"}
        assert why == {"loiseau": reason}
    brands, families, in_family, has_brand, products, made_at = _two()
    why = {}
    groups = {"loiseau": {"fr:auchan"}, "l-oiseau": {"fr:auchan"}}
    assert build.merge_elided_families(families, in_family, has_brand, brands, made_at, groups, why) == {
        "loiseau": "l-oiseau"}
    assert why == {"loiseau": "group"}


def _auchan_only():
    """L'oiseau of Auchan, and no family Loiseau at all (the case of notice 23567)."""
    brands, families, in_family, has_brand, products, made_at = _two()
    for k in ("loiseau",):
        del brands[k], families[k]
    in_family = {(b, f) for b, f in in_family if b != "loiseau"}
    has_brand = {(c, b) for c, b in has_brand if b != "loiseau"}
    return brands, families, in_family, has_brand, products, made_at


def test_notice_loiseau_names_no_family_l_oiseau():
    brands, families, in_family, has_brand, products, made_at = _auchan_only()
    idx = build.brand_index(brands, families, in_family, has_brand, products, made_at=made_at)
    match = build.brand_matcher(idx)
    note = lambda b, title="truffé briard": {"title": title, "product": "", "brand": b, "country": "FR"}
    assert match(note("loiseau")) == []                       # Fromagerie Loiseau: a family name
    assert [m[0] for m in match(note("L'oiseau"))] == ["l-oiseau"]
    assert [m[0] for m in match(note("l’oiseau"))] == ["l-oiseau"]
    # the notice's own barcode in a product of L'oiseau corroborates the name
    assert [m[0] for m in match(note("loiseau"), prods={"0"})] == ["l-oiseau"]
    assert [m[0] for m in match(note("loiseau"), plants={"FR-00-000-001"})] == ["l-oiseau"]
    assert match(note("loiseau"), prods={"35"}) == []          # a barcode of another family corroborates nothing


def test_title_loiseau_names_no_family_l_oiseau():
    brands, families, in_family, has_brand, products, made_at = _auchan_only()
    match = build.brand_matcher(build.brand_index(brands, families, in_family, has_brand, products, made_at=made_at))
    note = lambda t: {"title": t, "product": "", "brand": "", "country": "BE"}
    assert match(note("LOISEAU Truffé briard")) == []
    assert [m[0] for m in match(note("L’OISEAU Pois chiches"))] == ["l-oiseau"]
