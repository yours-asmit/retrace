"""Scripts: what gets recorded, and how inputs are swapped for {placeholders}."""
import hashlib
import re
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

PLACEHOLDER = re.compile(r"\{(\w+)\}")


def names_in(template):
    return list(dict.fromkeys(PLACEHOLDER.findall(template)))


def fill_in(text, inputs):
    return PLACEHOLDER.sub(lambda m: str(inputs.get(m[1], m[0])), text or "")


def generalise(text, inputs, exact=False):
    """Replace input values in recorded text with {placeholders}, longest value first."""
    for name, value in sorted(inputs.items(), key=lambda kv: -len(str(kv[1]))):
        value = str(value)
        if text == value:
            return f"{{{name}}}"
        # Short values ("2") turn up by coincidence, so they only count as a whole match.
        if not exact and len(value) >= 3:
            text = re.sub(rf"(?<![\w{{]){re.escape(value)}(?!\w)", f"{{{name}}}", text, flags=re.I)
    return text


def clean_url(url):
    """The demo sites carry run state in ?world=, which is not part of the task."""
    p = urlsplit(url)
    query = urlencode([(k, v) for k, v in parse_qsl(p.query) if k != "world"])
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip("/"), query, ""))


def script_key(template, start_url):
    return hashlib.sha256(f"{clean_url(start_url)}\n{' '.join(template.split()).lower()}".encode()).hexdigest()[:16]


def target(desc, inputs):
    """Turn a described element into something that still makes sense with other inputs."""
    context = desc["context"]
    if context:
        general = generalise(context["text"], inputs)
        held = PLACEHOLDER.search(general)
        context = {"kind": context["kind"], "key": held[0] if held else context["head"]}
    return {**desc, "name": generalise(desc["name"], inputs), "context": context}


def fill_target(t, inputs):
    context = t["context"] and {**t["context"], "key": fill_in(t["context"]["key"], inputs)}
    return {**t, "name": fill_in(t["name"], inputs), "context": context}


def _path(url, inputs):
    parts = []
    for part in unquote(urlsplit(url).path).split("/"):
        general = generalise(part, inputs)
        parts.append("*" if general == part and re.search(r"\d", part) else general)
    return "/".join(parts)


def expectation(state, inputs):
    """The outcome to look for next time: where we are, what kind of message shows, and
    which inputs the page echoes back. Wording is ignored so copy edits don't break it."""
    status = state["status"]
    return {
        "path": _path(state["url"], inputs),
        "dialog": state["dialog"],
        "heading": PLACEHOLDER.findall(generalise(state["heading"], inputs)),
        "status": status and {"kind": status["kind"], "has": PLACEHOLDER.findall(generalise(status["text"], inputs))},
    }


def mismatch(expects, state, inputs):
    """None if any recorded outcome matches the page, otherwise why the newest one does not."""
    reasons = [_mismatch(e, state, inputs) for e in expects]
    return None if not reasons or None in reasons else reasons[0]


def _mismatch(e, state, inputs):
    path = unquote(urlsplit(state["url"]).path)
    pattern = "[^/]+".join(re.escape(fill_in(p, inputs)) for p in e["path"].split("*"))
    if state["dialog"] != e["dialog"]:
        return "an unexpected dialog is open" if state["dialog"] else "the expected dialog did not open"
    if not re.fullmatch(pattern, path, re.I):
        return f"expected to reach {fill_in(e['path'], inputs)} but the page is {path}"
    for name in e["heading"]:
        if str(inputs[name]).lower() not in state["heading"].lower():
            return f"the page heading does not mention '{inputs[name]}'"
    status = state["status"]
    if e["status"]:
        if not status:
            return "the expected confirmation message did not appear"
        if status["kind"] != e["status"]["kind"]:
            return f"the page shows a different kind of message: {status['text']}"
        for name in e["status"]["has"]:
            if str(inputs[name]).lower() not in status["text"].lower():
                return f"the message does not mention '{inputs[name]}': {status['text']}"
    elif status and status["kind"] == "alert":
        return f"the page shows an error: {status['text']}"
    return None
