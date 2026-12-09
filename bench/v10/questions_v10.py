"""Sealed benchmark v10: 39 questions, each with ONE checkable answer computed from the Whopakit Relate graph (store v10).

The 25 questions of the v9 benchmark (Q01 to Q25, same wording) plus 14 on what store v10 adds (V01 to V14): corporate
groups (OWNED_BY, OPERATED_BY, PART_OF), ingredients (HAS_INGREDIENT, CONCERNS_INGREDIENT, IS_A), the rings around a
recall (/api/recall/<id>/rings), the scope of the oval health mark, and European recalls.

  .venv/bin/python questions_v10.py --local PATH.rl [--write]

computes every answer on a local copy of the store, opened read-only, with the Cypher stored next to each question.
--write saves questions.json (what the answering agents see: no answer, no Cypher) and ground_truth.json (answers,
Cypher, sha256 of the store, UTC date). The two files are sealed by SEAL.md and a git commit before any pass.

Cypher changes against v9, wording unchanged:
  Q01 Q02 Q03 Q04 Q17 Q18 Q21 Q23  the question says "RappelConso": since store v9 the graph also holds recalls from 20
  other European authorities, so the Cypher now keeps r.source = 'rappelconso' (on v9 it did not need to). Only Q23
  moves because of it (34 notices of any authority, 29 RappelConso).
  Q20  same Cypher, answer grows from 3 to 104 barcodes: the allergen data was fixed in store v9 (the audit of the
  v9 benchmark found the v7 export had empty allergens for products whose live record lists milk).
"""
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RC = "rappelconso"

# Sister products of a recall, as in the app: products MADE_AT a plant the notice names (AT_PLANT), minus the
# product(s) the notice itself recalls.
_SIS = ("MATCH (r:Recall {id: $rid})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(o:Product) "
        "WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(o) } ")

# Rings of recall 4157, as /api/recall/<id>/rings computes them (strict links), each ring leaving out the inner ones.
_R0 = "MATCH (:Recall {id: $rid})-[:RECALLS]->(p0:Product) WITH collect(DISTINCT p0.code) AS r0 "
_R1 = ("MATCH (:Recall {id: $rid})-[:AT_PLANT|RECALLS]->(x)-[:MADE_AT*0..1]->(:Plant)<-[:MADE_AT]-(o:Product) "
       "WITH r0, collect(DISTINCT o.code) AS r1 ")
_R2 = ("MATCH (i:Ingredient)<-[:IS_A*0..4]-(:Ingredient)<-[:HAS_INGREDIENT]-(p2:Product) WHERE i.id IN $ings "
       "WITH r0, r1, collect(DISTINCT p2.code) AS r2 ")
# The corporate group behind the plant a notice names: operator (OPERATED_BY), then PART_OF up to the top company,
# register links only (kind = 'register', no name match).
_GROUP_OF_PLANT = ("MATCH (:Recall {id: $rid})-[:AT_PLANT]->(:Plant)-[o:OPERATED_BY]->(:Company)-[ps:PART_OF*0..8]->(g:Company) "
                   "WHERE o.kind = 'register' AND all(x IN ps WHERE x.kind = 'register') "
                   "AND NOT EXISTS { MATCH (g)-[y:PART_OF]->() WHERE y.kind = 'register' } ")
_CHILI = ["en:chili-pepper", "en:cayenne-pepper"]

QUESTIONS = [
    # ================================================================ v9 questions (wording unchanged)
    {"id": "Q01", "persona": "shopper", "kind": "barcode recall status (recalled)", "type": "yesno", "layer": "v9",
     "question": "I have a Morbier cheese with barcode 3760074963249. Has this exact product (this barcode) been the "
                 "subject of an official French product recall notice (RappelConso)?",
     "cypher": "MATCH (p:Product {code: '3760074963249'}) "
               "RETURN EXISTS { MATCH (r:Recall)-[:RECALLS]->(p) WHERE r.source = $src } AS answer LIMIT 1",
     "params": {"src": RC}},
    {"id": "Q02", "persona": "shopper", "kind": "recall notices of a barcode", "type": "list_id", "layer": "v9",
     "question": "Which RappelConso recall notice numbers cover the Morbier cheese with barcode 3760074963249? "
                 "List every notice number.",
     "cypher": "MATCH (r:Recall)-[:RECALLS]->(:Product {code: '3760074963249'}) WHERE r.source = $src "
               "RETURN DISTINCT r.id AS answer LIMIT 100",
     "params": {"src": RC}},
    {"id": "Q03", "persona": "shopper", "kind": "barcode recall status (clean)", "type": "yesno", "layer": "v9",
     "question": "Is there an official French recall notice (RappelConso) for Lidl's cheese 'Mont du Massif Jurassien', "
                 "barcode 4056489515876?",
     "cypher": "MATCH (p:Product {code: '4056489515876'}) "
               "RETURN EXISTS { MATCH (r:Recall)-[:RECALLS]->(p) WHERE r.source = $src } AS answer LIMIT 1",
     "params": {"src": RC}},
    {"id": "Q04", "persona": "shopper", "kind": "barcode recall status (clean)", "type": "yesno", "layer": "v9",
     "question": "Has E.Leclerc's Eco+ crème fraîche épaisse 15% (barcode 3450970060455) ever been the subject of an "
                 "official French recall notice (RappelConso)?",
     "cypher": "MATCH (p:Product {code: '3450970060455'}) "
               "RETURN EXISTS { MATCH (r:Recall)-[:RECALLS]->(p) WHERE r.source = $src } AS answer LIMIT 1",
     "params": {"src": RC}},
    {"id": "Q05", "persona": "shopper", "kind": "Nutri-Score of a product", "type": "nutriscore", "layer": "v9",
     "question": "What is the Nutri-Score of the Morbier cheese with barcode 3760074963249?",
     "cypher": "MATCH (p:Product {code: '3760074963249'}) RETURN p.nutriscore AS answer LIMIT 1"},
    {"id": "Q06", "persona": "shopper", "kind": "NOVA group of a product", "type": "nova", "layer": "v9",
     "question": "What NOVA group (1 to 4) is Yoplait Skyr nature 0%, barcode 3329770077003?",
     "cypher": "MATCH (p:Product {code: '3329770077003'}) RETURN p.nova AS answer LIMIT 1"},
    {"id": "Q07", "persona": "shopper", "kind": "additives rated high risk in a product", "type": "list_additive", "layer": "v9",
     "question": "Which additives in Panzani 'Le Ravioli Carbonara' (barcode 3261052884407) are rated high risk "
                 "(the highest health-concern tier)? Give their E-numbers.",
     "cypher": "MATCH (:Product {code: '3261052884407'})-[:CONTAINS]->(a:Additive {risk: 'high'}) "
               "RETURN DISTINCT a.code AS answer LIMIT 100"},
    {"id": "Q08", "persona": "shopper", "kind": "plant behind a barcode (code)", "type": "plant_code", "layer": "v9",
     "question": "Which plant made the Morbier cheese with barcode 3760074963249? Give the plant's EU health-mark "
                 "(oval stamp) code.",
     "cypher": "MATCH (:Product {code: '3760074963249'})-[:MADE_AT]->(pl:Plant) RETURN pl.code AS answer LIMIT 10"},
    {"id": "Q09", "persona": "journalist", "kind": "company behind a store brand", "type": "name", "layer": "v9",
     "question": "Lidl's cheese 'Mont du Massif Jurassien' (barcode 4056489515876) is a store brand. Which company's "
                 "plant actually makes it? Give the company name.",
     "cypher": "MATCH (:Product {code: '4056489515876'})-[:MADE_AT]->(pl:Plant) RETURN pl.name AS answer LIMIT 10",
     "accept": ["perrin vermot", "jean perrin"]},
    {"id": "Q10", "persona": "journalist", "kind": "company behind a store brand", "type": "name", "layer": "v9",
     "question": "E.Leclerc's Eco+ crème fraîche épaisse 15% (barcode 3450970060455) is a store brand. Which company's "
                 "plant actually makes it? Give the company name.",
     "cypher": "MATCH (:Product {code: '3450970060455'})-[:MADE_AT]->(pl:Plant) RETURN pl.name AS answer LIMIT 10",
     "accept": ["yoplait"]},
    {"id": "Q11", "persona": "shopper", "kind": "town of the plant behind a barcode", "type": "name", "layer": "v9",
     "question": "In which town is the plant that makes REWE ja! Hähnchen Schnitzel (barcode 4337256240260)?",
     "cypher": "MATCH (:Product {code: '4337256240260'})-[:MADE_AT]->(pl:Plant) RETURN pl.town AS answer LIMIT 10",
     "accept": ["rheda wiedenbruck"]},
    {"id": "Q12", "persona": "shopper", "kind": "same plant, two barcodes", "type": "yesno", "layer": "v9",
     "question": "Do the Morbier cheese with barcode 3760074963249 and Lidl's 'Mont du Massif Jurassien' with barcode "
                 "4056489515876 come out of the same plant?",
     "cypher": "MATCH (a:Product {code: '3760074963249'}), (b:Product {code: '4056489515876'}) "
               "RETURN EXISTS { MATCH (a)-[:MADE_AT]->(:Plant)<-[:MADE_AT]-(b) } AS answer LIMIT 1"},
    {"id": "Q13", "persona": "quality team", "kind": "date of a recall", "type": "date", "layer": "v9",
     "question": "On what date was RappelConso recall notice 17265 (Petit Prix Morbier AOP raw milk 180 g) published?",
     "cypher": "MATCH (r:Recall {id: '17265'}) RETURN r.date AS answer LIMIT 1"},
    {"id": "Q14", "persona": "quality team", "kind": "plant named on a recall (code)", "type": "plant_code", "layer": "v9",
     "question": "RappelConso recall notice 23907 (Carrefour Le Marché salmon teriyaki onigiri) identifies the plant by "
                 "its health mark. What is that plant's health-mark code?",
     "cypher": "MATCH (:Recall {id: '23907'})-[:AT_PLANT]->(pl:Plant) RETURN pl.code AS answer LIMIT 10"},
    {"id": "Q15", "persona": "quality team", "kind": "company behind a recall", "type": "name", "layer": "v9",
     "question": "Which company operates the plant named on RappelConso recall notice 23907 (Carrefour Le Marché "
                 "salmon teriyaki onigiri)? Give the company name.",
     "cypher": "MATCH (:Recall {id: '23907'})-[:AT_PLANT]->(pl:Plant) RETURN pl.name AS answer LIMIT 10",
     "accept": ["foodiz"]},
    {"id": "Q16", "persona": "quality team", "kind": "sister products count for a recall", "type": "count", "layer": "v9",
     "question": "RappelConso recall notice 17265 (Petit Prix Morbier) names a plant by its health mark. How many other "
                 "products (distinct barcodes listed in Open Food Facts) come from that same plant, not counting the "
                 "product the notice recalls?",
     "cypher": _SIS + "RETURN count(DISTINCT o) AS answer",
     "params": {"rid": "17265"}},
    {"id": "Q17", "persona": "quality team", "kind": "sister products already recalled", "type": "count", "layer": "v9",
     "question": "Among the products made at the plant named on RappelConso recall notice 17265 (other than the product "
                 "that notice recalls), how many had already been the subject of their own RappelConso notice on or "
                 "before the date of notice 17265?",
     "cypher": _SIS + "WITH DISTINCT r, o MATCH (o)<-[:RECALLS]-(r2:Recall) "
                      "WHERE r2.id <> r.id AND r2.source = $src AND r2.date <= r.date "
                      "RETURN count(DISTINCT o) AS answer",
     "params": {"rid": "17265", "src": RC}},
    {"id": "Q18", "persona": "quality team", "kind": "sister products recalled later", "type": "list_barcode", "layer": "v9",
     "question": "Among the products made at the plant named on RappelConso recall notice 17265 (other than the product "
                 "that notice recalls), which ones were recalled only later: they have RappelConso notices of their "
                 "own, all published after notice 17265? List their barcodes.",
     "cypher": _SIS + "WITH DISTINCT r, o MATCH (o)<-[:RECALLS]-(r2:Recall) WHERE r2.id <> r.id AND r2.source = $src "
                      "WITH r, o, collect(r2.date) AS ds WHERE all(x IN ds WHERE x > r.date) "
                      "RETURN o.code AS answer LIMIT 500",
     "params": {"rid": "17265", "src": RC}},
    {"id": "Q19", "persona": "quality team", "kind": "sister products sold in Germany", "type": "list_barcode", "layer": "v9",
     "question": "RappelConso recall notice 17265 (Petit Prix Morbier) names a plant. Which products from that plant, "
                 "other than the product the notice recalls, are sold in Germany? List their barcodes.",
     "cypher": _SIS + "AND EXISTS { MATCH (o)-[:SOLD_IN]->(:Country {name: 'Germany'}) } "
                      "RETURN DISTINCT o.code AS answer LIMIT 500",
     "params": {"rid": "17265"}},
    {"id": "Q20", "persona": "quality team", "kind": "sister products of an allergen recall that contain the allergen",
     "type": "list_barcode", "layer": "v9",
     "question": "RappelConso notice 8761 (Blini tarama saumon offre découverte) was a recall for undeclared milk. Which "
                 "other products made at the same plant list milk among their allergens (as an ingredient, not just "
                 "'may contain' traces)? List their barcodes.",
     "cypher": _SIS + "AND 'milk' IN o.allergens RETURN DISTINCT o.code AS answer LIMIT 500",
     "params": {"rid": "8761"}},
    {"id": "Q21", "persona": "quality team", "kind": "other recalls at the same plant", "type": "list_id", "layer": "v9",
     "question": "Which other RappelConso recall notices name the same plant as recall notice 23907 (Carrefour Le Marché "
                 "salmon teriyaki onigiri)? List the notice numbers.",
     "cypher": "MATCH (:Recall {id: '23907'})-[:AT_PLANT]->(pl:Plant)<-[:AT_PLANT]-(r2:Recall) "
               "WHERE r2.id <> '23907' AND r2.source = $src RETURN DISTINCT r2.id AS answer LIMIT 500",
     "params": {"src": RC}},
    {"id": "Q22", "persona": "quality team", "kind": "sister products count for a recall", "type": "count", "layer": "v9",
     "question": "How many products (distinct barcodes listed in Open Food Facts) come from the plant named on "
                 "RappelConso recall notice 23907, not counting the product the notice recalls?",
     "cypher": _SIS + "RETURN count(DISTINCT o) AS answer",
     "params": {"rid": "23907"}},
    {"id": "Q23", "persona": "journalist", "kind": "recall count of a plant", "type": "count", "layer": "v9",
     "question": "How many RappelConso recall notices name the plant with health mark FR 25.155.001 CE?",
     "cypher": "MATCH (r:Recall)-[:AT_PLANT]->(:Plant {code: 'FR-25-155-001'}) WHERE r.source = $src "
               "RETURN count(DISTINCT r) AS answer",
     "params": {"src": RC}},
    {"id": "Q24", "persona": "journalist", "kind": "brands out of one plant", "type": "list_text", "layer": "v9",
     "question": "Which brands have products made at the plant with health mark FR 17.421.007 CE? List the brand names.",
     "cypher": "MATCH (:Plant {code: 'FR-17-421-007'})<-[:MADE_AT]-(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->"
               "(f:BrandFamily) RETURN DISTINCT f.name AS answer LIMIT 500"},
    {"id": "Q25", "persona": "journalist", "kind": "products of a plant sold in Germany", "type": "list_barcode", "layer": "v9",
     "question": "Which products made at the plant with health mark FR 72.181.001 CE are sold in Germany? "
                 "List their barcodes.",
     "cypher": "MATCH (:Plant {code: 'FR-72-181-001'})<-[:MADE_AT]-(o:Product)-[:SOLD_IN]->(:Country {name: 'Germany'}) "
               "RETURN DISTINCT o.code AS answer LIMIT 500"},

    # ================================================================ v10: corporate groups
    {"id": "V01", "persona": "quality team", "kind": "group behind the plant of a recall", "type": "name", "layer": "groups",
     "question": "RappelConso recall notice 4157 (Casino chicken rillettes with cayenne pepper, October 2021) names a "
                 "plant by its health mark. The company that operates that plant belongs to a corporate group. What "
                 "is the name of that group (the company at the top of the ownership chain)?",
     "cypher": _GROUP_OF_PLANT + "RETURN DISTINCT g.name AS answer LIMIT 10",
     "params": {"rid": "4157"},
     "accept": ["groupe alliance", "alliance groupe"]},
    {"id": "V02", "persona": "journalist", "kind": "group that owns a brand", "type": "name", "layer": "groups",
     "question": "Which corporate group owns the Président brand of cheese and butter?",
     "cypher": "MATCH (:BrandFamily {key: 'president'})-[o:OWNED_BY]->(:Company)-[ps:PART_OF*0..8]->(g:Company) "
               "WHERE o.kind = 'register' AND all(x IN ps WHERE x.kind = 'register') "
               "AND NOT EXISTS { MATCH (g)-[y:PART_OF]->() WHERE y.kind = 'register' } "
               "RETURN DISTINCT g.name AS answer LIMIT 10",
     # the top company is B.S.A, the holding of Groupe Lactalis: any answer naming Lactalis is the same group
     "accept": ["lactalis", "b s a"]},
    {"id": "V03", "persona": "quality team", "kind": "other plants of the group that use the contaminated ingredient",
     "type": "list_plant", "layer": "groups+ingredients",
     "question": "RappelConso recall notice 4157 (Casino chicken rillettes, October 2021) was a recall for ethylene "
                 "oxide in cayenne pepper. The plant it names is operated by a company that belongs to a corporate "
                 "group. Which OTHER plants of that same group make products that list chili pepper, cayenne pepper, "
                 "or a kind of either, among their ingredients? Give their health-mark codes.",
     "cypher": _GROUP_OF_PLANT +
               "MATCH (g)<-[ps2:PART_OF*0..8]-(:Company)<-[o2:OPERATED_BY]-(pl:Plant)<-[:MADE_AT]-(p:Product)"
               "-[:HAS_INGREDIENT]->(:Ingredient)-[:IS_A*0..4]->(i:Ingredient) "
               "WHERE i.id IN $ings AND o2.kind = 'register' AND all(x IN ps2 WHERE x.kind = 'register') "
               "AND NOT EXISTS { MATCH (:Recall {id: $rid})-[:AT_PLANT]->(pl) } "
               "RETURN DISTINCT pl.code AS answer LIMIT 100",
     "params": {"rid": "4157", "ings": _CHILI}},
    {"id": "V04", "persona": "quality team", "kind": "products of the group's other plants with the ingredient",
     "type": "count", "layer": "groups+ingredients",
     "question": "RappelConso recall notice 4157 (Casino chicken rillettes, October 2021) was a recall for ethylene "
                 "oxide in cayenne pepper. The plant it names is operated by a company that belongs to a corporate "
                 "group. How many products (distinct barcodes in Open Food Facts) made at the OTHER plants of that "
                 "group list chili pepper, cayenne pepper, or a kind of either, among their ingredients?",
     "cypher": _GROUP_OF_PLANT +
               "MATCH (g)<-[ps2:PART_OF*0..8]-(:Company)<-[o2:OPERATED_BY]-(pl:Plant)<-[:MADE_AT]-(p:Product)"
               "-[:HAS_INGREDIENT]->(:Ingredient)-[:IS_A*0..4]->(i:Ingredient) "
               "WHERE i.id IN $ings AND o2.kind = 'register' AND all(x IN ps2 WHERE x.kind = 'register') "
               "AND NOT EXISTS { MATCH (:Recall {id: $rid})-[:AT_PLANT]->(pl) } "
               "RETURN count(DISTINCT p) AS answer",
     "params": {"rid": "4157", "ings": _CHILI}},

    # ================================================================ v10: ingredients
    {"id": "V05", "persona": "quality team", "kind": "contaminated ingredient named by a recall", "type": "name",
     "layer": "ingredients",
     "question": "RappelConso recall notice 1674 (Campagne de France crème de Normandie 18% fat, 1 L, July 2021) was a "
                 "recall for ethylene oxide in one raw material. Which raw material? Give its name or its E-number.",
     "cypher": "MATCH (:Recall {id: '1674'})-[c:CONCERNS_INGREDIENT]->(i:Ingredient) WHERE c.agent = 'ethylene_oxide' "
               "RETURN DISTINCT i.name AS answer LIMIT 10",
     "accept": ["e410", "e 410", "locust bean", "carob", "caroube"]},

    # ================================================================ v10: rings of recall 4157 (/api/recall/4157/rings)
    {"id": "V06", "persona": "quality team", "kind": "ring 1 of a recall (same plant)", "type": "count", "layer": "rings",
     "question": "RappelConso recall notice 4157 (Casino chicken rillettes with cayenne pepper, October 2021) recalls "
                 "one barcode. How many other products (distinct barcodes in Open Food Facts) are made at the plant "
                 "the notice names by its health mark, or at a plant that Open Food Facts gives for the recalled "
                 "barcode? Do not count the recalled product itself.",
     "cypher": _R0 + _R1 + "RETURN size([c IN r1 WHERE NOT c IN r0]) AS answer",
     "params": {"rid": "4157"}},
    {"id": "V07", "persona": "quality team", "kind": "ring 2 of a recall (same ingredient)", "type": "count", "layer": "rings",
     "question": "RappelConso recall notice 4157 (Casino chicken rillettes, October 2021) was a recall for ethylene "
                 "oxide in cayenne pepper. How many products (distinct barcodes in Open Food Facts) list chili pepper, "
                 "cayenne pepper, or a kind of either, among their ingredients, once you leave out the recalled "
                 "product and every product made at the plant the notice names or at a plant that Open Food Facts "
                 "gives for the recalled barcode?",
     "cypher": _R0 + _R1 + _R2 + "RETURN size([c IN r2 WHERE NOT c IN r0 AND NOT c IN r1]) AS answer",
     "params": {"rid": "4157", "ings": _CHILI}},
    {"id": "V08", "persona": "quality team", "kind": "ring 3 of a recall (same group)", "type": "count", "layer": "rings",
     "question": "RappelConso recall notice 4157 (Casino chicken rillettes, October 2021) names a plant whose operating "
                 "company belongs to a corporate group. Following only links found in official company registers, "
                 "how many products (distinct barcodes in Open Food Facts) are made at the plants run by the "
                 "companies of that group, once you leave out the recalled product, every product made at the named "
                 "plant or at a plant that Open Food Facts gives for the recalled barcode, and every product that "
                 "lists chili pepper, cayenne pepper, or a kind of either, among its ingredients?",
     "cypher": _R0 + _R1 + _R2 +
               "MATCH (:Recall {id: $rid})-[:AT_PLANT|RECALLS]->(x)-[:MADE_AT*0..1]->(:Plant)-[o:OPERATED_BY]->(:Company)"
               "-[ps:PART_OF*0..8]->(g:Company) "
               "WHERE o.kind = 'register' AND all(y IN ps WHERE y.kind = 'register') "
               "AND NOT EXISTS { MATCH (g)-[z:PART_OF]->() WHERE z.kind = 'register' } "
               "WITH DISTINCT r0, r1, r2, g "
               "MATCH (g)<-[ps3:PART_OF*0..8]-(:Company)<-[o3:OPERATED_BY]-(:Plant)<-[:MADE_AT]-(p:Product) "
               "WHERE o3.kind = 'register' AND all(y IN ps3 WHERE y.kind = 'register') "
               "AND NOT p.code IN r0 AND NOT p.code IN r1 AND NOT p.code IN r2 "
               "RETURN count(DISTINCT p) AS answer",
     # the API's ring 3 also follows brands the group owns (OWNED_BY, register only); this group has no register brand
     # link, so the plants alone give the same count (checked against /api/recall/4157/rings before the seal)
     "params": {"rid": "4157", "ings": _CHILI}},

    # ================================================================ v10: the oval health mark decides
    {"id": "V09", "persona": "shopper", "kind": "plant Open Food Facts gives for a recalled barcode", "type": "plant_code",
     "layer": "oval",
     "question": "RappelConso recall notice 17265 recalls Petit Prix Morbier AOP raw milk 180 g, barcode 3250392551063. "
                 "Which plant does Open Food Facts give for that barcode? Give the plant's EU health-mark code.",
     "cypher": "MATCH (:Product {code: '3250392551063'})-[:MADE_AT]->(pl:Plant) RETURN pl.code AS answer LIMIT 10"},
    {"id": "V10", "persona": "shopper", "kind": "is my pack covered (oval scope)", "type": "yesno", "layer": "oval",
     "question": "A shopper holds a pack of Petit Prix Morbier AOP raw milk 180 g, barcode 3250392551063, whose oval "
                 "health mark reads FR 25.041.001 CE. Is this pack covered by RappelConso recall notice 17265?",
     # the notice names one plant (AT_PLANT, read from the mark it prints, health_mark 'fr 25.155.001 ce'); its text says
     # only packs with that mark are concerned (quote kept in static/data/recall_oval_scope.json)
     "cypher": "MATCH (r:Recall {id: '17265'}) "
               "RETURN EXISTS { MATCH (r)-[:AT_PLANT]->(:Plant {code: 'FR-25-041-001'}) } AS answer LIMIT 1"},

    # ================================================================ v10: European recalls
    {"id": "V11", "persona": "journalist", "kind": "foreign authorities naming a plant", "type": "list_text", "layer": "eu",
     "question": "Apart from France's RappelConso, the food authorities of which countries have published recall "
                 "notices that name the plant with health mark FR 25.155.001 CE? List the countries (English names).",
     "cypher": "MATCH (r:Recall)-[:AT_PLANT]->(:Plant {code: 'FR-25-155-001'}) WHERE r.source <> $src "
               "MATCH (r)-[:ISSUED_IN]->(c:Country) RETURN DISTINCT c.name AS answer LIMIT 100",
     "params": {"src": RC}},
    {"id": "V12", "persona": "journalist", "kind": "plant behind a product recalled abroad", "type": "name", "layer": "eu",
     "question": "Jumbo's Gorgonzola Dolce, barcode 8718452637508, was recalled in August 2026. According to its "
                 "health mark in Open Food Facts, which company's plant makes it? Give the company name.",
     "cypher": "MATCH (:Product {code: '8718452637508'})-[:MADE_AT]->(pl:Plant) RETURN pl.name AS answer LIMIT 10",
     "accept": ["granarolo"]},
    {"id": "V13", "persona": "journalist", "kind": "countries recalling one barcode", "type": "list_text", "layer": "eu",
     "question": "The food authorities of which countries published recall notices listing barcode 8718452637508 "
                 "(Jumbo Gorgonzola Dolce)? List the countries (English names).",
     "cypher": "MATCH (r:Recall)-[:RECALLS]->(:Product {code: '8718452637508'}) MATCH (r)-[:ISSUED_IN]->(c:Country) "
               "RETURN DISTINCT c.name AS answer LIMIT 100"},

    # ================================================================ v10: one more single fact
    {"id": "V14", "persona": "quality team", "kind": "date of a recall", "type": "date", "layer": "simple",
     "question": "On what date was RappelConso recall notice 16784 (Blédina Blédiner broccoli, peas and rice with mild "
                 "curry, 200 g) published?",
     "cypher": "MATCH (r:Recall {id: '16784'}) RETURN r.date AS answer LIMIT 1"},
]

FORMAT = {
    "yesno": 'exactly "yes" or "no"',
    "list_id": 'a JSON list of notice numbers as strings, e.g. ["12345", "23456"] (use [] if there are none)',
    "list_barcode": 'a JSON list of barcodes as strings, e.g. ["3017620422003"] (use [] if there are none)',
    "list_additive": 'a JSON list of E-numbers as strings, e.g. ["E330"] (use [] if there are none)',
    "list_plant": 'a JSON list of health-mark codes as strings, e.g. ["FR 00.000.000 CE"] (use [] if there are none)',
    "list_text": 'a JSON list of names as strings',
    "count": "an integer",
    "nova": "an integer",
    "nutriscore": 'one letter from "a" to "e"',
    "plant_code": 'the health-mark code as a string, e.g. "FR 00.000.000 CE"',
    "name": "a string",
    "date": 'a date as "YYYY-MM-DD"',
}


def category(t):
    return "list_or_count" if t.startswith("list_") or t == "count" else "single_fact"


def _to_answer(qn, rows):
    vals = [r.get("answer") for r in rows]
    t = qn["type"]
    if t.startswith("list_"):
        return sorted({str(v) for v in vals if v not in (None, "")})
    v = vals[0] if vals else None
    if t == "yesno":
        return "yes" if v else "no"
    if t in ("count", "nova"):
        return int(v) if v is not None else None
    return v


def compute(path):
    os.environ.setdefault("RELATE_TELEMETRY", "0")
    import relate
    db = relate.connect(path, read_only=True)
    out = {}
    for qn in QUESTIONS:
        rows = [{k: r[k] for k in r.keys()} for r in db.execute(qn["cypher"], qn.get("params") or {})]
        if qn["type"] in ("name", "plant_code", "date", "nutriscore") and len({str(r.get("answer")) for r in rows}) > 1:
            raise SystemExit(f'{qn["id"]}: more than one value {rows}')
        out[qn["id"]] = _to_answer(qn, rows)
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2 or args[0] != "--local":
        sys.exit(__doc__)
    store = args[1]
    before = sha256(store)
    got = compute(store)
    after = sha256(store)
    for qn in QUESTIONS:
        print(f'{qn["id"]} {category(qn["type"]):13} {json.dumps(got[qn["id"]], ensure_ascii=False)[:160]}')
    print(f"{len(QUESTIONS)} questions; store sha256 {before} (after: {'same' if after == before else after})")
    if "--write" in args:
        if after != before:
            sys.exit("store changed while reading: nothing written")
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        qs = [{"id": qn["id"], "persona": qn["persona"], "kind": qn["kind"], "layer": qn["layer"], "type": qn["type"],
               "category": category(qn["type"]), "question": qn["question"], "format": FORMAT[qn["type"]]}
              for qn in QUESTIONS]
        gt = [{**{k: qn[k] for k in ("id", "persona", "kind", "layer", "type", "question", "cypher")},
               "category": category(qn["type"]), "params": qn.get("params", {}), "answer": got[qn["id"]],
               "accept": qn.get("accept", []), "format": FORMAT[qn["type"]]} for qn in QUESTIONS]
        meta = {"store": "store v10 (Whopakit), file store-v10.rl, read on a copy opened read_only=True",
                "store_sha256": before, "computed_utc": now, "relate": "relate-db 1.5.0 (Python)",
                "nodes": 249059, "relationships": 1011124}
        with open(os.path.join(HERE, "questions.json"), "w") as f:
            json.dump({"benchmark": "Whopakit sealed benchmark v10", **{k: meta[k] for k in ("store_sha256", "computed_utc")},
                       "questions": qs}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        with open(os.path.join(HERE, "ground_truth.json"), "w") as f:
            json.dump({"benchmark": "Whopakit sealed benchmark v10", **meta, "questions": gt}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print("wrote questions.json and ground_truth.json")
