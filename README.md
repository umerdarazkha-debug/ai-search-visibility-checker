# AnswerCheck: free AI search visibility checker for ChatGPT, Gemini and Google AI Overviews

AnswerCheck is an open-source AI search visibility checker. It asks ChatGPT, Gemini and Google AI Overviews the same buyer questions several times, then tells you how often each engine mentions your brand, cites your site, and recommends you first. It also flags wrong prices and numbers AI states about you, and lists the pages AI cites that leave you out, so you know where to pitch. It runs on your own machine with plain Python, collects answers through the querying.ai API, and writes one HTML report.

If you work on GEO (generative engine optimization), AEO (answer engine optimization) or LLM SEO and want a free way to track whether ChatGPT recommends your brand, this is for you.

![Sample AnswerCheck report, made with invented data](examples/sample-report.png)

*The screenshot uses made-up data (a fake brand called Acme Social). Download [examples/sample-report.html](examples/sample-report.html) and open it in a browser to see the full page.*

## What you get

- **Mention rate**: the share of answers that name your brand, per engine and per prompt.
- **Citation rate**: how often your own domain shows up in the sources the engine used.
- **Named first**: how often you are the first brand in the answer.
- **Competitor share**: the same mention rate for every competitor you list.
- **Claims to check**: sentences about your brand with a price or a count (for example "supports 6 networks") that doesn't match the facts you put in the config.
- **Pages to pitch**: pages the engines cited for your prompts that never mention you, with the competitors they do name.
- **Google page-1 position** for each prompt (it comes with the AI Overview data at no extra cost).
- **Clicks lost, rank kept** (optional): from a Search Console export, queries that lost clicks while their position held. That pattern usually means an AI Overview is answering the question on the results page.

## Why ask 5 times, not once

AI answers change from one run to the next. Ask ChatGPT "best scheduling tool for agencies" twice and you can get two different lists. A tracker that checks each prompt once can't tell a steady result from a lucky one.

AnswerCheck asks every prompt several times on every engine (5 by default) and reports the rate: "mentioned in 3 of 5 answers" instead of "yes" or "no". The report also counts how many prompt and engine pairs were **mixed**, meaning your brand showed up in some runs and not in others. If that number is high, a one-off check would have told you something different depending on the day you ran it.

## Quick start

You need Python 3.9 or newer and a [querying.ai](https://querying.ai) API key. Nothing else to install: the code uses only the Python standard library.

1. Download this repo (Code > Download ZIP, or `git clone`) and open a terminal in the folder.
2. Save your API key, either as an environment variable:

   ```bash
   export QUERYING_API_KEY=your_key_here
   ```

   or as a line `QUERYING_API_KEY=your_key_here` in `~/.config/querying/env`.
3. Copy the example config and fill in your brand, competitors, prompts and facts:

   ```bash
   cp config.example.json config.json
   ```

4. Check the cost first. This spends nothing:

   ```bash
   python3 run.py --dry
   ```

5. Run it, then analyse the run and build the report. The run folder is named after today's date unless you pass `--date`:

   ```bash
   python3 run.py
   ```

   ```bash
   python3 analyse.py 2026-12-01
   ```

   ```bash
   python3 report.py 2026-12-01
   ```

The report is written to `results/2026-12-01.html`. It is one file with no outside dependencies, so you can email it or drop it in a shared drive. It follows the reader's light or dark mode.

Want to try the report without an API key? `python3 examples/make_sample.py` rebuilds the sample report from invented data.

## Cost per run

querying.ai charges credits per answer, and only for answers that complete:

| Engine | Config name | Credits per answer |
|---|---|---|
| ChatGPT | `CHATGPT` | 1 |
| Gemini | `GEMINI` | 1.25 |
| Google AI Overview (plus page-1 results) | `GOOGLE` | 1.25 |

One prompt asked 5 times on all three engines costs 17.5 credits. So:

- the 5 example prompts: about 88 credits
- 20 prompts: about 350 credits

Check querying.ai for what a credit costs today. `python3 run.py --dry` always prints the exact number before you spend anything. For a cheap first test, run one prompt once on each engine (3.5 credits):

```bash
python3 run.py --prompts 1 --runs 1 --date smoke
```

## Config

`config.json` holds everything about your brand. The example uses a made-up company.

| Key | What to put there |
|---|---|
| `brand.name` | How your brand appears in the report |
| `brand.aliases` | Lowercase spellings to look for in answers (`"acme social"`, `"acmesocial"`) |
| `brand.domains` | Your domains, used to spot citations of your site |
| `competitors` | Each competitor's name and its lowercase spellings or domains |
| `engines` | Any of `CHATGPT`, `GEMINI`, `GOOGLE` |
| `runs_per_prompt` | How many times each prompt is asked (5 is a good default) |
| `country` | Country the engines answer from, for example `US` |
| `prompts` | The questions a buyer would type. Mostly unbranded ones, plus one or two that name you |
| `facts.prices_usd` | Every price you really charge, including sale prices live during the run |
| `facts.counts` | Numbers to check, for example how many networks you support, with the words that follow the number |

**Brand names that are common words.** If you or a competitor has a name like "Square", "Notion" or "Monday", the plain word shows up in normal sentences. List only the forms that clearly mean the brand: the domain, `"**square**"` (bold, as answers often format product names), `"square ("` or `"square:"`. You get fewer false matches, and you might miss a few real ones.

## How it works

1. `run.py` sends every prompt to every engine through the querying.ai API, `runs_per_prompt` times. Each answer is saved as JSON in `raw/<date>/<prompt>/<ENGINE>_r<n>.json`. Tasks that were submitted but not finished are kept in `_pending.json`, so if you stop the script or your laptop sleeps, running the same command again collects them without paying twice.
2. `analyse.py` reads the saved answers and looks for your brand and each competitor by plain text matching. It records where each brand first appears to work out who was named first, checks the cited sources against your domains, and compares any price or count next to your name with your facts. It then fetches the cited pages (cached in `cache/pages/`) to see which ones never mention you. Everything lands in `results/<date>.json`.
3. `report.py` turns that JSON into the HTML report.

### Optional: Search Console "clicks lost, rank kept"

1. In Search Console open **Performance > Search results** for your site.
2. Click **Date > Compare**, pick two periods (for example the last 3 months against the previous 3) and apply.
3. Turn on **Total clicks**, **Total impressions** and **Average position**.
4. **Export > Download CSV**, unzip it, and copy `Queries.csv` into a `gsc/` folder next to the scripts.

`analyse.py` then lists queries that lost at least 25% of their clicks (from at least 20) while the average position moved less than one place.

## Limits

- Brand detection is text matching, not language understanding. "Acme Social is not a good fit" still counts as a mention. Read the sample text in `results/<date>.json` when a number looks odd.
- The claim check only knows prices in US dollars and the counts you configure. It skips sentences that name a competitor too, because it can't tell which brand the number belongs to. Treat every flag as "check this", not as proof.
- Some sites block simple page fetchers or need JavaScript (Reddit, YouTube, LinkedIn and others). Their cited pages show as "could not read" in the outreach list.
- Answers depend on the engine's model, the country and the day. Compare runs made with the same config, a week or more apart, rather than reading a single run as the truth.
- ChatGPT, Gemini and Google AI Overview are the engines this was tested on. querying.ai lists more engines; they may work with `--engines`, but they are untested here.
- Results come from querying.ai, not from the engines' own APIs, so you are relying on how that service collects answers.

## FAQ

### How do I check if ChatGPT mentions my brand?

Put the questions your buyers ask into `config.json` (for example "best invoicing tool for freelancers"), add your brand name and its spellings, and run AnswerCheck. The report shows the share of ChatGPT answers that mention you, how often you were named first, and which competitors showed up instead. Asking each question several times matters, because one answer can be a fluke.

### How do I track Google AI Overview citations?

Add `GOOGLE` to `engines`. For each prompt, AnswerCheck records the sources listed in the AI Overview and marks whether your domain is one of them. The report's "cited" tag and the citation rate per engine show how often that happens. You also get your page-1 position for the same query, so you can see whether ranking on page 1 actually gets you into the Overview.

### Is there a free alternative to paid AI visibility tools?

AnswerCheck is free and MIT licensed. The only cost is the querying.ai credits for the answers it collects (about 350 credits for 20 prompts on three engines, 5 runs each). There's no dashboard subscription and no seat price. Your prompts go to querying.ai to get the answers, and the cited pages are fetched to check them; the answers, results and report are saved as files on your computer.

### How do I find out what AI gets wrong about my brand?

Fill in `facts.prices_usd` with your real prices and `facts.counts` with numbers like supported integrations. Any answer that pairs your brand with a different price or count lands in "Claims to check", with the exact sentence and the engine it came from.

### How do I get mentioned in ChatGPT and AI Overview answers?

The engines lean on the pages they cite. Start with the "Pages to pitch" list: pages cited for your prompts that name your competitors and not you. Getting added to those pages, and making sure your own pages state your prices and features plainly, is the most direct thing you can do. Run AnswerCheck again a few weeks later to see whether your rates moved.

### Can I track several brands or clients?

Make one config file per brand and pass it with `--config` to both `run.py` and `analyse.py`. Use a different `--date` (run name) for each, for example `--date client-a-2026-12`.

## Files

| File | What it does |
|---|---|
| `run.py` | Collects answers from querying.ai (resumable, `--dry` for cost) |
| `analyse.py` | Turns one run into `results/<run>.json` |
| `report.py` | Turns the results into one HTML report |
| `config.example.json` | Sample config with a made-up brand |
| `examples/` | Sample report, sample results and the script that builds them from invented data |

`raw/`, `results/`, `cache/` and `gsc/` are created as you go and are ignored by git, so your answers and Search Console data stay local.

## Credits

Answer data comes from the [querying.ai](https://querying.ai) API. AnswerCheck is not affiliated with OpenAI, Google or querying.ai.

## Who made this

Built by [Umer Daraz Khan](https://umerdarazkha-debug.github.io/), an SEO and AI search consultant. If you'd like me to check how ChatGPT, Gemini, Perplexity and Google AI Overviews describe your business, see the [AI Search Visibility Audit](https://umerdarazkha-debug.github.io/#audit).

## License

MIT. See [LICENSE](LICENSE).
