import re

from rich import box
from rich.console import Group
from rich.padding import Padding
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from .. import course, glossary, storage
from ..explain import INFO, term_style
from ..fmt import DIM, DOWN, GOLD, MUTED, PAPER, UP, WHITE

LEVEL_STYLE = {"Beginner": UP, "Intermediate": GOLD, "Advanced": DOWN}
BOLD = re.compile(r"\*\*(.+?)\*\*")


def rich_md(text: str, style: str = PAPER) -> Text:
    out = Text(style=style)
    pos = 0
    for m in BOLD.finditer(text):
        out.append(text[pos:m.start()])
        out.append(m.group(1), style=f"bold {WHITE}")
        pos = m.end()
    out.append(text[pos:])
    return out


def _chips(keys) -> Text:
    out = Text()
    for key in keys:
        term = glossary.get(key)
        if not term:
            continue
        if out.plain:
            out.append("  ·  ", style=DIM)
        out.append(term.name, style=term_style(term.name, f"underline {GOLD}", key))
    return out


def bar(done: int, total: int, width: int = 12) -> Text:
    filled = round(width * done / total) if total else 0
    out = Text()
    out.append("█" * filled, style=UP)
    out.append("░" * (width - filled), style=DIM)
    return out


def render_term(term: glossary.Term, ctx: dict | None = None) -> Group:
    from ..explain import term_example
    parts = []
    head = Text()
    head.append(term.name, style=f"bold {WHITE}")
    head.append(f"    {term.cat}", style=MUTED)
    parts += [head, Text(term.short, style=f"bold {GOLD}"), Text(""), Text(term.body, style=PAPER)]
    if term.read:
        parts += [Text(""), Text("How to read it", style=f"bold {PAPER}"), Text(term.read, style=PAPER)]
    example = term_example(term.key, ctx or {})
    if example:
        line = Text()
        line.append("Right now  ", style=f"bold {UP}")
        line.append(example, style=PAPER)
        parts += [Text(""), line]
    if term.where:
        line = Text()
        line.append("Where in tiberius  ", style=f"bold {INFO}")
        line.append(term.where, style=MUTED)
        parts += [Text(""), line]
    lessons = [x for x in course.lessons() if term.key in x.get("terms", [])][:4]
    if lessons:
        line = Text()
        line.append("Taught in  ", style=f"bold {INFO}")
        for i, x in enumerate(lessons):
            if i:
                line.append("  ·  ", style=DIM)
            line.append(f"{x['code']} {x['title']}", style=Style.parse(f"underline {PAPER}") + Style(meta={"lesson": x["id"]}))
        parts += [Text(""), line]
    if term.related:
        parts += [Text(""), Text("Related", style=f"bold {PAPER}"), _chips(term.related)]
    return Group(*parts)


def _block(block: dict):
    if "p" in block:
        return rich_md(block["p"])
    if "ul" in block:
        return Group(*[Padding(Text.assemble(("• ", GOLD), rich_md(item)), (0, 0, 0, 1)) for item in block["ul"]])
    if "ol" in block:
        return Group(*[Padding(Text.assemble((f"{i}. ", GOLD), rich_md(item)), (0, 0, 0, 1)) for i, item in enumerate(block["ol"], 1)])
    if "table" in block:
        rows = block["table"]
        table = Table(box=box.SIMPLE_HEAD, show_edge=False, expand=True, header_style=f"bold {GOLD}", border_style=DIM, pad_edge=False)
        for cell in rows[0]:
            table.add_column(rich_md(cell, f"bold {GOLD}"), overflow="fold")
        for row in rows[1:]:
            table.add_row(*[rich_md(cell) for cell in row])
        return table
    return Text("")


def render_quiz(lesson: dict, answers: dict[int, int]) -> list:
    quiz = lesson.get("quiz") or []
    parts = [Text("Check yourself", style=f"bold {GOLD}")]
    current = next((i for i in range(len(quiz)) if i not in answers), None)
    for i, q in enumerate(quiz):
        parts.append(Text(""))
        parts.append(Text.assemble((f"Q{i + 1}. ", f"bold {GOLD}"), (q["q"], f"bold {PAPER}")))
        chosen = answers.get(i)
        for j, option in enumerate(q["options"]):
            line = Text()
            if chosen is None:
                line.append(f"  {j + 1}  ", style=f"bold #000000 on {GOLD}" if i == current else MUTED)
                line.append(f" {option}", style=PAPER if i == current else MUTED)
            else:
                mark, style = ("✓", UP) if j == q["answer"] else ("✗", DOWN) if j == chosen else (" ", DIM)
                line.append(f"  {mark}  ", style=f"bold {style}")
                line.append(f" {option}", style=style if mark != " " else MUTED)
            parts.append(line)
        if chosen is not None:
            verdict = ("Correct. ", f"bold {UP}") if chosen == q["answer"] else ("Not quite. ", f"bold {DOWN}")
            parts.append(Padding(Text.assemble(verdict, (q["why"], PAPER)), (0, 0, 0, 2)))
        elif i == current:
            parts.append(Text(f"  press 1-{len(q['options'])} to answer", style=DIM))
    if current is None and quiz:
        score = sum(1 for i, q in enumerate(quiz) if answers.get(i) == q["answer"])
        parts += [Text(""), Text.assemble((f"Score {score}/{len(quiz)}", f"bold {UP if score == len(quiz) else GOLD}"),
                                          ("   lesson complete · n next lesson · r retake", MUTED))]
    return parts


def render_lesson(lesson: dict, ctx: dict | None, done: bool, answers: dict[int, int], best: list | None = None) -> Group:
    mod = course.module(lesson["module"]) or {}
    head = Text()
    head.append(f"Module {mod.get('number', '')} · {mod.get('title', '')}", style=MUTED)
    head.append(f"   lesson {lesson['number']} of {len(mod.get('lessons') or [])}", style=DIM)
    head.append(f"   ~{lesson['minutes']} min", style=DIM)
    level = mod.get("level", "")
    head.append(f"   {level}", style=LEVEL_STYLE.get(level, MUTED))
    if done:
        head.append("   ✓ done", style=UP)
        if best:
            head.append(f" ({best[0]}/{best[1]})", style=MUTED)
    parts = [head, Text(f"{lesson['code']}  {lesson['title']}", style=f"bold {WHITE}"), Text("")]
    for section in lesson.get("sections") or []:
        if section.get("heading"):
            parts.append(Text(section["heading"], style=f"bold {INFO if section['heading'] == 'Try it' else GOLD}"))
        for block in section.get("blocks") or []:
            parts += [_block(block), Text("")]
    if lesson.get("terms"):
        parts += [Text("Key terms  (click to open)", style=f"bold {PAPER}"), _chips(lesson["terms"]), Text("")]
    parts += render_quiz(lesson, answers)
    parts.append(Text("\nn next · b previous · m next module · r retake quiz · s search · g glossary", style=DIM))
    return Group(*parts)


def welcome(done: list[str]) -> Group:
    data = course.load()
    stats = data.get("stats") or {}
    prog = course.progress(done)
    parts = [Text("The tiberius stock market course", style=f"bold {WHITE}"), Text(""),
             Text(f"{stats.get('lessons', 0)} lessons in {stats.get('modules', 0)} modules, from what a share is to options Greeks, valuation, "
                  f"backtesting and building your own process. About {round(stats.get('minutes', 0) / 60)} hours of reading, "
                  f"{stats.get('questions', 0)} quiz questions, and a glossary of {len(glossary.TERMS)} terms with live examples.",
                  style=PAPER), Text("")]
    line = Text()
    line.append("Your progress  ", style=f"bold {PAPER}")
    line.append_text(bar(prog["done"], prog["lessons"], 24))
    line.append(f"  {prog['done']}/{prog['lessons']} lessons", style=MUTED)
    parts += [line, Text("")]
    table = Table(box=None, show_header=False, expand=True, padding=(0, 2), pad_edge=False)
    table.add_column(no_wrap=True)
    table.add_column(ratio=1)
    table.add_column(no_wrap=True)
    table.add_column(no_wrap=True)
    for m in course.modules():
        finished, total = prog["modules"].get(m["id"], (0, 0))
        table.add_row(Text(f"{m['number']:>2}", style=GOLD), Text.assemble((m["title"], f"bold {PAPER}"), ("\n" + m.get("summary", ""), MUTED)),
                      Text(m.get("level", ""), style=LEVEL_STYLE.get(m.get("level"), MUTED)),
                      Text.assemble(bar(finished, total, 8), (f" {finished}/{total}", MUTED)))
    parts += [table, Text("")]
    nxt = course.next_unread(done)
    if nxt:
        parts.append(Text.assemble(("Press n to ", MUTED), (f"start {nxt['code']} {nxt['title']}", f"bold {GOLD}"),
                                   (" · s to search · g for the glossary", MUTED)))
    parts.append(Text("Anywhere in tiberius: x switches explain mode on; click any label such as RSI or ROE to see what it means.", style=DIM))
    return Group(*parts)


class LearnView(Horizontal):
    BINDINGS = [
        Binding("n", "step(1)", "Next lesson"),
        Binding("b", "step(-1)", "Previous", show=False),
        Binding("m", "module", "Next module", show=False),
        Binding("s", "search", "Search"),
        Binding("g", "glossary", "Glossary", show=False),
        Binding("r", "retake", "Retake quiz", show=False),
        Binding("1", "answer(0)", show=False), Binding("2", "answer(1)", show=False),
        Binding("3", "answer(2)", show=False), Binding("4", "answer(3)", show=False),
    ]

    def __init__(self, **kwargs):
        super().__init__(id="learn-view", **kwargs)
        self.current: tuple[str, str] | None = None
        ui = storage.load_ui()
        self.read: list[str] = [x for x in ui.get("lessons_read", []) if course.lesson(x)]
        self.scores: dict = ui.get("quiz", {})
        self.answers: dict[str, dict[int, int]] = {}

    def compose(self):
        with Vertical(id="learn-nav") as nav:
            nav.border_title = "COURSE"
            yield Input(placeholder=f"Search {len(course.lessons())} lessons and {len(glossary.TERMS)} terms…", id="learn-search")
            yield OptionList(id="learn-list")
        with VerticalScroll(id="learn-body") as body:
            body.border_title = "LEARN"
            yield Static(welcome(self.read), id="learn-content")

    def on_mount(self) -> None:
        self._fill("")

    def _ctx(self) -> dict:
        getter = getattr(self.app, "learn_context", None)
        return getter() if callable(getter) else {}

    def _fill(self, query: str) -> None:
        options: list = []
        q = query.strip().lower()
        prog = course.progress(self.read)
        if not q:
            options.append(Option(Text.assemble(("OVERVIEW ", f"bold {GOLD}"), (f" {prog['done']}/{prog['lessons']} done", MUTED)), id="home:course"))
        for m in course.modules():
            items = [x for x in m["lessons"] if not q or q in x["title"].lower() or any(q in t for t in x.get("terms", []))]
            if not items:
                continue
            finished, total = prog["modules"].get(m["id"], (0, 0))
            options.append(Option(Text.assemble((f"{m['number']:>2} {m['title'].upper()}", f"bold {GOLD}"), (f"  {finished}/{total}", MUTED),
                                                no_wrap=True, overflow="ellipsis"), disabled=True))
            for x in items:
                label = Text(no_wrap=True, overflow="ellipsis")
                label.append("✓ " if x["id"] in self.read else "  ", style=UP)
                label.append(f"{x['code']:<5} {x['title']}", style=PAPER)
                options.append(Option(label, id=f"lesson:{x['id']}"))
        if q:
            terms = glossary.search(query)
            if terms:
                options.append(Option(Text(f"GLOSSARY  {len(terms)} found", style=f"bold {GOLD}"), disabled=True))
                options += [Option(Text(t.name, style=PAPER), id=f"term:{t.key}") for t in terms]
        else:
            options.append(Option(Text(f"GLOSSARY  {len(glossary.TERMS)} terms", style=f"bold {GOLD}"), id="home:glossary"))
            for cat, terms in glossary.by_category():
                if terms:
                    options.append(Option(Text(f"  {cat}", style=f"bold {MUTED}"), disabled=True))
                    options += [Option(Text(f"    {t.name}", style=PAPER, no_wrap=True, overflow="ellipsis"), id=f"term:{t.key}") for t in terms]
        if not options:
            options.append(Option(Text("No matches - try another word, or ask tiberius AI (F4)", style=MUTED), disabled=True))
        listing = self.query_one(OptionList)
        listing.clear_options()
        listing.add_options(options)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "learn-search":
            self._fill(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "learn-search":
            return
        event.stop()
        self.focus_list()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_id:
            kind, key = event.option_id.split(":", 1)
            self._show(kind, key, sync=False)

    def _save(self) -> None:
        ui = storage.load_ui()
        ui["lessons_read"] = self.read
        ui["quiz"] = self.scores
        storage.save_ui(ui)

    def mark_read(self, lesson_id: str) -> None:
        if lesson_id in self.read:
            return
        self.read.append(lesson_id)
        self._save()
        listing = self.query_one(OptionList)
        keep = listing.highlighted
        self._fill(self.query_one("#learn-search", Input).value)
        if keep is not None and keep < listing.option_count:
            listing.highlighted = keep

    def _show(self, kind: str, key: str, sync: bool = True) -> None:
        self.current = (kind, key)
        self._draw()
        if sync and kind in ("lesson", "term"):
            listing = self.query_one(OptionList)
            index = self._index(f"{kind}:{key}")
            if index is None and self.query_one("#learn-search", Input).value:
                self.query_one("#learn-search", Input).value = ""
                self._fill("")
                index = self._index(f"{kind}:{key}")
            if index is not None:
                listing.highlighted = index
        self.query_one("#learn-body", VerticalScroll).scroll_home(animate=False)

    def _index(self, option_id: str) -> int | None:
        try:
            return self.query_one(OptionList).get_option_index(option_id)
        except Exception:
            return None

    def show_term(self, key: str) -> None:
        if glossary.get(key):
            self._show("term", key)

    def show_lesson(self, lesson_id: str) -> None:
        if course.lesson(lesson_id):
            self._show("lesson", lesson_id)

    def _draw(self) -> None:
        content = self.query_one("#learn-content", Static)
        kind, key = self.current or ("home", "course")
        if kind == "term" and glossary.get(key):
            content.update(render_term(glossary.get(key), self._ctx()))
        elif kind == "lesson" and course.lesson(key):
            content.update(render_lesson(course.lesson(key), self._ctx(), key in self.read, self.answers.get(key, {}), self.scores.get(key)))
        elif kind == "home" and key == "glossary":
            content.update(Group(Text("Glossary", style=f"bold {WHITE}"), Text(""),
                                 Text(f"{len(glossary.TERMS)} terms in {len(glossary.CATEGORIES)} groups. Type in the search box to find any word, "
                                      "or move through the list. Each entry has a plain definition, how to read it, a live example when "
                                      "market data is loaded, where it appears in tiberius and the lessons that teach it.", style=PAPER)))
        else:
            content.update(welcome(self.read))

    def refresh_live(self) -> None:
        if self.current and self.current[0] == "term":
            self._draw()

    def action_answer(self, choice: int) -> None:
        if not self.current or self.current[0] != "lesson":
            return
        lesson = course.lesson(self.current[1])
        quiz = lesson.get("quiz") or []
        answers = self.answers.setdefault(lesson["id"], {})
        i = next((n for n in range(len(quiz)) if n not in answers), None)
        if i is None or choice >= len(quiz[i]["options"]):
            return
        answers[i] = choice
        if len(answers) == len(quiz):
            score = sum(1 for n, q in enumerate(quiz) if answers.get(n) == q["answer"])
            best = self.scores.get(lesson["id"])
            if not best or score > best[0]:
                self.scores[lesson["id"]] = [score, len(quiz)]
            if lesson["id"] in self.read:
                self._save()
            else:
                self.mark_read(lesson["id"])
        self._draw()
        body = self.query_one("#learn-body", VerticalScroll)
        self.call_after_refresh(body.scroll_end, animate=False)

    def action_retake(self) -> None:
        if self.current and self.current[0] == "lesson":
            self.answers.pop(self.current[1], None)
            self._draw()

    def action_step(self, delta: int) -> None:
        if self.current and self.current[0] == "lesson":
            target = course.neighbour(self.current[1], delta)
        else:
            target = course.next_unread(self.read) if delta > 0 else course.neighbour(None, -1)
        if target:
            self._show("lesson", target["id"])
        self.query_one(OptionList).focus()

    def action_module(self) -> None:
        mods = course.modules()
        if not mods:
            return
        if self.current and self.current[0] == "lesson":
            ids = [m["id"] for m in mods]
            i = ids.index(course.lesson(self.current[1])["module"]) + 1
            target = mods[i % len(mods)]
        else:
            target = mods[0]
        self._show("lesson", target["lessons"][0]["id"])

    def action_search(self) -> None:
        self.query_one("#learn-search", Input).focus()

    def action_glossary(self) -> None:
        self._show("home", "glossary")
        index = self._index("home:glossary")
        if index is not None:
            self.query_one(OptionList).highlighted = index
        self.query_one(OptionList).focus()

    def focus_list(self) -> None:
        listing = self.query_one(OptionList)
        listing.focus()
        if listing.highlighted is None:
            for i in range(listing.option_count):
                if not listing.get_option_at_index(i).disabled:
                    listing.highlighted = i
                    break
