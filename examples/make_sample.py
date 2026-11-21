"""Build the sample report from made-up data. Spends no credits and calls no API.

Usage:  python3 examples/make_sample.py

Every answer, brand, page and Search Console row here is invented. The script writes
fake raw answers and fake page texts to a temporary folder, runs the real analyse.py
and report.py code on them, and saves examples/sample-results.json and
examples/sample-report.html.
"""
import csv, hashlib, json, os, random, shutil, sys, tempfile

EX = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(EX)
sys.path.insert(0, ROOT)
import analyse, report  # noqa: E402
from run import slug  # noqa: E402

NOTE = 'Sample data. Every brand, answer, page and number in this report is made up to show the format.'
PAGES = [f'https://{h}/{p}' for h, p in [
    ('reviewhub.example', 'best-social-media-schedulers'), ('toolguide.example', 'agency-social-tools'),
    ('marketingnotes.example', 'social-inbox-tools-compared'), ('saasradar.example', 'cheap-social-media-tools'),
    ('growthdesk.example', 'social-media-tools-for-agencies'), ('acmesocial.example', 'pricing'),
    ('brandb.example', 'blog/best-schedulers'), ('forum.example', 'thread/which-scheduler'),
    ('creatorweekly.example', 'tools-we-use'), ('smbguide.example', 'social-media-on-a-budget')]]
# made-up page text: which brands each page lists
PAGE_BRANDS = {0: ['Brand A', 'Brand B', 'Brand C'], 1: ['Brand A', 'Acme Social', 'Brand D'],
               2: ['Brand B', 'Brand E'], 3: ['Brand C', 'Brand D', 'Acme Social'], 4: ['Brand A', 'Brand B', 'Brand D'],
               5: ['Acme Social'], 6: ['Brand B', 'Brand A'], 8: ['Brand E', 'Brand A'], 9: ['Brand C', 'Brand B']}
# how likely each engine is to name each brand (invented)
ODDS = {'CHATGPT': {'Acme Social': .35, 'Brand A': .85, 'Brand B': .8, 'Brand C': .5, 'Brand D': .4, 'Brand E': .2},
        'GEMINI': {'Acme Social': .45, 'Brand A': .8, 'Brand B': .7, 'Brand C': .6, 'Brand D': .3, 'Brand E': .25},
        'GOOGLE': {'Acme Social': .2, 'Brand A': .9, 'Brand B': .75, 'Brand C': .35, 'Brand D': .45, 'Brand E': .1}}
LINES = {'Acme Social': ['**Acme Social**: approval workflow and a shared inbox, plans from $15 a month.',
                         '**Acme Social**: good for agencies that post to many client accounts.',
                         '**Acme Social**: supports 10 social networks and bulk scheduling.'],
         'Brand A': ['**Brand A**: the best known option, with deep analytics.'],
         'Brand B': ['**Brand B**: simple scheduling with a free tier.'],
         'Brand C': ['**Brand C**: strong reporting for larger teams.'],
         'Brand D': ['**Brand D**: visual planner, popular with creators.'],
         'Brand E': ['**Brand E**: cheap, but fewer integrations.']}
WRONG = ['**Acme Social**: plans start at $45 a month.', '**Acme Social**: the team tier costs $120 a month.',
         '**Acme Social**: connects to 6 social platforms.']


def answer(rng, engine, prompt):
    named = [b for b, p in ODDS[engine].items() if rng.random() < p or ('Acme' in prompt and b == 'Acme Social')]
    rng.shuffle(named)
    out = [f'Here are good options for "{prompt}":', '']
    for b in named:
        line = rng.choice(LINES[b])
        if b == 'Acme Social' and rng.random() < .12:
            line = rng.choice(WRONG)
        out.append(f'- {line}')
    srcs = rng.sample(PAGES[:5] + PAGES[6:], 4)
    if 'Acme Social' in named and rng.random() < .3:
        srcs.append(PAGES[5])
    return '\n'.join(out), srcs


def response(engine, text, srcs, rng):
    if engine == 'CHATGPT':
        return {'text': text, 'sources': [{'url': u, 'cited': True} for u in srcs] + [{'url': PAGES[9], 'cited': False}]}
    if engine == 'GEMINI':
        return {'text': text, 'sources': [{'url': u} for u in srcs]}
    hosts = rng.sample(['reviewhub.example', 'brandb.example', 'toolguide.example',
                        'branda.example', 'saasradar.example', 'growthdesk.example'], 6)
    organic = [{'position': 0, 'link': '', 'displayedLink': f'https://{h} › page'} for h in hosts]
    if rng.random() < .5:
        organic.insert(rng.randint(2, 6), {'position': 0, 'link': 'https://acmesocial.example/', 'displayedLink': ''})
    for n, o in zip(range(1, len(organic) + 1), organic):
        o['position'] = n
    return {'text': text, 'sources': [], 'aioverview': {'sources': [{'url': u} for u in srcs]}, 'organicResults': organic}


def main():
    rng = random.Random(7)
    cfg = json.load(open(os.path.join(ROOT, 'config.example.json'), encoding='utf-8'))
    tmp = tempfile.mkdtemp(prefix='answercheck-sample-')
    try:
        run = 'sample'
        for p in cfg['prompts']:
            for e in cfg['engines']:
                for r in range(1, cfg['runs_per_prompt'] + 1):
                    text, srcs = answer(rng, e, p)
                    d = {'response': response(e, text, srcs, rng), '_meta': {'prompt': p, 'engine': e, 'run': r}}
                    path = os.path.join(tmp, 'raw', run, slug(p), f'{e}_r{r}.json')
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    json.dump(d, open(path, 'w', encoding='utf-8'))
        cache = os.path.join(tmp, 'cache', 'pages')
        os.makedirs(cache)
        for i, u in zip(range(len(PAGES)), PAGES):
            if i == 7:
                body = 'short page'  # too short to read: shows the "could not read" status
            else:
                filler = 'an invented comparison of social media tools written only for this sample report. ' * 25
                body = filler + ' '.join(b.lower() for b in PAGE_BRANDS.get(i, []))
            open(os.path.join(cache, hashlib.md5(u.encode()).hexdigest() + '.txt'), 'w', encoding='utf-8').write(body)
        os.makedirs(os.path.join(tmp, 'gsc'))
        with open(os.path.join(tmp, 'gsc', 'Queries.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['Top queries', 'Last 3 months Clicks', 'Previous 3 months Clicks', 'Last 3 months Impressions',
                        'Previous 3 months Impressions', 'Last 3 months Position', 'Previous 3 months Position'])
            w.writerow(['social media scheduler for agencies', 120, 210, 5400, 5200, 4.1, 4.3])
            w.writerow(['what is a social inbox', 40, 95, 3100, 3300, 2.0, 2.2])
            w.writerow(['acme social pricing', 300, 310, 1200, 1150, 1.0, 1.0])
            w.writerow(['bulk schedule instagram posts', 22, 60, 2600, 2500, 6.4, 6.0])

        out = analyse.analyse(run, cfg, root=tmp, fetch=True)
        out['summary']['note'] = NOTE
        json.dump(out, open(os.path.join(EX, 'sample-results.json'), 'w', encoding='utf-8'), indent=1)
        open(os.path.join(EX, 'sample-report.html'), 'w', encoding='utf-8').write(report.build(out))
        print(json.dumps(out['summary'], indent=1))
        print('wrote examples/sample-results.json and examples/sample-report.html')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
