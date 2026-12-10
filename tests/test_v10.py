"""Store v10 routes on the example store (examples/morbier.rl, built without the v10 layers): the rings of the demo
recall, the what-if transaction rolled back, and the new routes answering cleanly when a layer is absent."""


def data(resp):
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"data", "queries"}
    return body["data"], body["queries"]


def test_rings_of_the_demo_recall(client):
    d, q = data(client.get("/api/recall/17265/rings"))
    rings = {r["ring"]: r for r in d["rings"]}
    assert sorted(rings) == [0, 1, 2, 3] and d["links"] == "strict"
    assert rings[1]["plants_named"] == ["FR-25-155-001"]
    assert rings[0]["counts"]["products"] == 0 and rings[0]["examples"] == []    # the notice lists no barcode of the graph
    assert rings[1]["counts"]["products"] == 142 and len(rings[1]["examples"]) == 20
    assert rings[1]["example_path"]["hops"] == 2 and rings[1]["example_path"]["rels"] == ["AT_PLANT", "MADE_AT"]
    assert rings[2]["counts"]["products"] == 0 and rings[2]["note"]          # no ingredient layer in the example store
    assert rings[3]["counts"]["products"] == 0 and rings[3]["note"]          # no corporate layer either
    assert all(r["cypher"] for r in d["rings"]) and q


def test_rings_as_of_counts_only_what_was_known(client):
    d, _ = data(client.get("/api/recall/17265/rings?as_of=2025-01-29"))
    ring1 = next(r for r in d["rings"] if r["ring"] == 1)
    assert ring1["own_recalls"]["later"] == 0 and ring1["own_recalls"]["before"] == 7   # same figures as /api/recall


def test_whatif_plant_is_rolled_back(client):
    before, _ = data(client.get("/api/stats"))
    d, q = data(client.get("/api/whatif/plant/FR-25-155-001"))
    p = d["proof"]
    assert p["identical"] and p["fictitious_recall_left"] == 0
    assert p["inside_transaction"]["nodes"] == p["before"]["nodes"] + 1
    assert p["inside_transaction"]["relationships"] == p["before"]["relationships"] + 1
    ring1 = next(r for r in d["whatif"]["rings"] if r["ring"] == 1)
    assert ring1["counts"]["products"] == 142                     # every product of the plant
    assert any("CREATE (r:Recall" in x["cypher"] for x in q)
    assert client.get("/api/recall/whatif-FR-25-155-001").status_code == 404
    assert client.get("/api/whatif/plant/XX-0").status_code == 404


def test_new_routes_without_the_layers(client):
    assert client.get("/api/group/fr:000000000").status_code == 404
    assert client.get("/api/ingredient/sesame").status_code == 404
    assert client.get("/api/alert/eu-rasff-0").status_code == 404
    d, _ = data(client.get("/api/plant/FR-25-155-001"))
    assert d["groups"] == [] and d["ingredients"] == []
    d, _ = data(client.get("/api/recall/17265"))
    assert d["ingredients"] == [] and d["groups"] == []


def test_rings_follow_the_scope_of_the_notice(app_module, client, monkeypatch):
    """A notice limited to one oval ("only packs marked FR 25.155.001 CE") leaves the other plants of the same barcode
    out of the rings, in the Cypher as a parameter; a packer code of the same commune (same site) is never left out."""
    notice = {"scope_kind": "oval", "concerned_marks": ["FR-25-155-001"],
              "quote": "seuls les produits avec l'estampille fr 25-155 001 ce sont concernés par ce rappel",
              "url": "https://rappel.conso.gouv.fr/fiche-rappel/17265/interne",
              "other_plants_same_gtin": [
                  {"gtin": "3250392551063", "code": "FR-25-041-001", "name": "COOPERATIVE DES MONTS DE JOUX", "town": "Bannans"},
                  {"gtin": "3250392551063", "code": "EMB-25155", "name": None, "town": None}]}
    monkeypatch.setattr(app_module, "_OVAL_SCOPE", {"17265": notice})
    app_module._cache.clear()
    try:
        d, q = data(client.get("/api/recall/17265/rings"))
        s = d["scope"]
        assert s["kind"] == "oval" and s["concerned_marks"] == ["FR-25-155-001"] and s["quote"] and s["url"]
        assert [x["code"] for x in s["excluded"]] == ["FR-25-041-001"]          # EMB-25155: same site, kept
        assert s["excluded"][0]["name"] and s["excluded"][0]["reached"] is False  # no barcode of it in the example store
        ring1 = next(r for r in d["rings"] if r["ring"] == 1)
        assert ring1["plants_named"] == ["FR-25-155-001"] and ring1["counts"]["products"] == 142
        shown = [x for x in q if "NOT pl.code IN $excluded" in x["cypher"]]
        assert shown and shown[0]["params"]["excluded"] == ["FR-25-041-001"]
        mcp = client.post("/tools/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                              "params": {"name": "recall_rings", "arguments": {"recall_id": "17265"}}})
        assert mcp.json()["result"]["structuredContent"]["scope"]["excluded"][0]["code"] == "FR-25-041-001"
        # a scope that leaves out the very plant the notice reaches: ring 1 starts from nothing, and says why
        monkeypatch.setattr(app_module, "_OVAL_SCOPE", {"17265": dict(notice, concerned_marks=["FR-39-999-001"],
            other_plants_same_gtin=[{"code": "FR-25-155-001", "name": "SA PERRIN VERMOT"}])})
        res = app_module._rings(app_module.Q(), "17265")
        ring1 = next(r for r in res["rings"] if r["ring"] == 1)
        assert res["scope"]["excluded"][0]["reached"] is True and ring1["plants_left_out"] == ["FR-25-155-001"]
        assert ring1["plants_named"] == [] and ring1["counts"]["products"] == 0 and "missing from the graph" in ring1["note"]
        monkeypatch.setattr(app_module, "_OVAL_SCOPE", {})                       # no scope file: no scope
        res = app_module._rings(app_module.Q(), "17265")
        assert res["scope"] is None and next(r for r in res["rings"] if r["ring"] == 1)["counts"]["products"] == 142
        assert not any("$excluded" in c for r in res["rings"] for c in r["cypher"])
    finally:
        app_module._cache.clear()
