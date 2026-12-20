# Retrace

Teach a browser task once with an LLM, then replay it without one. When the page changes, only the broken step goes back to the LLM, and the script is patched.

## Run it

```bash
./retrace.sh
```

This needs Python 3.10 or newer. The first run creates a virtual environment, installs dependencies and downloads Chromium if Playwright doesn't have it. Then open:

- http://127.0.0.1:8100 for the landing page and app
- http://127.0.0.1:8110 for the three demo sites

Without an API key, Retrace runs in **demo mode**. A scripted stub stands in for the LLM, so you can learn, replay, break and repair the 20 built-in tasks for free. The stub reads from an answer key. It isn't a model, and its results say nothing about how a real one would do.

### Use a real LLM

Copy `.env.example` to `.env` and fill in `ANTHROPIC_API_KEY` and `RETRACE_MAX_SPEND_USD`. Paid calls are refused until a cap is set, and refused again when the recorded total would pass it. To use another provider, add a class with a `complete` method in `retrace/llm.py`.

With a key, you can run your own tasks on any site. Put the parts that change in braces:

```bash
./retrace.sh run "Save the {product} to the wishlist" --url http://127.0.0.1:8110/shop "product=Trail Mug"
```

## How it works

1. **Learn** (`engine.py`): the LLM sees the page as a short list of elements and picks one action at a time.
2. **Record** (`script.py`, `page.js`): each step keeps several ways to find its element, the surrounding row or section, and the outcome to expect. Input values become `{placeholders}`.
3. **Replay** (`engine.py`): steps run with no LLM calls. An element is used only if exactly one candidate fits, and each outcome is checked.
4. **Repair** (`engine.py`): the failed step and the current page go to the LLM, which can point to a new element, add a step, accept the new outcome, or give up. Old locators are kept, so the script still works on the old page.

| Path | What it holds |
|---|---|
| `retrace/browser.py`, `page.js` | Playwright wrapper, page snapshot and element matching |
| `retrace/llm.py`, `stub.py` | Provider interface, prices, cost log, spending cap, stub |
| `retrace/tasks.py` | The 20 tasks and their checks |
| `retrace/bench.py` | Benchmark |
| `retrace/web/` | App and landing page |
| `demo_sites/` | Shop, invoices and CRM, with switchable page changes. Product photos are rendered by `render_products.py` |
| `data/` (git-ignored) | SQLite database, screenshots, downloads |

## Put it online

`RETRACE_PUBLIC=1` makes the app safe to share. Each visitor gets private runs, scripts and demo sites, which are deleted within about a day. Only the 20 built-in tasks work, so nobody can point your server at another website, and runs are queued and limited.

The `Dockerfile` works on Railway as it is:

```bash
railway up
```

The container has no API key, so it uses the scripted stub and says so. If you add `ANTHROPIC_API_KEY`, `RETRACE_PROVIDER` and `RETRACE_MAX_SPEND_USD` in Railway, visitors spend your money up to the cap. The container's disk is wiped on every deploy, and the recorded total starts again with it, so set a limit in the Anthropic Console too.

## Benchmark

### Trial results

A small trial with Claude Opus 5.5 on 20 December 2026: 3 tasks, 5 runs each, so 15 runs per method and 45 in all. In 9 of each 15 runs, the page had changed.

| | Correct | Finished but wrong | Stopped | Correct on changed pages | Cost per run | Mean time | LLM calls |
|---|---|---|---|---|---|---|---|
| Agent alone | 15/15 | 0 | 0 | 9/9 | $0.0292 | 6.88s | 89 |
| Replay alone | 8/15 | 0 | 7 | 2/9 | $0.0056 | 1.79s | 17 |
| Replay with repair | 15/15 | 0 | 0 | 9/9 | $0.0099 | 3.26s | 28 |

Compared with the agent alone, replay with repair cost 66% less per run, made 69% fewer LLM calls and took 53% less time on average. That includes the first learning run and all 11 repairs.

**This is a small sample.** The full 20-task benchmark has not been run with a real model yet, so these figures may change. Every run is in [`retrace/trial.json`](retrace/trial.json), and the site shows this trial until a full benchmark replaces it.

### The full benchmark

```bash
./retrace.sh bench
```

It runs 20 tasks 10 times each: 4 on the original page, then 2 each with renamed, moved and added elements. It compares the agent alone, replay alone, and replay with repair.

- Every arm is charged for the first learning run, and repairs count towards cost.
- A run is correct only if the site's whole data set matches what the task should have produced. The agent's own claim of success is ignored.
- Runs that finish with the wrong result are counted separately from runs that stop.

Try a few tasks first to see what it costs, for example `./retrace.sh bench shop-order inv-void crm-stage`. Reports go to `results/`. Stub reports are named `stub-*` and never appear in the app.

The sites and the page changes were written for this project, so results show how the approach behaves on them, not on the open web.

## Tests

```bash
tests/run.sh
```

## Limits

- One tab, no iframes, and no login handling. A task stops if it leaves the site it started on.
- A script is saved when the agent says it is finished. On your own sites, check the first run yourself.
- Inputs, screenshots and downloads are stored unencrypted in `data/`, so don't use passwords as inputs.
- The app has no accounts. It only listens on this computer unless public mode is on.
