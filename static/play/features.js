/* Whopakit playground: the "Relate features" panel, six one-click proofs of what the engine in this tab does.
   One definition per card: the Cypher it runs (shown in the editor), one sentence on what it proves, and a
   headline read from its own rows. play.js renders the cards and runs them; tests run the same definitions in
   Node against the same store image.

   kind 'read'     : one read-only statement, then the same statement with PROFILE (operator tree, db hits)
   kind 'fulltext' : like 'read', after making sure the FULLTEXT index exists in this browser's copy
                     (built once in the tab with CREATE FULLTEXT INDEX, then kept in OPFS: an index, no data)
   kind 'txn'      : steps run inside ONE explicit transaction (RelateDb.begin), always ended with
                     RelateDb.rollback(); node and relationship counts are read before, inside and after

   A card may carry `deep`: a stronger statement used when the image holds the labels it names (the group
   and ingredient layers of the v10 store). Every base statement also runs on a store that has those layers,
   and no statement fails when they are absent. A card may also carry `byScope`: fields that replace its own on
   one image ('quick' or 'full'), for a statement whose subject is not in that image. */
(function (root) {
  'use strict';
  const BRAND_A = 'carrefour', BRAND_B = 'le-gaulois';
  const WHATIF_PLANT = 'FR-25-155-001';
  const MEMORY_RECALL = '17265';
  const ringCypher = (rid, about) => `// Ring 1 of ${about} is its plant. From there, a quantified path pattern
// follows barcodes packed under more than one plant code: (plant)<-product->(plant), 1 to 3 times,
// each repetition with its own WHERE. Up to 7 hops from the recall.
MATCH (r:Recall {id: '${rid}'})-[:AT_PLANT]->(pl:Plant)
MATCH path = (pl) ((x:Plant)<-[:MADE_AT]-(:Product)-[:MADE_AT]->(y:Plant) WHERE x <> y){1,3} (far:Plant)
WHERE far <> pl
WITH r, pl, far, min(length(path)) + 1 AS hops_from_recall
RETURN far.code AS plant, far.name AS official_name, far.country AS country, hops_from_recall,
       COUNT { (far)<-[:AT_PLANT]-(:Recall) } AS its_recalls
ORDER BY hops_from_recall, official_name IS NULL, plant`;

  const FEATURES = [
    {
      id: 'shortest', kind: 'read',
      tag: 'SHORTEST · ALL SHORTEST',
      title: 'Brand to brand, the six degrees',
      proves: 'A GQL path selector finds the shortest chain between two brands that never meet on a shelf, and a COUNT subquery counts every chain of that length.',
      cypher: `// Six degrees of brands: the shortest chain from Carrefour to Le Gaulois, through brands,
// products and plants (and operators, groups and owners when the graph has those layers).
// SHORTEST 1 keeps one route; the COUNT subquery counts every route of that length (ALL SHORTEST).
MATCH (a:BrandFamily {key: '${BRAND_A}'}), (b:BrandFamily {key: '${BRAND_B}'})
MATCH path = SHORTEST 1 (a)-[:IN_FAMILY|HAS_BRAND|MADE_AT|OPERATED_BY|PART_OF|OWNED_BY]-{1,12}(b)
RETURN length(path) AS hops,
       [n IN nodes(path) | coalesce(n.name, n.code)] AS chain,
       [r IN relationships(path) | type(r)] AS via,
       COUNT { MATCH ALL SHORTEST (a)-[:IN_FAMILY|HAS_BRAND|MADE_AT|OPERATED_BY|PART_OF|OWNED_BY]-{1,12}(b) } AS shortest_routes,
       path`,
      headline: (rows, f) => rows.length
        ? `${f.num(rows[0].hops)} hops · ${f.num(rows[0].shortest_routes)} shortest routes`
        : 'no route within 12 hops',
    },
    {
      id: 'rings', kind: 'read',
      tag: 'Quantified path pattern',
      title: 'Beyond ring 1, walked with a quantifier',
      proves: 'A quantified path pattern repeats a whole sub-pattern (plant, shared barcode, plant) one to three times from the plant of a recall, with a predicate inside every repetition.',
      cypher: ringCypher('17265', 'the Morbier recall (17265)'),
      // the quick graph keeps 45 plants: none of them shares a barcode with the Morbier plant, so on that image
      // the card walks the ring of a 2021 cream recall (1674) whose plant does (7 plants, up to 7 hops)
      byScope: { quick: { cypher: ringCypher('1674', 'the Normandy cream recall (1674)') } },
      headline: (rows, f) => rows.length
        ? `${f.num(rows.length)} plants reached · up to ${f.num(Math.max(...rows.map((r) => r.hops_from_recall)))} hops`
        : 'no other plant of this graph shares a barcode with it',
      deep: {
        needs: ['Company'],
        title: 'The group ring, walked with quantifiers',
        proves: 'Quantified relationships climb the ownership chain (PART_OF, 0 to 8 times) from the plant of a recall to the top of its group, then come down to every plant the group operates.',
        cypher: `// Ring 3 of recall 22635: the plant it names, the company that operates it, that company's parents
// (PART_OF, 0 to 8 times) up to the top of the group, then down again to every plant the group
// operates, with their products and brands. Up to 8 hops from the recall, one statement.
MATCH (r:Recall {id: '22635'})-[:AT_PLANT]->(pl:Plant)-[:OPERATED_BY]->(op:Company)-[:PART_OF]->{0,8}(g:Company)
WHERE NOT EXISTS { (g)-[:PART_OF]->() }
MATCH (g)<-[:PART_OF]-{0,8}(:Company)<-[:OPERATED_BY]-(other:Plant)
WHERE other <> pl
MATCH (other)<-[:MADE_AT]-(prod:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(fam:BrandFamily)
RETURN r.title AS recall, pl.code AS plant, op.name AS operator, g.name AS group,
       count(DISTINCT other) AS other_plants, count(DISTINCT prod) AS products,
       count(DISTINCT fam) AS brand_families, collect(DISTINCT other.code)[..8] AS some_plants`,
        headline: (rows, f) => rows.length
          ? `${f.num(rows[0].other_plants)} other plants · ${f.num(rows[0].products)} products · ${f.num(rows[0].brand_families)} brand families`
          : 'no group above this plant',
      },
    },
    {
      id: 'search', kind: 'fulltext',
      tag: 'FULLTEXT · SEARCH',
      title: 'Typo-tolerant search, then the walk',
      proves: 'A full-text index answers a misspelt plant name (fuzzy terms), and the same statement walks from each hit to its products and recalls.',
      index: { name: 'plant_text', create: 'CREATE FULLTEXT INDEX plant_text IF NOT EXISTS FOR (n:Plant) ON EACH [n.name, n.town]' },
      cypher: `// Full-text search with typos ("perin vermo", fuzzy terms ~1), then the graph walk from every hit,
// in one statement (the SEARCH clause). The index is built in this tab on the first run:
// CREATE FULLTEXT INDEX plant_text IF NOT EXISTS FOR (n:Plant) ON EACH [n.name, n.town]
MATCH (pl:Plant)
SEARCH pl IN (FULLTEXT INDEX plant_text FOR 'perin~1 vermo~1' LIMIT 5) SCORE AS score
RETURN pl.code AS plant, pl.name AS official_name, pl.town AS town, round(score, 2) AS score,
       COUNT { (pl)<-[:MADE_AT]-(:Product) } AS products,
       COUNT { (pl)<-[:AT_PLANT]-(:Recall) } AS recalls
ORDER BY score DESC`,
      headline: (rows, f) => rows.length
        ? `best hit: ${rows[0].official_name || rows[0].plant} · ${f.num(rows[0].products)} products, ${f.num(rows[0].recalls)} recalls`
        : 'no hit',
    },
    {
      id: 'whatif', kind: 'txn',
      tag: 'Transaction · ROLLBACK',
      title: 'What if this plant were recalled?',
      proves: 'Inside one explicit transaction a fictitious recall is written at a plant, its ring is computed from that new node, then everything is rolled back: the store counts before and after are identical.',
      params: { plant: WHATIF_PLANT, rid: 'what-if-in-this-tab' },
      // a cheap, label-scoped count read before, inside and after the transaction (whole-store counts are read
      // before and after only: inside a transaction that wrote, count() scans the store instead of its counters)
      probe: 'RETURN COUNT { (:Recall) } AS recall_nodes, COUNT { (:Recall)-[:AT_PLANT]->(:Plant) } AS at_plant_links',
      steps: [
        { label: 'write a fictitious recall notice at the plant', write: true,
          cypher: `MATCH (pl:Plant {code: $plant})
CREATE (r:Recall {id: $rid, title: 'What if: a fictitious notice', date: '2026-12-31', link: 'what_if'})-[:AT_PLANT]->(pl)
RETURN r.id AS recall, pl.code AS plant, pl.name AS official_name` },
        { label: 'read its ring from the new node, inside the transaction', main: true,
          cypher: `MATCH (r:Recall {id: $rid})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(fam:BrandFamily)
OPTIONAL MATCH (p)-[:SOLD_IN]->(c:Country)
RETURN pl.code AS plant, pl.name AS official_name, count(DISTINCT p) AS products_in_ring,
       count(DISTINCT fam) AS brand_families, count(DISTINCT c) AS countries,
       collect(DISTINCT fam.name)[..10] AS some_brands` },
      ],
      script: (p) => `// "What if this plant were recalled?" One explicit transaction, always rolled back.
// The engine's own methods frame it: db.begin() ... db.rollback()  (BEGIN and ROLLBACK are not Cypher here).
// Store counts are read before, inside and after. Plant: ${p.plant}
db.begin()
// 1. write a fictitious recall notice at the plant
MATCH (pl:Plant {code: '${p.plant}'})
CREATE (r:Recall {id: '${p.rid}', title: 'What if: a fictitious notice', date: '2026-12-31', link: 'what_if'})-[:AT_PLANT]->(pl)
RETURN r.id AS recall, pl.code AS plant, pl.name AS official_name;
// 2. read its ring from the new node, inside the transaction (then PROFILE of the same read)
MATCH (r:Recall {id: '${p.rid}'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(fam:BrandFamily)
OPTIONAL MATCH (p)-[:SOLD_IN]->(c:Country)
RETURN pl.code AS plant, pl.name AS official_name, count(DISTINCT p) AS products_in_ring,
       count(DISTINCT fam) AS brand_families, count(DISTINCT c) AS countries,
       collect(DISTINCT fam.name)[..10] AS some_brands;
db.rollback()`,
      headline: (rows, f) => rows.length
        ? `${f.num(rows[0].products_in_ring)} products · ${f.num(rows[0].brand_families)} brand families · ${f.num(rows[0].countries)} countries`
        : 'this plant code is not in the graph',
    },
    {
      id: 'subq', kind: 'read',
      tag: 'COUNT {} · EXISTS {}',
      title: 'Ring 1, counted plant by plant',
      proves: 'COUNT and EXISTS subqueries run per row and nest: for each plant named by a recall in 2026, the products made there, those named in a notice, and whether the unnamed ones reach German shelves.',
      cypher: `// COUNT {} and EXISTS {} subqueries, evaluated per row and nested: the plants named by recalls
// in 2026, ranked by ring 1 (the products made there that no recall notice names), and whether
// those unnamed products are also sold in Germany.
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)
WHERE r.date >= '2026-01-01'
WITH pl, count(r) AS recalls_2026
WITH pl, recalls_2026, COUNT { (pl)<-[:MADE_AT]-(:Product) } AS made_here
ORDER BY made_here DESC, pl.code LIMIT 10
WITH pl, recalls_2026, made_here,
     COUNT { (pl)<-[:MADE_AT]-(s:Product) WHERE EXISTS { (s)<-[:RECALLS]-(:Recall) } } AS named_in_a_notice
RETURN pl.code AS plant, pl.name AS official_name, recalls_2026, made_here, named_in_a_notice,
       made_here - named_in_a_notice AS ring1_unnamed,
       EXISTS { (pl)<-[:MADE_AT]-(s:Product)-[:SOLD_IN]->(:Country {code: 'DE'})
                WHERE NOT EXISTS { (s)<-[:RECALLS]-(:Recall) } } AS ring1_on_german_shelves
ORDER BY ring1_unnamed DESC, plant`,
      headline: (rows, f) => rows.length
        ? `top plant: ${f.num(rows[0].ring1_unnamed)} products no notice names · ${f.num(rows.filter((r) => r.ring1_on_german_shelves).length)} of ${f.num(rows.length)} plants reach Germany`
        : 'no recall in 2026 in this graph',
    },
    {
      id: 'memory', kind: 'txn',
      tag: 'Agent memory in the graph',
      title: 'The agent remembers in the graph',
      proves: 'The Whopakit agent saves each run as (:AgentRun) nodes linked to what it was about; the next run reads that memory with the same traversals as the data. Here one run is written that way, read back, then rolled back.',
      params: { id: 'run-in-this-tab', recall: MEMORY_RECALL, at: '2026-12-09T21:00:00Z',
        question: 'Which products share a plant with the Morbier recall?',
        answer: 'Recall 17265 names plant FR-25-155-001; the plant makes other products the notice does not name.',
        q1: "MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(pl:Plant) RETURN pl.code",
        q2: "MATCH (pl:Plant {code: 'FR-25-155-001'})<-[:MADE_AT]-(p:Product) RETURN count(p)" },
      probe: 'RETURN COUNT { (:AgentRun) } AS agent_runs, COUNT { (:AgentRun)-[:ABOUT]->() } AS about_links',
      // when the image already holds the agent's runs, the card only reads them (no transaction)
      readIfPresent: { label: 'AgentRun', cypher: `// The agent's memory, read from the graph: its past runs and what they were about
MATCH (a:AgentRun)
OPTIONAL MATCH (a)-[:ABOUT]->(e)
RETURN a.at AS at, a.question AS question, a.n_queries AS cypher_steps,
       collect(DISTINCT labels(e)[0] + ' ' + coalesce(e.id, e.code)) AS about
ORDER BY at DESC LIMIT 10` },
      steps: [
        { label: 'the run itself', write: true,
          cypher: 'CREATE (:AgentRun {id: $id, question: $question, answer: $answer, at: $at, n_queries: 2, seconds: 4.2})' },
        { label: 'its Cypher steps', write: true,
          cypher: 'MATCH (a:AgentRun {id: $id}) CREATE (a)-[:RAN]->(:AgentQuery {cypher: $q1, step: 1}), (a)-[:RAN]->(:AgentQuery {cypher: $q2, step: 2})' },
        { label: 'what it was about', write: true,
          cypher: 'MATCH (a:AgentRun {id: $id}), (e:Recall {id: $recall}) CREATE (a)-[:ABOUT]->(e)' },
        { label: 'what the next run reads back', main: true,
          cypher: `MATCH (a:AgentRun)-[:ABOUT]->(r:Recall)-[:AT_PLANT]->(pl:Plant)
RETURN a.question AS remembered_question, a.at AS asked_at,
       COUNT { (a)-[:RAN]->(:AgentQuery) } AS cypher_steps_kept, r.id AS recall, pl.code AS plant,
       COUNT { (pl)<-[:MADE_AT]-(s:Product) WHERE NOT EXISTS { (r)-[:RECALLS]->(s) } } AS ring1_from_memory` },
      ],
      script: (p) => `// Agent memory lives in the graph. On the server, the Whopakit agent writes each run like this
// (agent_api.py): (:AgentRun)-[:RAN]->(:AgentQuery), (:AgentRun)-[:ABOUT]->(the recall, plant or product).
// This image ships without runs, so the card writes one the same way, reads it back, then rolls back.
db.begin()
CREATE (:AgentRun {id: '${p.id}', question: '${p.question}', answer: '...', at: '${p.at}', n_queries: 2, seconds: 4.2});
MATCH (a:AgentRun {id: '${p.id}'}) CREATE (a)-[:RAN]->(:AgentQuery {cypher: '...', step: 1}), (a)-[:RAN]->(:AgentQuery {cypher: '...', step: 2});
MATCH (a:AgentRun {id: '${p.id}'}), (e:Recall {id: '${p.recall}'}) CREATE (a)-[:ABOUT]->(e);
// what the next run reads back: the memory is one walk away from the evidence
MATCH (a:AgentRun)-[:ABOUT]->(r:Recall)-[:AT_PLANT]->(pl:Plant)
RETURN a.question AS remembered_question, a.at AS asked_at,
       COUNT { (a)-[:RAN]->(:AgentQuery) } AS cypher_steps_kept, r.id AS recall, pl.code AS plant,
       COUNT { (pl)<-[:MADE_AT]-(s:Product) WHERE NOT EXISTS { (r)-[:RECALLS]->(s) } } AS ring1_from_memory;
db.rollback()`,
      headline: (rows, f) => rows.length
        ? `memory read back · ${f.num(rows[0].cypher_steps_kept)} Cypher steps kept · ${f.num(rows[0].ring1_from_memory)} products one walk away`
        : 'memory not found',
    },
  ];

  root.SPPlayFeatures = { FEATURES, WHATIF_PLANT };
})(typeof window !== 'undefined' ? window : globalThis);
