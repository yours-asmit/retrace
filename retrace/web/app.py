"""Landing page and web app. It binds to 127.0.0.1 and checks the Host header, unless public mode is on."""
import contextvars
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .. import bench, config, db, demo
from ..engine import create_run, execute
from ..llm import LLMError, get_provider
from ..script import fill_in, names_in, script_key
from ..tasks import BY_ID, TASKS
from . import public

HERE = Path(__file__).parent
db.init()
app = FastAPI(title="Retrace", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[
    "127.0.0.1", "localhost", "testserver", *(config.PUBLIC_HOSTS + ["healthcheck.railway.app"] if config.PUBLIC else [])])
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
app.mount("/products", StaticFiles(directory=config.ROOT / "demo_sites" / "static" / "products"), name="products")
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.filters["ago"] = lambda t: ago(time.time() - t)
templates.env.filters["fill"] = lambda text, inputs: fill_in(text, inputs or {})

USER_RUNS = "mode not like 'bench:%'"


def ago(s):
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = int(s // size)
            return f"{n} {unit}{'s' if n > 1 else ''} ago"
    return "just now"


def status():
    """Which provider is active, in a form the pages can show."""
    try:
        p = get_provider()
    except LLMError as e:
        return {"stub": False, "ready": False, "problem": str(e), "model": os.environ.get("RETRACE_MODEL", "")}
    if p.name == "stub":
        return {"stub": True, "ready": True, "model": p.model}
    return {"stub": False, "ready": True, "model": p.model, "cap": p.max_spend, "spent": db.spent(p.name)}


def render(request, name, **ctx):
    return templates.TemplateResponse(request, name, {
        "provider": status(), "public": config.PUBLIC, "demo_url": "/demo" if config.PUBLIC else config.DEMO_URL, **ctx})


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    return render(request, "landing.html", report=bench.published(), task_count=len(TASKS))


@app.get("/app", response_class=HTMLResponse)
def home(request: Request):
    scripts = db.rows("select * from scripts order by updated desc")
    learned = {s["key"]: s["id"] for s in scripts}
    tasks = [{"id": t.id, "site": t.site, "template": t.template, "inputs": t.inputs[0], "other": t.inputs[1],
              "script": learned.get(script_key(t.template, t.start_url))} for t in TASKS]
    runs = db.rows(f"select * from runs where {USER_RUNS} order by id desc limit 12")
    return render(request, "home.html", tasks=tasks, scripts=scripts, runs=runs)


@app.get("/app/runs/{run_id}", response_class=HTMLResponse)
def run_page(request: Request, run_id: int):
    run = db.one("select * from runs where id=?", run_id)
    if not run:
        raise HTTPException(404, "No such run")
    task = next((t for t in TASKS if t.template == run["template"] and t.start_url == run["start_url"]), None)
    return render(request, "run.html", run=run, task=task)


@app.get("/app/scripts/{script_id}", response_class=HTMLResponse)
def script_page(request: Request, script_id: int):
    script = db.one("select * from scripts where id=?", script_id)
    if not script:
        raise HTTPException(404, "No such script")
    task = next((t for t in TASKS if t.template == script["template"] and t.start_url == script["start_url"]), None)
    return render(request, "script.html", script=script, names=names_in(script["template"]), task=task,
                  versions=db.rows("select * from versions where script_id=? order by version desc", script_id),
                  runs=db.rows(f"select * from runs where script_id=? and {USER_RUNS} order by id desc limit 10", script_id))


@app.get("/app/benchmark", response_class=HTMLResponse)
def benchmark_page(request: Request):
    return render(request, "benchmark.html", report=bench.published(), task_count=len(TASKS))


# ---- API ------------------------------------------------------------------------

class NewRun(BaseModel):
    task_id: str | None = None
    template: str = Field("", max_length=2000)
    url: str = Field("", max_length=2000)
    inputs: dict[str, str] = {}
    changes: list[str] = []
    mode: str = "auto"


@app.post("/api/runs")
def start_run(body: NewRun, request: Request):
    if body.mode not in ("auto", "learn", "replay"):
        raise HTTPException(422, "Unknown mode")
    if set(body.changes) - {"rename", "move", "add"}:
        raise HTTPException(422, "Unknown page change")
    task = BY_ID.get(body.task_id) if body.task_id else None
    if body.task_id and not task:
        raise HTTPException(404, "Unknown task")
    if config.PUBLIC and not task:
        raise HTTPException(403, "This demo only runs the built-in tasks. Run Retrace yourself to use your own.")
    if any(len(v) > 500 for v in body.inputs.values()):
        raise HTTPException(422, "Keep each input under 500 characters")
    template, url = (task.template, task.start_url) if task else (" ".join(body.template.split()), body.url.strip())
    if not template:
        raise HTTPException(422, "Describe the task first")
    if not url.startswith(("http://", "https://")):
        raise HTTPException(422, "The starting page needs a full address, such as https://example.com")
    missing = [n for n in names_in(template) if not body.inputs.get(n, "").strip()]
    if missing:
        raise HTTPException(422, f"Fill in: {', '.join(missing)}")
    inputs = {n: body.inputs[n].strip() for n in names_in(template)}
    visitor = request.state.visitor if config.PUBLIC else None
    problem = visitor and public.claim(visitor)
    if problem:
        raise HTTPException(429, problem)
    try:
        run_id = create_run(template, inputs, url, body.mode, body.changes if task else [])
    except Exception:
        public.release(visitor)
        raise

    def work():
        try:
            if task:
                demo.run_task(task, inputs, body.changes, body.mode, run_id=run_id, shots=True)
            else:
                execute(template, inputs, url, mode=body.mode, run_id=run_id, shots=True)
        except Exception as e:  # the page is polling this run, so it must always reach an end state
            db.update("runs", run_id, status="failed", error="Something went wrong" if config.PUBLIC else f"Unexpected error: {e}")
            raise
        finally:
            public.release(visitor)

    # The thread keeps this request's context, which says whose data folder to use.
    threading.Thread(target=contextvars.copy_context().run, args=(work,), daemon=True).start()
    return {"id": run_id}


@app.get("/api/runs/{run_id}")
def get_run(run_id: int):
    run = db.one("select * from runs where id=?", run_id)
    if not run:
        raise HTTPException(404)
    run["steps"] = [s["body"] for s in db.rows("select body from steps where run_id=? order by idx", run_id)]
    folder = db.home() / "runs" / str(run_id)
    run["shots"] = len(list(folder.glob("*.jpg"))) if folder.exists() else 0
    return run


@app.get("/files/{path:path}")
def run_file(path: str):
    root = (db.home() / "runs").resolve()
    file = (root / path).resolve()
    if not file.is_relative_to(root) or not file.is_file():
        raise HTTPException(404)
    return FileResponse(file, headers={"Cache-Control": "no-store"})


@app.delete("/api/scripts/{script_id}")
def remove_script(script_id: int):
    db.delete_script(script_id)
    return {"ok": True}
