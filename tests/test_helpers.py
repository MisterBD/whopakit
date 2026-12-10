"""Pure helpers: health mark parsing, brand families, allergens in a notice, barcodes, our score, the MCP protocol."""
import pytest

import additives
import build


@pytest.mark.parametrize("raw, expected", [
    ("FR 25.155.001 CE", [("FR-25-155-001", "FR", "approved")]),
    ("fr 35.078.009 ce", [("FR-35-078-009", "FR", "approved")]),
    ("fr93-006-001ce", [("FR-93-006-001", "FR", "approved")]),
    ("FR 2A.004.001 CE", [("FR-2A-004-001", "FR", "approved")]),
    ("EMB 29039A", [("EMB-29039A", "FR", "packager")]),
    ("DE BY 12345 EG", [("DE-BY-12345", "DE", "approved"), ("DE-BY12345", "DE", "approved")]),  # both spellings OFF uses
    ("IT 1234 L CE", [("IT-1234-L", "IT", "approved"), ("IT-1234L", "IT", "approved")]),
    ("", []),
    ("organic EU agriculture", []),
])
def test_normalize_plant_code(raw, expected):
    assert build.normalize_plant_code(raw) == expected


def test_slug_and_brand_families():
    assert build.slug("Système U") == "systeme-u"
    assert build.family_of("milbona") == "lidl"            # a Lidl own label
    assert build.family_of("carrefour-bio") == "carrefour"
    assert build.family_of("lidl-deluxe") == "lidl"
    assert build.family_of("jean-perrin") == "jean-perrin"  # not a retailer: its own family


def test_eu14_from_open_food_facts_tags():
    assert build.eu14("en:milk,en:gluten,en:unknown") == ["milk", "gluten"]
    assert build.eu14("") == []


def test_allergens_in_notice(app_module):
    f = app_module.allergens_in_notice
    assert f("Présence d'allergène non déclaré : lait", "") == ["milk"]
    assert f("Allergène non mentionné: fruits à coque (noisette)", "") == ["nuts"]
    assert f("Listeria monocytogenes", "lait cru") == []                 # no allergen wording: nothing
    assert "nuts" not in f("Allergène non déclaré : noix de Saint-Jacques", "")   # a scallop, not a tree nut


def test_gtin_variants(app_module):
    v = set(app_module._gtin_variants("20068073"))
    assert {"20068073", "0000020068073"} <= v
    assert set(app_module._gtin_variants("03760074963249")) >= {"03760074963249", "3760074963249"}


def test_clean_removes_long_dashes(app_module):
    em, en = chr(0x2014), chr(0x2013)
    assert app_module._clean({"t": [f"a {em} b", f"c {en} d"]}) == {"t": ["a - b", "c - d"]}


def test_letter_bands(app_module):
    assert [app_module._letter(s) for s in (95, 80, 60, 42, 20, 0, None)] == ["A", "A", "B", "C", "D", "E", None]


def test_our_score():
    # Nutri-Score D (25), NOVA 4 (0), ingredient list with no additive of concern (100): (0.5*25 + 0.3*100 + 0.2*0) = 42.5
    s = additives.score_parts("d", 4, ["none known"], True)
    assert s["parts"] == {"nutrition": 25, "additives": 100, "processing": 0}
    assert s["score"] == 42 and s["band"] == "average"
    # additives unknown (no ingredient list) are left out, not counted as zero: weights renormalised
    s = additives.score_parts("a", 1, [], False)
    assert s["parts"]["additives"] is None and s["score"] == 100
    # one part only: no score
    assert additives.score_parts("b", None, [], False)["score"] is None
    # penalties add up, floor at 0
    assert additives.score_parts("a", 1, ["high", "high", "moderate"], True)["parts"]["additives"] == 0


def test_canonical_additive_code():
    assert additives.canonical_code("en:e250") == "E250"
    assert additives.canonical_code("E 322i") == "E322i"


def test_mcp_protocol_without_store():
    import mcp_tools
    init = mcp_tools._rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    assert init["result"]["serverInfo"]["name"] == "whopakit-food-tools"
    assert mcp_tools._rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    names = [t["name"] for t in mcp_tools._rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
    assert names == ["check_barcode", "recall_sister_products", "plant_profile", "why_on_list", "search", "list_recalls",
                     "recall_cascade_backtest", "allergen_backtest", "recall_rings", "ingredient_exposure"]
    assert mcp_tools._rpc({"jsonrpc": "2.0", "id": 3, "method": "nope"})["error"]["code"] == -32601
    assert mcp_tools._rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "drop_all"}})["error"]["code"] == -32602
