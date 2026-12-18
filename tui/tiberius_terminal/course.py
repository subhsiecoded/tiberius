import json
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def load() -> dict:
    try:
        text = resources.files("tiberius_terminal").joinpath("data/course.json").read_text(encoding="utf-8")
        data = json.loads(text)
    except (FileNotFoundError, OSError, ValueError):
        data = {"modules": [], "stats": {}}
    for m_index, module in enumerate(data.get("modules") or [], 1):
        module["number"] = m_index
        for l_index, lesson in enumerate(module.get("lessons") or [], 1):
            lesson["module"] = module["id"]
            lesson["number"] = l_index
            lesson["code"] = f"{m_index}.{l_index}"
    return data


def modules() -> list[dict]:
    return load().get("modules") or []


def lessons() -> list[dict]:
    return [lesson for module in modules() for lesson in module.get("lessons") or []]


def lesson(lesson_id: str) -> dict | None:
    return next((x for x in lessons() if x["id"] == lesson_id), None)


def module(module_id: str) -> dict | None:
    return next((m for m in modules() if m["id"] == module_id), None)


def neighbour(lesson_id: str | None, step: int) -> dict | None:
    items = lessons()
    if not items:
        return None
    ids = [x["id"] for x in items]
    if lesson_id not in ids:
        return items[0] if step > 0 else items[-1]
    i = ids.index(lesson_id) + step
    return items[i] if 0 <= i < len(items) else None


def progress(done: set[str] | list[str]) -> dict:
    done = set(done)
    out = {"lessons": len(lessons()), "done": 0, "modules": {}}
    for m in modules():
        ids = [x["id"] for x in m.get("lessons") or []]
        finished = sum(1 for x in ids if x in done)
        out["modules"][m["id"]] = (finished, len(ids))
        out["done"] += finished
    return out


def next_unread(done: set[str] | list[str]) -> dict | None:
    done = set(done)
    return next((x for x in lessons() if x["id"] not in done), None)
