"""Benchmark: agent alone vs replay alone vs replay with repair.

Every task is run several times. The page starts in its original form, then gets renamed,
moved and added elements. All three arms share run 1, where the agent does the task for the
first time, and each arm is charged for it. Repairs are charged to the arm that makes them.
"""
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import sync_playwright

from . import config, db, demo
from .engine import create_run
from .llm import get_provider

ARMS = {"agent": "Agent alone", "replay": "Replay alone", "repair": "Replay with repair"}


def schedule(runs):
    """Which page changes each run sees, for example 4 original runs, then 2 of each change."""
    each = 2 if runs >= 8 else 1
    if runs < 5:
        raise SystemExit("Use at least 5 runs so that every page change is covered.")
    return [[]] * (runs - 3 * each) + [[c] for c in ("rename", "move", "add") for _ in range(each)]


def bench_task(task, plan, provider_name):
    """All runs of one task, in one browser. Returns a list of result rows."""
    provider = get_provider(provider_name)
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch()

        def go(arm, n, mode, script=None):
            changes, inputs = plan[n], task.inputs[n % len(task.inputs)]
            run_id = create_run(task.template, inputs, task.start_url, f"bench:{arm}", changes)
            r = demo.run_task(task, inputs, changes, mode, run_id=run_id, provider=provider,
                              script=script, save=False, browser=browser)
            outcome = "stopped" if r["status"] == "failed" else r["verdict"]
            return r, {"task": task.id, "arm": arm, "run": n + 1, "changes": changes, "kind": r["kind"], "outcome": outcome,
                       "error": r["error"], "seconds": round(r["seconds"], 3), "cost": r["cost"], "repairs": r["repairs"],
                       "llm_calls": r["llm_calls"], "tokens_in": r["tokens_in"], "tokens_out": r["tokens_out"]}

        first, shared = go("agent", 0, "learn")
        rows += [{**shared, "arm": arm} for arm in ARMS]
        for n in range(1, len(plan)):
            rows.append(go("agent", n, "learn")[1])
        for arm, mode in (("replay", "replay"), ("repair", "auto")):
            script = first["steps"] and {"steps": first["steps"]}
            for n in range(1, len(plan)):
                # No script yet means the first attempt failed, so this arm has to learn now.
                r, row = go(arm, n, mode if script else "learn", script)
                rows.append(row)
                if r["steps"]:
                    script = {"steps": r["steps"]}
        browser.close()
    return rows


def summarise(rows):
    out = {}
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        changed = [r for r in mine if r["changes"]]
        correct = sum(r["outcome"] == "correct" for r in mine)
        cost = sum(r["cost"] for r in mine)
        out[arm] = {
            "name": ARMS[arm], "runs": len(mine), "correct": correct,
            "wrong": sum(r["outcome"] == "wrong" for r in mine), "stopped": sum(r["outcome"] == "stopped" for r in mine),
            "changed_runs": len(changed), "changed_correct": sum(r["outcome"] == "correct" for r in changed),
            "cost": cost, "cost_per_run": cost / len(mine), "cost_per_correct": cost / correct if correct else None,
            "llm_calls": sum(r["llm_calls"] for r in mine), "repairs": sum(r["repairs"] for r in mine),
            "seconds_mean": statistics.mean(r["seconds"] for r in mine), "seconds_median": statistics.median(r["seconds"] for r in mine)}
    return out


def markdown(report):
    stub = report["stub"]
    lines = [f"# Retrace benchmark, {report['date']}", ""]
    if stub:
        lines += ["**STUB RUN. Not a result.** No LLM was used, so this only shows that the benchmark works. "
                  "Success, time and cost here say nothing about a real model.", ""]
    lines += [f"Model: {report['model']}. {report['tasks']} tasks, {report['runs_per_task']} runs each. "
              "Cost includes the first (learning) run and all repairs.", "",
              "| | Correct | Finished but wrong | Stopped | Correct on changed pages | Cost per run | Cost per correct run | Mean time | LLM calls |",
              "|---|---|---|---|---|---|---|---|---|"]
    money = lambda v: "stub" if stub else "n/a" if v is None else f"${v:.4f}"
    for a in report["summary"].values():
        lines.append(f"| {a['name']} | {a['correct']}/{a['runs']} | {a['wrong']} | {a['stopped']} | {a['changed_correct']}/{a['changed_runs']} | "
                     f"{money(a['cost_per_run'])} | {money(a['cost_per_correct'])} | {a['seconds_mean']:.2f}s | {a['llm_calls']} |")
    return "\n".join(lines) + "\n"


def run(tasks, runs=10, provider_name=None, workers=3):
    provider = get_provider(provider_name)
    stub = provider.name == "stub"
    plan = schedule(runs)
    print(f"{'STUB RUN, not a result. ' if stub else ''}{len(tasks)} tasks x {runs} runs x 3 arms with {provider.model}", flush=True)
    demo.start_sites()
    rows = []
    with ThreadPoolExecutor(workers) as pool:
        for task, part in zip(tasks, pool.map(lambda t: bench_task(t, plan, provider.name), tasks)):
            rows += part
            print(f"  {task.id:18}" + "  ".join(f"{arm} {sum(r['outcome'] == 'correct' for r in part if r['arm'] == arm)}/{runs}" for arm in ARMS), flush=True)
    capped = [r for r in rows if "Spending cap" in (r["error"] or "")]
    report = {"stub": stub, "complete": not capped, "provider": provider.name, "model": provider.model,
              "date": time.strftime("%Y-%m-%d %H:%M"), "tasks": len(tasks), "runs_per_task": runs,
              "summary": summarise(rows), "rows": rows}
    config.RESULTS.mkdir(exist_ok=True)
    path = config.RESULTS / f"{'stub' if stub else 'benchmark'}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, indent=1))
    path.with_suffix(".md").write_text(markdown(report))
    print("\n" + markdown(report) + (f"\n{len(capped)} runs hit the spending cap, so this report is incomplete.\n" if capped else "") + f"\nSaved to {path}")
    return report


def latest():
    """The newest complete benchmark that used a real model over all tasks, if there is one."""
    from .tasks import TASKS
    for path in sorted(config.RESULTS.glob("benchmark-*.json"), reverse=True):
        report = json.loads(path.read_text())
        if not report["stub"] and report["complete"] and report["tasks"] == len(TASKS):
            return report
    return None


def published():
    """What the site shows: the newest full benchmark, or else the small real-model trial that ships with the app."""
    report = latest() or json.loads((config.ROOT / "retrace" / "trial.json").read_text())
    agent, repair = report["summary"]["agent"], report["summary"]["repair"]
    return {**report, "saved": {k: round(100 * (1 - repair[k] / agent[k])) for k in ("cost_per_run", "llm_calls", "seconds_mean")}}
