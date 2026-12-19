from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static

from ..storage import parse_profile_args


def parse_amount(raw: str) -> float | None:
    parsed = parse_profile_args([f"amount={raw.strip()}"])
    return parsed.get("lump_sum")


class DeskSettingsScreen(ModalScreen[dict | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    DEFAULT_CSS = """
    DeskSettingsScreen { align: center middle; background: #000000 60%; }
    #settings-card { width: 60; height: auto; padding: 1 2; border: round #2b2b2b; background: #0c0c0c; }
    #settings-title { color: $foreground; text-style: bold; margin-bottom: 1; }
    .settings-label { color: $text-muted; height: 1; }
    #settings-card Input, #settings-card Select { margin-bottom: 1; }
    #settings-error { color: #ff4d4d; height: auto; }
    #settings-buttons { height: 3; }
    #settings-save { background: #ffa028; color: #000000; border: none; margin-right: 2; }
    """

    def __init__(self, settings: dict):
        super().__init__()
        self.settings = settings

    def compose(self) -> ComposeResult:
        s = self.settings
        with Vertical(id="settings-card"):
            yield Static("Your capital and risk", id="settings-title")
            yield Static("Trading capital (e.g. 2L, 500000, 1.5cr)", classes="settings-label")
            yield Input(value=f"{int(s.get('capital', 100000))}", id="settings-capital")
            yield Static("Risk per trade, % of capital (0.1 to 5)", classes="settings-label")
            yield Input(value=f"{s.get('risk_pct', 1)}", id="settings-risk")
            yield Static("Risk appetite", classes="settings-label")
            yield Select([("Low", "low"), ("Medium", "medium"), ("High", "high")], value=s.get("appetite", "medium"), allow_blank=False, id="settings-appetite")
            yield Static("Maximum open positions (1 to 20)", classes="settings-label")
            yield Input(value=f"{int(s.get('max_positions', 5))}", id="settings-positions")
            yield Static("", id="settings-error")
            with Horizontal(id="settings-buttons"):
                yield Button("Save", id="settings-save")
                yield Button("Cancel", id="settings-cancel")

    def _value(self, selector: str) -> str:
        return self.query_one(selector, Input).value

    @on(Button.Pressed, "#settings-save")
    @on(Input.Submitted)
    def save(self) -> None:
        error = self.query_one("#settings-error", Static)
        capital = parse_amount(self._value("#settings-capital"))
        try:
            risk = float(self._value("#settings-risk"))
            positions = int(self._value("#settings-positions"))
        except ValueError:
            error.update("Risk and positions must be numbers.")
            return
        if capital is None or not 1000 <= capital <= 1e10:
            error.update("Capital must be between ₹1,000 and ₹1,000 crore.")
            return
        if not 0.1 <= risk <= 5:
            error.update("Risk per trade must be between 0.1% and 5%.")
            return
        if not 1 <= positions <= 20:
            error.update("Positions must be between 1 and 20.")
            return
        self.dismiss({"capital": capital, "risk_pct": risk, "appetite": self.query_one("#settings-appetite", Select).value,
                      "max_positions": positions})

    @on(Button.Pressed, "#settings-cancel")
    def action_cancel(self) -> None:
        self.dismiss(None)
