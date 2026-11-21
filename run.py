"""AnswerCheck runner: ask every prompt several times on each AI engine through querying.ai.

Usage:
  python3 run.py --dry                      # planned tasks + credit cost, spends nothing
  python3 run.py                            # full run from config.json
  python3 run.py --prompts 1 --runs 1       # smoke test: first prompt, one run per engine
  python3 run.py --config other.json --date 2026-12-01

Answers are saved to raw/<date>/<prompt-slug>/<ENGINE>_r<k>.json. The run is resumable:
saved answers are skipped, and tasks already submitted are kept in raw/<date>/_pending.json
so a re-run collects them instead of paying for them again.

API key: the QUERYING_API_KEY environment variable, or a line QUERYING_API_KEY=... in
~/.config/querying/env.
"""
import argparse, datetime, json, os, re, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = 'https://api.querying.ai/v1/async/task'
# credits per answer (querying.ai price list); CHATGPT, GEMINI and GOOGLE are the engines this tool was tested on
COST = {'CHATGPT': 1, 'GEMINI': 1.25, 'GOOGLE': 1.25, 'PERPLEXITY': 1, 'AIMODE': 1.25}
FIELD = {'GOOGLE': 'query', 'AIMODE': 'query'}  # the others take 'prompt'
DONE = ('COMPLETED', 'FAILED', 'ERROR', 'CANCELLED')
KEY_FILE = os.path.expanduser('~/.config/querying/env')


def api_key():
    k = os.environ.get('QUERYING_API_KEY', '').strip()
    if k:
        return k
    if os.path.exists(KEY_FILE):
        for line in open(KEY_FILE):
            if line.strip().startswith('QUERYING_API_KEY='):
                return line.split('=', 1)[1].strip().strip('"\'')
    raise SystemExit('No API key. Set QUERYING_API_KEY, or put QUERYING_API_KEY=... in ~/.config/querying/env')


def req(method, url, k, body=None):
    r = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                               headers={'Authorization': f'Bearer {k}', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=90) as f:
        return json.load(f)


def slug(q):
    return re.sub(r'[^a-z0-9]+', '-', q.lower()).strip('-')[:80]


def load_config(path):
    path = path if os.path.isabs(path) else os.path.join(HERE, path)
    if not os.path.exists(path):
        raise SystemExit(f'{os.path.basename(path)} not found. Copy config.example.json to config.json and edit it.')
    return json.load(open(path))


def main():
    ap = argparse.ArgumentParser(description='Ask AI engines the same prompts several times.')
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--prompts', type=int, help='only the first N prompts')
    ap.add_argument('--runs', type=int, help='runs per prompt (default from config)')
    ap.add_argument('--engines', help='comma list, default from config')
    ap.add_argument('--date', default=datetime.date.today().isoformat(), help='run folder name')
    ap.add_argument('--wait', type=int, default=60, help='minutes to keep polling (default 60)')
    ap.add_argument('--dry', action='store_true', help='show tasks and cost, spend nothing')
    a = ap.parse_args()

    cfg = load_config(a.config)
    prompts = cfg['prompts'][:a.prompts] if a.prompts else cfg['prompts']
    runs = a.runs or cfg.get('runs_per_prompt', 5)
    engines = [e.strip().upper() for e in (a.engines.split(',') if a.engines else cfg['engines'])]
    base = os.path.join(HERE, 'raw', a.date)

    todo = []
    for p in prompts:
        for e in engines:
            for r in range(1, runs + 1):
                path = os.path.join(base, slug(p), f'{e}_r{r}.json')
                if not os.path.exists(path):
                    todo.append((p, e, r, path))
    cost = sum(COST.get(e, 1.25) for _, e, _, _ in todo)
    print(f'{len(todo)} tasks to run, about {cost:g} credits '
          f'({len(prompts)} prompts x {len(engines)} engines x {runs} runs, saved answers skipped)')
    if a.dry or not todo:
        return

    k = api_key()
    pend_file = os.path.join(base, '_pending.json')
    pending = []
    if os.path.exists(pend_file):  # tasks submitted on an earlier run: collect them, don't pay again
        pending = [tuple(x) for x in json.load(open(pend_file)) if not os.path.exists(x[3])]
        print(f'resuming {len(pending)} submitted tasks')
    have = {x[3] for x in pending}
    for p, e, r, path in todo:
        if path in have:
            continue
        body = {'taskType': e, 'payload': {FIELD.get(e, 'prompt'): p, 'country': cfg.get('country', 'US')}}
        try:
            d = req('POST', API, k, body)
            pending.append((p, e, r, path, d['task']['id']))
        except Exception as ex:
            print('submit failed', e, p, ex)
    os.makedirs(base, exist_ok=True)
    json.dump(pending, open(pend_file, 'w'))
    print(f'{len(pending)} tasks in flight', flush=True)

    t0 = time.time()
    while pending and time.time() - t0 < a.wait * 60:
        time.sleep(8)
        for job in list(pending):
            p, e, r, path, tid = job
            try:
                d = req('GET', f'{API}/{tid}', k)
            except Exception as ex:
                print('poll error', tid, ex)
                continue
            st = d.get('task', {}).get('status')
            if st in DONE:
                pending.remove(job)
                if st == 'COMPLETED':
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    d['_meta'] = {'prompt': p, 'engine': e, 'run': r,
                                  'fetched': datetime.datetime.now().isoformat(timespec='seconds')}
                    json.dump(d, open(path, 'w'), indent=1)
                print(st, e, f'r{r}', p, f'({len(pending)} left)', flush=True)
                if st != 'COMPLETED':
                    print('  ', json.dumps(d)[:300], flush=True)
        json.dump(pending, open(pend_file, 'w'))
    if pending:
        print(f'{len(pending)} tasks still running after {a.wait} min. Run the same command again later: '
              'it collects them without paying again.')


if __name__ == '__main__':
    main()
