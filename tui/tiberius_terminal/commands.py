from functools import partial

from textual.command import DiscoveryHit, Hit, Hits, Provider

from . import glossary
from .fmt import display_symbol
from . import course


class TiberiusCommands(Provider):
    def _entries(self) -> list[tuple[str, str, object]]:
        app = self.app
        out: list[tuple[str, str, object]] = [
            ("Market board", "F1 · indices, pulse, sectors, heatmap, movers, world, news", partial(app.action_view, "board")),
            ("Advisor", "F2 · trade ideas by holding period", partial(app.action_view, "desk")),
            ("Charts", "F3 · watchlist and full chart", partial(app.action_view, "terminal")),
            ("Ask tiberius AI", "F4 · chat about anything in the market", app.action_ai),
            ("Stock page", "F5 · the last stock you opened", partial(app.action_view, "stock")),
            ("Learn: the stock market course", "F6 · 69 lessons, quizzes and a glossary", partial(app.action_view, "learn")),
            ("Toggle explain mode", "x · plain-English readings on every panel", app.action_toggle_explain),
            ("Advisor: best ideas across all horizons", "b on F2", app.palette_best),
            ("Advisor: intraday ideas", "i on F2", partial(app.palette_horizon, "intraday")),
            ("Advisor: swing ideas", "s on F2", partial(app.palette_horizon, "swing")),
            ("Advisor: positional ideas", "p on F2", partial(app.palette_horizon, "positional")),
            ("Advisor: long-term plan", "l on F2", partial(app.palette_horizon, "longterm")),
            ("Advisor: edit capital and risk", "e on F2", app.edit_desk_settings),
            ("Today's market briefing", "AI briefing for the day", partial(app._open_advisor, None, "auto", True)),
            ("Refresh everything", "Ctrl+R", app.action_refresh_all),
            ("Help: keys and commands", "?", app.action_help),
        ]
        if getattr(app, "stock_symbol", ""):
            name = display_symbol(app.stock_symbol)
            out.append((f"Compare {name} with its peers", "v on the stock page", partial(app.compare_with_peers, app.stock_symbol)))
        for lesson in course.lessons():
            out.append((f"Lesson {lesson['code']}: {lesson['title']}", f"Learn · ~{lesson['minutes']} min", partial(app.open_lesson, lesson["id"])))
        for term in glossary.TERMS.values():
            out.append((f"What is {term.name}?", term.short, partial(app.show_term, term.key)))
        symbols = list(dict.fromkeys([*getattr(app, "watched", []), *getattr(app, "board_symbols", lambda: [])()]))
        for symbol in symbols:
            out.append((f"Open {display_symbol(symbol)}", "full stock page", partial(app.open_stock, symbol)))
        return out

    async def discover(self) -> Hits:
        for title, help_text, callback in self._entries()[:16]:
            yield DiscoveryHit(title, callback, help=help_text)

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        for title, help_text, callback in self._entries():
            score = matcher.match(title)
            if score > 0:
                yield Hit(score, matcher.highlight(title), callback, help=help_text)
