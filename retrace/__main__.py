"""Command line: python -m retrace <command>"""
import argparse
import sys

from . import config, db
from .llm import LLMError


def pairs(items):
    out = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep:
            raise SystemExit(f"'{item}' should look like name=value")
        out[key] = value
    return out


def cmd_serve(_):
    import uvicorn
    from .demo import start_sites
    from .web.app import app
    db.close_interrupted()
    start_sites()
    if config.PUBLIC:
        from demo_sites.app import app as sites
        from .web.public import PublicApp, prune_hourly
        prune_hourly()
        print(f"Retrace is public on port {config.APP_PORT}", flush=True)
        return uvicorn.run(PublicApp(app, sites), host="0.0.0.0", port=config.APP_PORT, log_level="warning")
    print(f"\n  Retrace      http://127.0.0.1:{config.APP_PORT}\n  Demo sites   {config.DEMO_URL}\n", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=config.APP_PORT, log_level="warning")


def cmd_run(a):
    from .demo import run_task, start_sites
    from .engine import execute
    from .tasks import BY_ID
    mode = "learn" if a.learn else "replay" if a.no_repair else "auto"
    inputs = pairs(a.inputs)
    if a.task in BY_ID:
        task = BY_ID[a.task]
        start_sites()
        row = run_task(task, {**task.inputs[0], **inputs}, a.change, mode)
    elif a.url:
        if a.url.startswith(config.DEMO_URL):
            start_sites()
        row = execute(a.task, inputs, a.url, mode=mode)
    else:
        raise SystemExit(f"'{a.task}' is not a built-in task. For your own task, add --url.")
    print(f"Run {row['id']}: {row['kind']} with {row['model'] or 'no LLM'}")
    for s in db.rows("select body from steps where run_id=? order by idx", row["id"]):
        b = s["body"]
        print(f"  {b['kind']:9} {b['intent']}" + (f"  (found by {b['found_by']})" if b.get("found_by") else "") + (f"  - {b['note']}" if b.get("note") else "") + (f", now \"{b['now']}\"" if b.get("now") else ""))
    if row["output"]:
        print(f"Answer: {row['output']}")
    cost = "stub" if row["provider"] == "stub" else f"${row['cost']:.4f}"
    print(f"{row['status'].upper()} in {row['seconds']:.2f}s, {row['llm_calls']} LLM calls ({cost}), {row['repairs']} repairs"
          + (f", checked: {row['verdict']}" if row["verdict"] else ""))
    if row["error"]:
        print(row["error"])
    return int(row["status"] != "done" or row["verdict"] == "wrong")


def cmd_tasks(_):
    from .tasks import TASKS
    for t in TASKS:
        print(f"{t.id:18} {t.template}")


def cmd_scripts(_):
    for s in db.rows("select * from scripts order by updated desc"):
        print(f"{s['id']:4}  v{s['version']}  {len(s['steps'])} steps  {s['template']}  ({s['start_url']})")


def cmd_bench(a):
    from .bench import run
    from .tasks import BY_ID, TASKS
    unknown = set(a.tasks) - set(BY_ID)
    if unknown:
        raise SystemExit(f"Unknown tasks: {', '.join(unknown)}")
    run([BY_ID[t] for t in a.tasks] or TASKS, a.runs, a.provider)


def main():
    p = argparse.ArgumentParser(prog="retrace", description="Learn a browser task once, then replay it without the LLM.")
    sub = p.add_subparsers(required=True)
    sub.add_parser("serve", help="start the app, landing page and demo sites").set_defaults(f=cmd_serve)
    r = sub.add_parser("run", help="run a built-in task by id, or your own task with --url")
    r.add_argument("task", help='task id, or text such as "Save the {product} to the wishlist"')
    r.add_argument("inputs", nargs="*", help="name=value for each {placeholder}")
    r.add_argument("--url", help="page to start on, for your own tasks")
    r.add_argument("--change", action="append", default=[], choices=["rename", "move", "add"], help="change the demo site first")
    r.add_argument("--learn", action="store_true", help="ignore any saved script and learn again")
    r.add_argument("--no-repair", action="store_true", help="replay only, never call the LLM")
    r.set_defaults(f=cmd_run)
    sub.add_parser("tasks", help="list the built-in tasks").set_defaults(f=cmd_tasks)
    sub.add_parser("scripts", help="list saved scripts").set_defaults(f=cmd_scripts)
    b = sub.add_parser("bench", help="compare agent, replay, and replay with repair")
    b.add_argument("tasks", nargs="*", help="task ids (default: all 20)")
    b.add_argument("--runs", type=int, default=10)
    b.add_argument("--provider", choices=["anthropic", "stub"])
    b.set_defaults(f=cmd_bench)
    a = p.parse_args()
    db.init()
    try:
        sys.exit(a.f(a))
    except LLMError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
