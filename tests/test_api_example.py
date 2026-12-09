"""The API on the small example store (examples/morbier.rl): the demo case end to end, every number checked.

Recall 17265 (Morbier, 29 January 2025) printed the health mark FR 25.155.001 CE. The graph follows it to the plant
and back out to the 142 other products made there. Same numbers as scripts/verify.py and as the live app.
"""


def data(resp):
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"data", "queries"}
    return body["data"], body["queries"]


def test_stats(client):
    d, q = data(client.get("/api/stats"))
    assert d["counts"]["Product"] == 142 and d["counts"]["Recall"] == 35 and d["counts"]["Plant"] == 1
    assert q and all("cypher" in x for x in q)          # every answer carries the Cypher that produced it


def test_recall_sister_products(client):
    d, q = data(client.get("/api/recall/17265"))
    assert d["recall"]["health_mark"].lower() == "fr 25.155.001 ce"
    assert [p["code"] for p in d["plants"]] == ["FR-25-155-001"]
    assert d["plants"][0]["town"] == "Cleron"            # official name and town, from data/plants_fr.json
    assert d["sibling_totals"] == {"total": 142, "with_own": 15, "before": 7, "later": 8, "to_check": 127}
    assert {s["status"] for s in d["siblings"]} == {"before", "later", "check"}
    assert any("AT_PLANT" in x["cypher"] and "MADE_AT" in x["cypher"] for x in q)


def test_recall_as_of_and_country(client):
    d, _ = data(client.get("/api/recall/17265?asof=2025-01-29"))
    assert d["sibling_totals"]["later"] == 0 and d["sibling_totals"]["with_own"] == 7   # only what was known that day
    d, _ = data(client.get("/api/recall/17265?country=Germany"))
    assert d["sibling_totals"]["total"] == 3


def test_why_this_product(client):
    d, _ = data(client.get("/api/why/17265/3760074963249"))
    assert d["path"]["plant"] == "FR-25-155-001"
    assert [(n["id"], n["days_after"], n["when"]) for n in d["own_notices"]] == [("17473", 21, "later"), ("17495", 22, "later")]


def test_product_page(client):
    d, _ = data(client.get("/api/product/3760074963249"))
    assert d["in_graph"] is True
    assert sorted(r["id"] for r in d["own_recalls"]) == ["17473", "17495"]
    assert d["sister_total"] == 141
    assert d["product"]["our_score"]["score"] == 42 and d["product"]["our_score"]["letter"] == "C"
    assert [a["code"] for a in d["product"]["additives"]] == ["E153"]


def test_product_rejects_non_barcode(client):
    r = client.get("/api/product/12")
    assert r.status_code == 400 and r.headers["cache-control"] == "no-store"


def test_plant_page(client):
    d, _ = data(client.get("/api/plant/FR-25-155-001"))
    assert d["plant"]["products"] == 142 and d["plant"]["recalls"] == 34
    assert d["plant"]["name"] and d["plant"]["town"] == "Cleron"
    assert d["scores"]["products"] == 142


def test_european_notices_and_link_types(client):
    # 29 French notices, and 6 from other European authorities: 5 print the plant's oval mark, 1 lists a barcode
    d, q = data(client.get("/api/recalls", params={"limit": 50}))
    assert d["total"] == 35
    assert {x["code"]: x["n"] for x in d["by_country"]} == {"FR": 29, "CH": 1, "ES": 1, "IS": 1, "IT": 1, "NO": 1, "SI": 1}
    assert any("ISSUED_IN" in x["cypher"] or "country" in x["cypher"] for x in q)
    d, _ = data(client.get("/api/recalls", params={"country": "IT"}))
    assert [(r["country"], r["link"]) for r in d["recalls"]] == [("IT", "health_mark")]
    assert d["recalls"][0]["title_en"]                  # English title next to the original one


def test_brand_page_and_recall_record(client):
    d, _ = data(client.get("/api/brand/lidl"))
    assert d["family"]["name"] == "Lidl"
    assert d["record"]["recalls"] == 2 and d["record"]["by_barcode"] == 2
    assert d["record"]["grade"] == "small"             # a one-plant example has no peers to compare with


def test_search_by_health_mark_and_name(client):
    d, _ = data(client.get("/api/search", params={"q": "FR 25.155"}))
    assert [p["plant"] for p in d["plants"]] == ["FR-25-155-001"]
    d, _ = data(client.get("/api/search", params={"q": "morbier"}))
    assert d["products"] and all(p["plant"] == "FR-25-155-001" for p in d["products"])


def test_assortment_for_quality_teams(client):
    body = {"barcodes": ["3250392551063", "3760074963249", "20068073", "123456789012"], "recall_id": "17265"}
    d, _ = data(client.post("/api/assortment", json=body))
    assert d["counts"] == {"recalled": 2, "same_plant": 1, "unknown": 1}
    assert [(i["barcode"], i["action"]) for i in d["items"]] == [
        ("3250392551063", "recalled"), ("3760074963249", "recalled"), ("20068073", "same_plant"), ("123456789012", "unknown")]


def test_unknown_recall_is_404_and_not_cached(client):
    r = client.get("/api/recall/does-not-exist")
    assert r.status_code == 404 and r.headers["cache-control"] == "no-store"


def test_mcp_food_tools_over_http(client):
    r = client.post("/tools/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                        "params": {"name": "check_barcode", "arguments": {"barcode": "3760074963249"}}})
    out = r.json()["result"]["structuredContent"]
    assert out["recalled"] is True and out["plants"][0]["code"] == "FR-25-155-001" and out["sister_products_total"] == 141
    r = client.post("/tools/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                        "params": {"name": "recall_sister_products", "arguments": {"recall_id": "17265"}}})
    assert r.json()["result"]["structuredContent"]["totals"]["to_check"] == 127
    assert client.get("/tools/mcp").status_code == 405


def test_home_and_pwa(client):
    assert client.get("/").status_code == 200
    assert client.get("/static/sw.js").headers["service-worker-allowed"] == "/"
    assert client.get("/static/assets/manifest.json").json()["name"] == "Whopakit"
