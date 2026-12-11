"""Official inspection results (Alim'confiance, DGAL, Licence Ouverte) placed next to Whopakit's French approved plants,
joined by approval number (FR-72-331-001 <-> 72331001). Writes the static file the #/inspections page reads.
Names: only from data/plants_fr.json (natural persons already left out there); never the name in the inspection file.
Usage: python3 -P build_inspections.py <alimconfiance.json> <ours-fr.json> <plants_fr.json> <out.json>"""
import json, re, sys, collections, datetime as dt
A = json.load(open(sys.argv[1])); O = json.load(open(sys.argv[2])); N = json.load(open(sys.argv[3]))['plants']
GRADES = {1: 'very_satisfactory', 2: 'satisfactory', 3: 'to_improve', 4: 'urgent'}

def key_ours(code):
    m = re.match(r'FR-(\w{2,3})-(\d{3})-(\d{3})$', code)
    return (m.group(1) + m.group(2) + m.group(3)) if m else None

insp = collections.defaultdict(list)
for r in A:
    if not r.get('agrement'): continue
    k = re.sub(r'[^0-9A-Z]', '', r['agrement'].upper())
    insp[k].append({'d': r['date_inspection'][:10], 'g': int(r['app_code_synthese_eval_sanit']), 'ctx': r.get('contexte_inpection')})
window = [min(i['d'] for v in insp.values() for i in v), max(i['d'] for v in insp.values() for i in v)]

plants = {p['code']: p for p in O['plants']}
recs = {c: sorted((v for v in d.items() if v[1]['date']), key=lambda x: x[1]['date'], reverse=True) for c, d in O['recalls'].items()}
last_recall = max(r[1]['date'] for v in recs.values() for r in v)
since90 = (dt.date.fromisoformat(last_recall[:10]) - dt.timedelta(days=90)).isoformat()

def row(c):
    p, k = plants[c], key_ours(c)
    m = N.get(c) or {}
    rr = recs.get(c, [])
    out = {'code': c, 'name': m.get('name'), 'town': m.get('town'), 'products': p['products'] or 0, 'families': p['families'] or 0,
           'recalls': len(rr), 'last_recall': ({'id': rr[0][0], 'date': rr[0][1]['date'][:10]} if rr else None),
           'recent': sum(1 for x in rr if x[1]['date'][:10] >= since90), 'first_recall': (rr[-1][1]['date'][:10] if rr else None)}
    v = sorted(insp.get(k, []), key=lambda i: i['d'])
    if v:
        out['insp'] = [{'d': i['d'], 'g': i['g'], 'ctx': i['ctx']} for i in v]
        out['grade'] = v[-1]['g']; out['worst'] = max(i['g'] for i in v)
    return out

rows = [row(c) for c in plants]
inspected = [r for r in rows if 'insp' in r]
by_grade = []
for g in (1, 2, 3, 4):
    s = [r for r in inspected if r['worst'] == g]
    by_grade.append({'grade': GRADES[g], 'code': g, 'plants': len(s), 'with_recall': sum(1 for r in s if r['recalls']),
                     'recalls': sum(r['recalls'] for r in s)})
not_insp = [r for r in rows if 'insp' not in r]
watch = sorted([r for r in rows if r['recent']], key=lambda r: (r['last_recall']['date'], r['products']), reverse=True)
out = {
    'meta': {'source': "Alim'confiance, résultats des contrôles officiels sanitaires (DGAL, Ministère de l'Agriculture)",
             'url': 'https://dgal.opendatasoft.com/explore/dataset/export_alimconfiance/', 'licence': 'Licence Ouverte (Etalab)',
             'fetched': dt.date.today().isoformat(), 'window': window, 'recalls_until': last_recall[:10], 'recent_since': since90,
             'join': 'approval number: FR-72-331-001 on the oval mark = 72331001 in the inspection record',
             'grades': GRADES},
    'stats': {'plants_fr': len(rows), 'inspected': len(inspected), 'inspections': sum(len(r['insp']) for r in inspected),
              'by_grade': by_grade, 'not_inspected': {'plants': len(not_insp), 'with_recall': sum(1 for r in not_insp if r['recalls'])},
              'watch': len(watch), 'watch_inspected': sum(1 for r in watch if 'insp' in r)},
    'watch': watch,
    'plants': {r['code']: r for r in inspected},
}
s = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
assert '\u2014' not in s and '\u2013' not in s   # no long dashes in the page data
open(sys.argv[4], 'w').write(s)
print(json.dumps(out['stats'], indent=1)); print('bytes', len(s), 'window', window, 'recent since', since90)
print('watch sample', [(r['code'], r['name'], r['last_recall'], r.get('grade')) for r in watch[:8]])
