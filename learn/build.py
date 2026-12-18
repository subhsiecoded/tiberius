import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
COURSE_DIR = ROOT / "course"
TUI_OUT = REPO / "tui" / "tiberius_terminal" / "data"
WEB_OUT = REPO / "web" / "lib" / "learn"

sys.path.insert(0, str(REPO / "tui"))
from tiberius_terminal import glossary  # noqa: E402

LEVELS = ("Beginner", "Intermediate", "Advanced")


class CourseError(ValueError):
    pass


def _meta(lines: list[str], i: int) -> tuple[dict, int]:
    meta = {}
    while i < len(lines) and re.match(r"^[a-z]+:\s", lines[i]):
        key, value = lines[i].split(":", 1)
        meta[key.strip()] = value.strip()
        i += 1
    return meta, i


def _blocks(text_lines: list[str], where: str) -> list[dict]:
    blocks, para, i = [], [], 0

    def flush():
        if para:
            blocks.append({"p": " ".join(s.strip() for s in para)})
            para.clear()

    while i < len(text_lines):
        line = text_lines[i].rstrip()
        if not line.strip():
            flush()
            i += 1
            continue
        if line.startswith("|"):
            flush()
            rows = []
            while i < len(text_lines) and text_lines[i].startswith("|"):
                cells = [c.strip() for c in text_lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            if len({len(r) for r in rows}) != 1:
                raise CourseError(f"{where}: table rows have different lengths")
            blocks.append({"table": rows})
            continue
        if re.match(r"^- ", line):
            flush()
            items = []
            while i < len(text_lines) and re.match(r"^- ", text_lines[i]):
                items.append(text_lines[i][2:].strip())
                i += 1
            blocks.append({"ul": items})
            continue
        if re.match(r"^\d+\. ", line):
            flush()
            items = []
            while i < len(text_lines) and re.match(r"^\d+\. ", text_lines[i]):
                items.append(re.sub(r"^\d+\.\s+", "", text_lines[i]).strip())
                i += 1
            blocks.append({"ol": items})
            continue
        para.append(line)
        i += 1
    flush()
    return blocks


def _quiz(lines: list[str], where: str) -> list[dict]:
    out, cur = [], None
    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("? "):
            cur = {"q": line[2:].strip(), "options": [], "answer": None, "why": ""}
            out.append(cur)
        elif cur is None:
            raise CourseError(f"{where}: quiz text before a question")
        elif line.startswith("* ") or line.startswith("- "):
            if line.startswith("* "):
                if cur["answer"] is not None:
                    raise CourseError(f"{where}: two answers for '{cur['q']}'")
                cur["answer"] = len(cur["options"])
            cur["options"].append(line[2:].strip())
        elif line.startswith("> "):
            cur["why"] = (cur["why"] + " " + line[2:].strip()).strip()
        else:
            raise CourseError(f"{where}: unexpected quiz line: {line}")
    for q in out:
        if q["answer"] is None or len(q["options"]) < 2 or not q["why"]:
            raise CourseError(f"{where}: incomplete question '{q['q']}'")
    return out


def parse_module(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        raise CourseError(f"{path.name}: must start with '# Title'")
    module = {"title": lines[0][2:].strip(), "lessons": []}
    meta, i = _meta(lines, 1)
    module.update(id=meta.get("id"), level=meta.get("level"), summary=meta.get("summary", ""))
    if module["level"] not in LEVELS or not module["id"]:
        raise CourseError(f"{path.name}: needs id and a level of {LEVELS}")
    chunks, cur = [], None
    for line in lines[i:]:
        if line.startswith("## "):
            cur = [line]
            chunks.append(cur)
        elif cur is not None:
            cur.append(line)
    for chunk in chunks:
        title = chunk[0][3:].strip()
        meta, j = _meta(chunk, 1)
        where = f"{path.name} › {title}"
        lesson = {"id": meta.get("id"), "title": title, "minutes": int(meta.get("minutes", 5)),
                  "terms": [t.strip() for t in meta.get("terms", "").split(",") if t.strip()], "sections": [], "quiz": []}
        if not lesson["id"]:
            raise CourseError(f"{where}: missing id")
        sections, heading, buf = [], None, []
        for line in chunk[j:]:
            if line.startswith("### "):
                sections.append((heading, buf))
                heading, buf = line[4:].strip(), []
            else:
                buf.append(line)
        sections.append((heading, buf))
        for heading, body in sections:
            if heading == "Quiz":
                lesson["quiz"] = _quiz(body, where)
            else:
                blocks = _blocks(body, where)
                if blocks:
                    lesson["sections"].append({"heading": heading, "blocks": blocks})
        missing = [t for t in lesson["terms"] if t not in glossary.TERMS]
        if missing:
            raise CourseError(f"{where}: unknown glossary terms {missing}")
        if not lesson["quiz"]:
            raise CourseError(f"{where}: needs a quiz")
        module["lessons"].append(lesson)
    return module


def build() -> dict:
    modules = [parse_module(p) for p in sorted(COURSE_DIR.glob("*.md"))]
    for m_index, module in enumerate(modules, 1):
        module["number"] = m_index
        for l_index, lesson in enumerate(module["lessons"], 1):
            lesson.update(number=l_index, code=f"{m_index}.{l_index}", module=module["id"])
    ids = [lesson["id"] for m in modules for lesson in m["lessons"]] + [m["id"] for m in modules]
    dupes = {x for x in ids if ids.count(x) > 1}
    if dupes:
        raise CourseError(f"duplicate ids {sorted(dupes)}")
    text = json.dumps(modules, ensure_ascii=False)
    if "\u2014" in text:
        raise CourseError("em dash found in course text")
    course = {"version": 1, "modules": modules,
              "stats": {"modules": len(modules), "lessons": sum(len(m["lessons"]) for m in modules),
                        "minutes": sum(lesson["minutes"] for m in modules for lesson in m["lessons"]),
                        "questions": sum(len(lesson["quiz"]) for m in modules for lesson in m["lessons"])}}
    return course


def glossary_json() -> dict:
    return {"categories": glossary.CATEGORIES,
            "terms": [{"key": t.key, "name": t.name, "cat": t.cat, "short": t.short, "body": t.body, "read": t.read, "where": t.where,
                       "related": list(t.related), "aliases": list(t.aliases)} for t in glossary.TERMS.values()]}


def main() -> None:
    course = build()
    terms = glossary_json()
    TUI_OUT.mkdir(parents=True, exist_ok=True)
    WEB_OUT.mkdir(parents=True, exist_ok=True)
    (TUI_OUT / "course.json").write_text(json.dumps(course, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (WEB_OUT / "course.json").write_text(json.dumps(course, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (WEB_OUT / "glossary.json").write_text(json.dumps(terms, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    s = course["stats"]
    print(f"{s['modules']} modules · {s['lessons']} lessons · {s['questions']} quiz questions · ~{s['minutes'] // 60}h {s['minutes'] % 60}m · "
          f"{len(terms['terms'])} glossary terms")


if __name__ == "__main__":
    main()
