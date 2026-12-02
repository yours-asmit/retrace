"""STUB provider: a scripted stand-in for the LLM. It is not a model.

It looks up the built-in tasks' answer key and the demo sites' label table, so learning
and repair can be exercised with no key and no cost. It knows nothing about other tasks
or other sites, and its success rate says nothing about how a real model would do.
"""
from demo_sites.labels import LABELS

from .llm import LLMError, Provider, Reply
from .script import fill_in
from .tasks import find_task

DIALOG_BUTTONS = ("Got it", "Yes, continue")
DETOUR = "Press "  # marks steps that are not part of the answer key


class StubProvider(Provider):
    name = "stub"
    model = "scripted stub (no LLM)"

    def complete(self, purpose, system, prompt, schema, context):
        task = find_task(context["template"])
        if not task:
            raise LLMError("Demo mode only knows the 20 built-in tasks. Add an API key to run your own.")
        items = context["page"]["items"]
        return Reply(self.learn(task, context, items) if purpose == "learn" else self.repair(context, items))

    def learn(self, task, context, items):
        detour = self.detour(items, None)
        if context["page"]["dialog"] and detour:
            return detour
        done = [h for h in context["history"] if h["ok"] and not h["intent"].startswith(DETOUR)]
        if len(done) >= len(task.steps):
            return move("done", intent="Task complete", value=context["output"] or "")
        action, label, value = task.steps[len(done)]
        names = [fill_in(label[1:], context["inputs"])] if label[0] == "=" else LABELS[label]
        ref = self.pick(items, names, action)
        if ref is None:
            return self.detour(items, "More actions") or move("fail", intent=f"Cannot see {names[0]}")
        verb = {"click": "Click", "fill": "Fill in", "select": "Choose", "read": "Read"}[action]
        return move(action, ref, fill_in(value, context["inputs"]), f"{verb} {names[0]}")

    def repair(self, context, items):
        step = context["step"]
        if context["page"]["dialog"]:
            return {**(self.detour(items, None) or move("fail")), "fix": "extra_step", "reason": "A dialog is in the way"}
        if context["phase"] == "after":
            return {**move("fail"), "fix": "give_up", "reason": "The stub has no answer for this"}
        wanted = {fill_in(t["name"], context["inputs"]).lower() for t in step["targets"]}
        names = [n for pair in LABELS.values() if wanted & {p.lower() for p in pair} for n in pair]
        ref = self.pick(items, names, step["action"])
        if ref is not None:
            return {**move(step["action"], ref, intent=step["intent"]), "fix": "replace", "reason": "The label changed"}
        menu = self.detour(items, "More actions")
        if menu:
            return {**menu, "fix": "extra_step", "reason": "The control moved into a closed menu"}
        return {**move("fail"), "fix": "give_up", "reason": "Nothing on the page matches"}

    @staticmethod
    def pick(items, names, action):
        names = [n.lower() for n in names]
        for i in items:
            if i["name"].lower() in names and (i["role"] == "text") == (action == "read"):
                return i["ref"]
        return None

    @staticmethod
    def detour(items, menu):
        for i in items:
            if i["role"] == "button" and (i["name"] in DIALOG_BUTTONS if menu is None else i["name"] == menu):
                return move("click", i["ref"], intent=DETOUR + i["name"])
        return None


def move(action, ref="", value="", intent=""):
    return {"action": action, "ref": ref, "value": value, "intent": intent}
