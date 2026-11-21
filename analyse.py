"""AnswerCheck analysis: turn the saved AI answers of one run into results/<run>.json.

Usage:
  python3 analyse.py <run>               e.g.  python3 analyse.py 2026-12-01
  python3 analyse.py <run> --no-fetch    skip reading the cited pages (gap check)
  python3 analyse.py <run> --config other.json

For every prompt x engine it counts how often your brand is mentioned, cited as a
source and named first, which competitors show up, your Google page-1 position (it
comes free with the GOOGLE engine), prices and counts about your brand that disagree
with the facts in your config, and the pages AI cites that never mention you.
If gsc/ holds a Search Console "Compare" export (Queries.csv), it also lists queries
that lost clicks while their position stayed the same.
"""
import argparse, csv, glob, hashlib, html, json, os, re, urllib.request
from collections import Counter, defaultdict
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
# sites that block simple fetchers or need JavaScript; their pages are reported as "could not read"
UNREADABLE = {'reddit', 'youtube', 'facebook', 'linkedin', 'instagram', 'x', 'twitter', 'tiktok', 'quora'}


def host(u):
    h = urlparse(u or '').netloc.lower()
    return h[4:] if h.startswith('www.') else h


def clean_url(u):
    p = urlparse(u or '')
    q = '&'.join(x for x in p.query.split('&') if x and not x.startswith(('utm_', 'srsltid', 'ref=')))
    return f'{p.scheme}://{p.netloc}{p.path}'.rstrip('/') + (f'?{q}' if q else '')


def find_first(text, needles):
    """earliest index of any needle (word boundary at the start), or None"""
    best = None
    for n in needles:
        m = re.search(r'(?<![a-z0-9])' + re.escape(n.lower()), text)
        if m and (best is None or m.start() < best):
            best = m.start()
    return best


def sources_of(engine, resp):
    src = resp.get('sources') or []
    if engine == 'CHATGPT':  # ChatGPT lists every page it read; only the cited ones count
        src = [s for s in src if s.get('cited')]
    out = [s.get('url') for s in src if s.get('url')]
    if engine == 'GOOGLE':
        out += [s.get('url') for s in ((resp.get('aioverview') or {}).get('sources') or []) if s.get('url')]
    return list(dict.fromkeys(clean_url(u) for u in out))


def split_claims(text):
    """a table row is one claim; prose is split into sentences"""
    out = []
    for line in text.split('\n'):
        out += [line] if line.strip().startswith('|') else re.split(r'(?<=[.!?])\s+', line)
    return [s for s in out if s.strip()]


def fact_flags(text, cfg):
    """sentences that name your brand (and no competitor) and state a price or count you don't have"""
    facts = cfg.get('facts') or {}
    ok_prices = {float(p) for p in facts.get('prices_usd', [])}
    counts = facts.get('counts', [])
    aliases = cfg['brand']['aliases']
    flags = []
    for sent in split_claims(text):
        low = sent.lower()
        if find_first(low, aliases) is None:
            continue
        if any(find_first(low, al) is not None for al in cfg['competitors'].values()):
            continue  # a sentence about several brands can't be pinned on yours
        if ok_prices:
            for m in re.finditer(r'\$\s?(\d+(?:\.\d+)?)', sent):
                if float(m.group(1)) not in ok_prices:
                    flags.append({'type': 'price', 'claim': f'${m.group(1)}', 'sentence': sent.strip()[:700]})
        for c in counts:
            qual = '|'.join(re.escape(q) for q in c.get('qualifiers', []))
            words = '|'.join(re.escape(w) for w in c['words'])
            pat = r'(\d+)\+?\s+' + (rf'(?:(?:{qual})\s+)?' if qual else '') + rf'(?:{words})\b'
            m = re.search(pat, low)
            if m and int(m.group(1)) != c['value']:
                flags.append({'type': c['label'], 'claim': m.group(0), 'sentence': sent.strip()[:700]})
    return flags


def fetch_text(url, cache):
    f = os.path.join(cache, hashlib.md5(url.encode()).hexdigest() + '.txt')
    if os.path.exists(f):
        return open(f, encoding='utf-8').read()
    try:
        r = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; AnswerCheck/1.0)'})
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw = resp.read(3_000_000).decode('utf-8', 'ignore')
        t = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', raw, flags=re.S | re.I)
        t = html.unescape(re.sub(r'<[^>]+>', ' ', t)).lower()
        t = re.sub(r'\s+', ' ', t)
    except Exception as e:
        t = f'__ERROR__ {e}'
    open(f, 'w', encoding='utf-8').write(t)
    return t


def gsc_lost_clicks(gsc_dir):
    """Search Console Compare export: queries whose clicks fell 25%+ (from 20+) while position moved < 1"""
    path = next(iter(sorted(glob.glob(os.path.join(gsc_dir, '*Queries*.csv')))), None)
    if not path:
        return None
    rows = list(csv.DictReader(open(path, encoding='utf-8-sig')))
    if not rows:
        return None
    cols = list(rows[0].keys())
    clicks = [c for c in cols if c.endswith('Clicks')]
    pos = [c for c in cols if c.endswith('Position')]
    imp = [c for c in cols if c.endswith('Impressions')]
    if len(clicks) < 2 or len(pos) < 2:
        return {'error': f'{os.path.basename(path)} has no comparison columns; export it with Date > Compare',
                'columns': cols}

    def num(v):
        return float(str(v).replace(',', '').replace('%', '') or 0)

    out = []
    for r in rows:
        c_now, c_before = num(r[clicks[0]]), num(r[clicks[1]])
        p_now, p_before = num(r[pos[0]]), num(r[pos[1]])
        i_now, i_before = (num(r[imp[0]]), num(r[imp[1]])) if len(imp) >= 2 else (0, 0)
        if c_before >= 20 and c_now <= c_before * 0.75 and p_before and abs(p_now - p_before) < 1:
            out.append({'query': r[cols[0]], 'clicks_now': c_now, 'clicks_before': c_before,
                        'change_pct': round((c_now - c_before) / c_before * 100),
                        'pos_now': p_now, 'pos_before': p_before, 'impr_now': i_now, 'impr_before': i_before})
    out.sort(key=lambda x: x['clicks_now'] - x['clicks_before'])
    return {'file': os.path.basename(path),
            'periods': [clicks[0].replace(' Clicks', ''), clicks[1].replace(' Clicks', '')], 'queries': out}


def analyse(run, cfg, root=HERE, fetch=True):
    brand, aliases, bdomains = cfg['brand']['name'], cfg['brand']['aliases'], set(cfg['brand']['domains'])
    comps = cfg['competitors']
    cache = os.path.join(root, 'cache', 'pages')
    os.makedirs(cache, exist_ok=True)

    cells = defaultdict(list)  # (prompt, engine) -> one dict per run
    url_hits = defaultdict(lambda: {'count': 0, 'engines': Counter(), 'prompts': set()})
    for f in sorted(glob.glob(os.path.join(root, 'raw', run, '*', '*.json'))):
        d = json.load(open(f, encoding='utf-8'))
        m, resp = d['_meta'], d.get('response') or {}
        eng = m['engine']
        text = resp.get('text') or resp.get('markdown') or ''
        low = text.lower()
        pos = {n: find_first(low, al) for n, al in comps.items()}
        pos[brand] = find_first(low, aliases)
        named = sorted([n for n, p in pos.items() if p is not None], key=lambda n: pos[n])
        srcs = sources_of(eng, resp)
        g_rank = None
        if eng == 'GOOGLE':
            for o in resp.get('organicResults') or []:
                # 'link' is often empty; 'displayedLink' still starts with the site
                site = host(o.get('link')) or host((o.get('displayedLink') or '').split(' ')[0])
                if site in bdomains:
                    g_rank = o.get('position')
                    break
        cells[(m['prompt'], eng)].append({
            'run': m['run'], 'mentioned': pos[brand] is not None,
            'rank_in_answer': named.index(brand) + 1 if brand in named else None,
            'named': named, 'cited': any(host(u) in bdomains for u in srcs),
            'google_rank': g_rank, 'facts': fact_flags(text, cfg), 'excerpt': text[:600]})
        for u in srcs:
            if host(u) not in bdomains:
                h = url_hits[u]
                h['count'] += 1
                h['engines'][eng] += 1
                h['prompts'].add(m['prompt'])

    if not cells:
        raise SystemExit(f'no answers in raw/{run}/')

    rows = []
    for (p, e), rs in sorted(cells.items()):
        ranks = [r['rank_in_answer'] for r in rs if r['rank_in_answer']]
        comp_n = {c: sum(c in r['named'] for r in rs) for c in comps}
        mentioned = sum(r['mentioned'] for r in rs)
        rows.append({'prompt': p, 'engine': e, 'runs': len(rs), 'mentioned': mentioned,
                     'cited': sum(r['cited'] for r in rs),
                     'first': sum(r['rank_in_answer'] == 1 for r in rs),
                     'avg_rank': round(sum(ranks) / len(ranks), 1) if ranks else None,
                     'mixed': 0 < mentioned < len(rs),  # in some runs, not in others
                     'competitors': {c: v for c, v in sorted(comp_n.items(), key=lambda x: -x[1]) if v},
                     'google_rank': next((r['google_rank'] for r in rs if r['google_rank']), None) if e == 'GOOGLE' else None,
                     'fact_flags': [dict(fl, run=r['run']) for r in rs for fl in r['facts']],
                     'sample': rs[0]['excerpt']})

    # cited pages that leave you out: the outreach list
    gaps = []
    for u, h in sorted(url_hits.items(), key=lambda x: -x[1]['count'])[:80]:
        status, on_page = 'not checked', []
        if fetch:
            t = fetch_text(u, cache)
            parts = host(u).split('.')
            if t.startswith('__ERROR__') or len(t) < 1500 or (len(parts) > 1 and parts[-2] in UNREADABLE):
                status = 'could not read'
            else:
                status = 'mentions you' if find_first(t, aliases) is not None else 'missing you'
                on_page = [c for c, al in comps.items() if find_first(t, al) is not None]
        gaps.append({'url': u, 'host': host(u), 'times_cited': h['count'], 'engines': dict(h['engines']),
                     'prompts': sorted(h['prompts']), 'status': status, 'competitors_on_page': on_page})

    total = sum(r['runs'] for r in rows)
    pct = lambda n, d: round(n / d * 100) if d else 0
    summary = {
        'run': run, 'brand': brand, 'answers': total, 'prompts': len({r['prompt'] for r in rows}),
        'runs_per_prompt': max(r['runs'] for r in rows),
        'mention_rate': pct(sum(r['mentioned'] for r in rows), total),
        'cited_rate': pct(sum(r['cited'] for r in rows), total),
        'first_rate': pct(sum(r['first'] for r in rows), total),
        'mixed_cells': sum(r['mixed'] for r in rows), 'cells': len(rows),
        'by_engine': {}, 'competitor_rate': {},
        'fact_flags': sum(len(r['fact_flags']) for r in rows),
        'gap_pages': sum(g['status'] == 'missing you' for g in gaps)}
    for e in dict.fromkeys(r['engine'] for r in rows):
        er = [r for r in rows if r['engine'] == e]
        n = sum(r['runs'] for r in er)
        summary['by_engine'][e] = {'answers': n, 'mention_rate': pct(sum(r['mentioned'] for r in er), n),
                                   'cited_rate': pct(sum(r['cited'] for r in er), n),
                                   'first_rate': pct(sum(r['first'] for r in er), n)}
    rate = {c: pct(sum(r['competitors'].get(c, 0) for r in rows), total) for c in comps}
    summary['competitor_rate'] = dict(sorted(rate.items(), key=lambda x: -x[1]))

    gsc = gsc_lost_clicks(os.path.join(root, 'gsc'))
    return {'summary': summary, 'cells': rows, 'gaps': gaps, 'gsc': gsc}


def main():
    ap = argparse.ArgumentParser(description='Turn one run of saved AI answers into results/<run>.json')
    ap.add_argument('run', help='run folder name inside raw/')
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--no-fetch', action='store_true', help="don't read the cited pages")
    a = ap.parse_args()
    path = a.config if os.path.isabs(a.config) else os.path.join(HERE, a.config)
    if not os.path.exists(path):
        raise SystemExit(f'{a.config} not found. Copy config.example.json to config.json and edit it.')
    cfg = json.load(open(path, encoding='utf-8'))
    out = analyse(a.run, cfg, HERE, fetch=not a.no_fetch)
    dst = os.path.join(HERE, 'results', f'{a.run}.json')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    json.dump(out, open(dst, 'w', encoding='utf-8'), indent=1)
    print(json.dumps(out['summary'], indent=1))
    print(f'wrote results/{a.run}.json. Next: python3 report.py {a.run}')


if __name__ == '__main__':
    main()
