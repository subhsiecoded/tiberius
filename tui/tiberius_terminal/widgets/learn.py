from rich.console import Group
from rich.padding import Padding
from rich.text import Text
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from .. import glossary, storage
from ..explain import INFO, term_style
from ..fmt import DIM, GOLD, MUTED, PAPER, UP, WHITE
from ..lessons import BY_ID, LESSONS


def _chips(keys) -> Text:
    out = Text()
    for i, key in enumerate(keys):
        term = glossary.get(key)
        if not term:
            continue
        if out.plain:
            out.append("  ·  ", style=DIM)
        out.append(term.name, style=term_style(term.name, f"underline {GOLD}", key))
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
    if term.related:
        parts += [Text(""), Text("Related", style=f"bold {PAPER}"), _chips(term.related)]
    return Group(*parts)


def render_lesson(lesson, ctx: dict | None, done: bool, reveal: bool) -> Group:
    index = LESSONS.index(lesson) + 1
    head = Text()
    head.append(f"Lesson {index} of {len(LESSONS)}", style=MUTED)
    head.append(f"   ~{lesson.minutes} min read", style=DIM)
    if done:
        head.append("   ✓ read", style=UP)
    parts = [head, Text(lesson.title, style=f"bold {WHITE}"), Text("")]
    for para in lesson.paragraphs:
        parts += [Text(para, style=PAPER), Text("")]
    parts += [Text("Key terms  (click one, or find it in the list)", style=f"bold {PAPER}"), _chips(lesson.terms), Text("")]
    if lesson.try_it:
        parts.append(Text("Try it in tiberius", style=f"bold {INFO}"))
        for step in lesson.try_it:
            parts.append(Padding(Text(f"› {step}", style=PAPER), (0, 0, 0, 1)))
        parts.append(Text(""))
    parts.append(Text("Quick check", style=f"bold {GOLD}"))
    parts.append(Text(lesson.question, style=PAPER))
    if reveal:
        parts.append(Text(lesson.answer, style=UP))
    else:
        parts.append(Text("press space to see the answer", style=DIM))
    nxt = Text()
    nxt.append("\nn next lesson · b previous · s search · Enter marks as read", style=DIM)
    parts.append(nxt)
    return Group(*parts)


def welcome() -> Group:
    return Group(
        Text("Learn the market", style=f"bold {WHITE}"),
        Text(""),
        Text(f"{len(LESSONS)} short lessons take you from 'what is a share' to reading every number in tiberius, and a glossary explains "
             f"{len(glossary.TERMS)} terms in plain English, with live examples from today's market.", style=PAPER),
        Text(""),
        Text("Start with lesson 1, or type in the search box to look up any word (P/E, VWAP, PCR...).", style=PAPER),
        Text(""),
        Text("Anywhere in tiberius: press x for explain mode, or click a label such as RSI or ROE to see what it means.", style=MUTED),
    )


class LearnView(Horizontal):
    BINDINGS = [
        Binding("space", "reveal", "Answer", show=False),
        Binding("n", "step(1)", "Next lesson"),
        Binding("b", "step(-1)", "Previous", show=False),
        Binding("s", "search", "Search"),
    ]

    def __init__(self, **kwargs):
        super().__init__(id="learn-view", **kwargs)
        self.current: tuple[str, str] | None = None
        self.reveal = False
        self.read: list[str] = storage.load_ui().get("lessons_read", [])

    def compose(self):
        with Vertical(id="learn-nav") as nav:
            nav.border_title = "LEARN"
            yield Input(placeholder=f"Search {len(glossary.TERMS)} terms…", id="learn-search")
            yield OptionList(id="learn-list")
        with VerticalScroll(id="learn-body") as body:
            body.border_title = "EXPLAINED"
            yield Static(welcome(), id="learn-content")

    def on_mount(self) -> None:
        self._fill("")

    def _ctx(self) -> dict:
        getter = getattr(self.app, "learn_context", None)
        return getter() if callable(getter) else {}

    def _fill(self, query: str) -> None:
        options: list = []
        q = query.strip().lower()
        lessons = [lesson for lesson in LESSONS if not q or q in lesson.title.lower()]
        if lessons:
            done = sum(1 for lesson in LESSONS if lesson.id in self.read)
            options.append(Option(Text(f"START HERE  {done}/{len(LESSONS)} read", style=f"bold {GOLD}"), disabled=True))
            for lesson in lessons:
                mark = "✓" if lesson.id in self.read else " "
                label = Text(no_wrap=True, overflow="ellipsis")
                label.append(f"{mark} ", style=UP)
                label.append(f"{LESSONS.index(lesson) + 1:>2}. {lesson.title}", style=PAPER)
                options.append(Option(label, id=f"lesson:{lesson.id}"))
        if q:
            terms = glossary.search(query)
            if terms:
                options.append(Option(Text(f"TERMS  {len(terms)} found", style=f"bold {GOLD}"), disabled=True))
                options += [Option(Text(t.name, style=PAPER), id=f"term:{t.key}") for t in terms]
        else:
            for cat, terms in glossary.by_category():
                options.append(Option(Text(cat.upper(), style=f"bold {GOLD}"), disabled=True))
                options += [Option(Text(f"  {t.name}", style=PAPER), id=f"term:{t.key}") for t in terms]
        if len(options) == 0:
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
        listing = self.query_one(OptionList)
        listing.focus()
        for i in range(listing.option_count):
            if not listing.get_option_at_index(i).disabled:
                listing.highlighted = i
                break

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_id:
            kind, key = event.option_id.split(":", 1)
            self._show(kind, key, sync=False)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_id and event.option_id.startswith("lesson:"):
            self.mark_read(event.option_id.split(":", 1)[1])

    def mark_read(self, lesson_id: str) -> None:
        if lesson_id in self.read:
            return
        self.read.append(lesson_id)
        ui = storage.load_ui()
        ui["lessons_read"] = self.read
        storage.save_ui(ui)
        listing = self.query_one(OptionList)
        keep = listing.highlighted
        self._fill(self.query_one("#learn-search", Input).value)
        if keep is not None and keep < listing.option_count:
            listing.highlighted = keep
        if self.current == ("lesson", lesson_id):
            self._draw()

    def _show(self, kind: str, key: str, sync: bool = True) -> None:
        if (kind, key) != self.current:
            self.reveal = False
        self.current = (kind, key)
        self._draw()
        if sync:
            listing = self.query_one(OptionList)
            try:
                index = listing.get_option_index(f"{kind}:{key}")
            except Exception:
                self.query_one("#learn-search", Input).value = ""
                self._fill("")
                try:
                    index = listing.get_option_index(f"{kind}:{key}")
                except Exception:
                    index = None
            if index is not None:
                listing.highlighted = index
        self.query_one("#learn-body", VerticalScroll).scroll_home(animate=False)

    def show_term(self, key: str) -> None:
        if glossary.get(key):
            self._show("term", key)

    def show_lesson(self, lesson_id: str) -> None:
        if lesson_id in BY_ID:
            self._show("lesson", lesson_id)

    def _draw(self) -> None:
        content = self.query_one("#learn-content", Static)
        if not self.current:
            content.update(welcome())
            return
        kind, key = self.current
        if kind == "term" and glossary.get(key):
            content.update(render_term(glossary.get(key), self._ctx()))
        elif kind == "lesson" and key in BY_ID:
            content.update(render_lesson(BY_ID[key], self._ctx(), key in self.read, self.reveal))

    def refresh_live(self) -> None:
        if self.current and self.current[0] == "term":
            self._draw()

    def action_reveal(self) -> None:
        if self.current and self.current[0] == "lesson":
            self.reveal = not self.reveal
            self._draw()
            if self.reveal:
                self.mark_read(self.current[1])

    def action_step(self, delta: int) -> None:
        ids = [lesson.id for lesson in LESSONS]
        if self.current and self.current[0] == "lesson":
            i = max(0, min(len(ids) - 1, ids.index(self.current[1]) + delta))
        else:
            i = 0
        self._show("lesson", ids[i])
        self.query_one(OptionList).focus()

    def action_search(self) -> None:
        self.query_one("#learn-search", Input).focus()

    def focus_list(self) -> None:
        listing = self.query_one(OptionList)
        listing.focus()
        if listing.highlighted is None:
            for i in range(listing.option_count):
                if not listing.get_option_at_index(i).disabled:
                    listing.highlighted = i
                    break
