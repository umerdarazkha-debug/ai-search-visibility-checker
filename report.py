"""AnswerCheck report: write one self-contained HTML page from results/<run>.json.

Usage:
  python3 report.py <run>                       e.g.  python3 report.py 2026-12-01
  python3 report.py path/to/results.json -o report.html

The page needs no internet connection (no CDN, no fonts to download) and follows
the reader's light or dark mode.
"""
import argparse, datetime, html, json, os
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_NAMES = {'CHATGPT': 'ChatGPT', 'GEMINI': 'Gemini', 'GOOGLE': 'Google AI Overview',
                'PERPLEXITY': 'Perplexity', 'AIMODE': 'Google AI Mode'}

CSS = """
:root{--bg:#f7f7f5;--panel:#ffffff;--ink:#1c1f23;--muted:#62676e;--line:#e6e6e1;--soft:#f0f0ec;
--accent:#2f6f62;--accent-soft:#e3efeb;--bar:#c9ccc6;--warn:#a2512a;--warn-soft:#f6e9e1;--good:#2f6f62}
@media (prefers-color-scheme:dark){:root{--bg:#141618;--panel:#1b1e21;--ink:#e9eae7;--muted:#9aa0a6;
--line:#2a2e32;--soft:#22262a;--accent:#7cc2b0;--accent-soft:#1f3631;--bar:#3e4449;--warn:#e39a74;
--warn-soft:#3a2a21;--good:#7cc2b0}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",
Roboto,"Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1040px;margin:0 auto;padding:40px 20px 64px}
header{margin-bottom:28px}
.eyebrow{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:0 0 6px}
h1{font-size:28px;line-height:1.2;margin:0 0 8px;font-weight:650;letter-spacing:-.01em}
h2{font-size:17px;margin:0 0 4px;font-weight:620}
.sub{color:var(--muted);margin:0}
.note{background:var(--warn-soft);color:var(--warn);border-radius:10px;padding:10px 14px;margin:16px 0 0;font-size:14px}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:0 0 20px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px}
.kpi b{display:block;font-size:30px;line-height:1.1;font-weight:650;letter-spacing:-.02em;font-feature-settings:"tnum"}
.kpi span{display:block;color:var(--muted);font-size:13px;margin-top:4px}
.kpi.warn b{color:var(--warn)}
section{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px;margin:0 0 20px}
section>p.sub{margin-bottom:14px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.grid2 section{margin:0}
.bars{display:grid;grid-template-columns:minmax(90px,150px) 1fr 44px;gap:8px 12px;align-items:center}
.bars .name{font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.track{height:10px;background:var(--soft);border-radius:6px;overflow:hidden}
.fill{height:100%;background:var(--bar);border-radius:6px}
.me .fill{background:var(--accent)}
.me .name{font-weight:650;color:var(--accent)}
.num{text-align:right;font-feature-settings:"tnum";color:var(--muted);font-size:14px}
.me .num{color:var(--accent);font-weight:650}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;font-weight:560;color:var(--muted);font-size:12px;letter-spacing:.03em;text-transform:uppercase;
padding:8px 10px;border-bottom:1px solid var(--line)}
td{padding:10px;border-bottom:1px solid var(--line);vertical-align:top}
tr:last-child td{border-bottom:0}
td.n{font-feature-settings:"tnum";white-space:nowrap}
.dots{display:inline-flex;gap:3px;vertical-align:middle;margin-right:6px}
.dot{width:9px;height:9px;border-radius:50%;background:var(--soft);border:1px solid var(--bar)}
.dot.on{background:var(--accent);border-color:var(--accent)}
.tags{display:flex;flex-wrap:wrap;gap:4px;margin:5px 0 3px}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;background:var(--soft);color:var(--muted);white-space:nowrap}
td.p{min-width:200px;width:28%}
.tag.mixed{background:var(--warn-soft);color:var(--warn)}
.tag.good{background:var(--accent-soft);color:var(--good)}
.claim{font-weight:650;color:var(--warn)}
.quote{color:var(--muted);font-size:13px;margin-top:4px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.url{word-break:break-all}
.small{font-size:13px;color:var(--muted)}
.empty{color:var(--muted);font-size:14px;margin:0}
details{margin-top:10px}summary{cursor:pointer;color:var(--muted);font-size:13px}
footer{color:var(--muted);font-size:13px;margin-top:28px}
footer p{margin:0 0 6px}
.scroll{overflow-x:auto}
@media (max-width:820px){.kpis{grid-template-columns:repeat(2,1fr)}.grid2{grid-template-columns:1fr}}
"""


def e(s):
    return html.escape(str(s if s is not None else ''), quote=True)


def link(url, text=None):
    u = str(url or '')
    if urlparse(u).scheme in ('http', 'https'):
        return f'<a class="url" href="{e(u)}" target="_blank" rel="noopener noreferrer">{e(text or u)}</a>'
    return f'<span class="url">{e(text or u)}</span>'


def eng(name):
    return ENGINE_NAMES.get(name, name.title())


def bar_rows(items, me=None):
    top = max([v for _, v in items] + [1])
    out = []
    for name, v in items:
        cls = ' class="me"' if name == me else ''
        out.append(f'<div{cls} style="display:contents"><div class="name">{e(name)}</div>'
                   f'<div class="track"><div class="fill" style="width:{v / top * 100:.1f}%"></div></div>'
                   f'<div class="num">{v}%</div></div>')
    return '<div class="bars">' + ''.join(out) + '</div>'


def dots(n, total):
    return '<span class="dots">' + ''.join(f'<span class="dot{" on" if i < n else ""}"></span>' for i in range(total)) + '</span>'


def build(data):
    s = data['summary']
    brand = s['brand']
    cells = data.get('cells', [])
    gaps = data.get('gaps', [])
    engines = list(s.get('by_engine', {}).keys())
    runs = s.get('runs_per_prompt') or max([c['runs'] for c in cells] + [1])
    parts = []

    note = s.get('note')
    parts.append(f'''<header><p class="eyebrow">AnswerCheck report &middot; run {e(s["run"])}</p>
<h1>How AI answers talk about {e(brand)}</h1>
<p class="sub">{s["answers"]} answers: {s.get("prompts", "?")} prompts asked {runs} times each on {e(", ".join(eng(x) for x in engines))}.</p>
{f'<p class="note">{e(note)}</p>' if note else ''}</header>''')

    parts.append(f'''<div class="kpis">
<div class="kpi"><b>{s["mention_rate"]}%</b><span>of answers mention {e(brand)}</span></div>
<div class="kpi"><b>{s["cited_rate"]}%</b><span>cite your site as a source</span></div>
<div class="kpi"><b>{s["first_rate"]}%</b><span>name {e(brand)} first</span></div>
<div class="kpi{" warn" if s["fact_flags"] else ""}"><b>{s["fact_flags"]}</b><span>claims that don't match your facts</span></div>
<div class="kpi"><b>{s["gap_pages"]}</b><span>cited pages that leave you out</span></div></div>''')

    share = sorted([(brand, s['mention_rate'])] + list(s.get('competitor_rate', {}).items()), key=lambda x: -x[1])
    eng_rows = ''.join(
        f'<tr><td>{e(eng(k))}</td><td class="n">{v["answers"]}</td><td class="n">{v["mention_rate"]}%</td>'
        f'<td class="n">{v["cited_rate"]}%</td><td class="n">{v.get("first_rate", 0)}%</td></tr>'
        for k, v in s.get('by_engine', {}).items())
    mixed = s.get('mixed_cells', 0)
    parts.append(f'''<div class="grid2"><section><h2>Who AI names</h2>
<p class="sub">Share of all answers that mention each brand.</p>{bar_rows(share, brand)}</section>
<section><h2>By engine</h2><p class="sub">Mentioned, cited and named first, per engine.</p>
<div class="scroll"><table><tr><th>Engine</th><th>Answers</th><th>Mentioned</th><th>Cited</th><th>First</th></tr>{eng_rows}</table></div>
<p class="small" style="margin-top:14px">{mixed} of {s.get("cells", len(cells))} prompt and engine pairs
mentioned {e(brand)} in some runs and not in others. A single check would have given a different answer
depending on which run it landed on.</p></section></div>''')

    # prompts table
    by_prompt = {}
    for c in cells:
        by_prompt.setdefault(c['prompt'], {})[c['engine']] = c
    order = sorted(by_prompt, key=lambda p: -sum(c['mentioned'] for c in by_prompt[p].values()))
    head = ''.join(f'<th>{e(eng(x))}</th>' for x in engines)
    body = []
    for p in order:
        tds = []
        for x in engines:
            c = by_prompt[p].get(x)
            if not c:
                tds.append('<td class="n small">not run</td>')
                continue
            extra = []
            if c['mixed']:
                extra.append('<span class="tag mixed">mixed</span>')
            if c['cited']:
                extra.append(f'<span class="tag good">cited {c["cited"]}/{c["runs"]}</span>')
            if c['first']:
                extra.append(f'<span class="tag good">first {c["first"]}/{c["runs"]}</span>')
            if c.get('google_rank'):
                extra.append(f'<span class="tag">page 1 #{e(c["google_rank"])}</span>')
            top = next(iter(c.get('competitors') or {}), None)
            tip = f'<div class="small">top rival: {e(top)} {c["competitors"][top]}/{c["runs"]}</div>' if top else ''
            tags = f'<div class="tags">{"".join(extra)}</div>' if extra else ''
            tds.append(f'<td class="n">{dots(c["mentioned"], c["runs"])}{c["mentioned"]}/{c["runs"]}{tags}{tip}</td>')
        body.append(f'<tr><td class="p">{e(p)}</td>{"".join(tds)}</tr>')
    parts.append(f'''<section><h2>Every prompt</h2>
<p class="sub">Filled dots are runs where the answer mentioned {e(brand)}. "Mixed" means the runs disagreed.</p>
<div class="scroll"><table><tr><th>Prompt</th>{head}</tr>{"".join(body)}</table></div></section>''')

    # wrong facts
    flags = [(c, f) for c in cells for f in c.get('fact_flags', [])]
    if flags:
        items = ''.join(
            f'<tr><td><span class="claim">{e(f["claim"])}</span><div class="small">{e(f["type"])}</div></td>'
            f'<td>{e(eng(c["engine"]))}<div class="small">run {e(f.get("run"))}</div></td>'
            f'<td>{e(c["prompt"])}<div class="quote">&ldquo;{e(f["sentence"])}&rdquo;</div></td></tr>'
            for c, f in flags)
        fact_html = f'<div class="scroll"><table><tr><th>Claim</th><th>Engine</th><th>Prompt and sentence</th></tr>{items}</table></div>'
    else:
        fact_html = '<p class="empty">No price or count claims about you disagreed with your config.</p>'
    parts.append(f'''<section><h2>Claims to check</h2>
<p class="sub">Sentences that name only {e(brand)} and state a price or number that is not in your facts list.
A person should confirm each one before acting on it.</p>{fact_html}</section>''')

    # gap pages
    order_s = {'missing you': 0, 'could not read': 1, 'not checked': 2, 'mentions you': 3}
    gaps_sorted = sorted(gaps, key=lambda g: (order_s.get(g['status'], 9), -g['times_cited']))
    missing = [g for g in gaps_sorted if g['status'] == 'missing you']
    rest = [g for g in gaps_sorted if g['status'] != 'missing you']

    def gap_rows(gs):
        return ''.join(
            f'<tr><td>{link(g["url"])}<div class="small">{e(", ".join(g.get("competitors_on_page") or [])) or "&nbsp;"}</div></td>'
            f'<td class="n">{g["times_cited"]}</td><td class="small">{e(", ".join(eng(k) for k in g.get("engines", {})))}</td>'
            f'<td><span class="tag{" mixed" if g["status"] == "missing you" else ""}">{e(g["status"])}</span></td></tr>'
            for g in gs)
    th = '<tr><th>Page (rivals named on it)</th><th>Cited</th><th>Engines</th><th>Status</th></tr>'
    gap_html = (f'<div class="scroll"><table>{th}{gap_rows(missing)}</table></div>' if missing
                else '<p class="empty">No cited page was found that leaves you out.</p>')
    if rest:
        gap_html += f'<details><summary>{len(rest)} other cited pages</summary><div class="scroll"><table>{th}{gap_rows(rest)}</table></div></details>'
    parts.append(f'''<section><h2>Pages to pitch</h2>
<p class="sub">Pages the engines cited for your prompts that never mention {e(brand)}. Getting listed on these
is the most direct way into the answers.</p>{gap_html}</section>''')

    gsc = data.get('gsc')
    if gsc and gsc.get('error'):
        parts.append(f'<section><h2>Search Console</h2><p class="empty">{e(gsc["error"])}</p></section>')
    elif gsc:
        q = gsc.get('queries', [])
        rows = ''.join(
            f'<tr><td>{e(r["query"])}</td><td class="n">{r["clicks_before"]:g} &rarr; {r["clicks_now"]:g}</td>'
            f'<td class="n">{r["change_pct"]}%</td><td class="n">{r["pos_before"]:g} &rarr; {r["pos_now"]:g}</td></tr>'
            for r in q)
        per = ' vs '.join(e(x) for x in gsc.get('periods', []))
        body = (f'<div class="scroll"><table><tr><th>Query</th><th>Clicks</th><th>Change</th><th>Position</th></tr>{rows}</table></div>'
                if q else '<p class="empty">No query lost 25% of its clicks while holding its position.</p>')
        parts.append(f'''<section><h2>Clicks lost, rank kept</h2>
<p class="sub">From Search Console ({per}): queries that lost a quarter or more of their clicks while the
average position moved less than one place. An AI Overview on that query is the usual cause.</p>{body}</section>''')

    parts.append(f'''<footer><p>Made with AnswerCheck, an open-source AI search visibility checker. Answers collected through querying.ai.</p>
<p>Brand detection is plain text matching on the names in your config. Report written {datetime.date.today().isoformat()}.</p></footer>''')

    title = f'AI visibility: {brand} ({s["run"]})'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">'
            f'<title>{e(title)}</title><style>{CSS}</style></head><body><div class="wrap">{"".join(parts)}</div></body></html>')


def main():
    ap = argparse.ArgumentParser(description='Write an HTML report from results/<run>.json')
    ap.add_argument('run', help='run name (reads results/<run>.json) or a path to a results file')
    ap.add_argument('-o', '--out', help='output file (default results/<run>.html)')
    a = ap.parse_args()
    src = a.run if a.run.endswith('.json') else os.path.join(HERE, 'results', f'{a.run}.json')
    if not os.path.exists(src):
        raise SystemExit(f'{src} not found. Run analyse.py first.')
    data = json.load(open(src, encoding='utf-8'))
    out = a.out or os.path.splitext(src)[0] + '.html'
    open(out, 'w', encoding='utf-8').write(build(data))
    print(f'wrote {os.path.relpath(out)}')


if __name__ == '__main__':
    main()
