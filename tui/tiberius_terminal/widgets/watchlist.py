from rich.text import Text
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import DataTable, Static

from ..fmt import display_symbol


class WatchlistPanel(Vertical):

    class SymbolSelected(Message):
        def __init__(self, symbol: str) -> None:
            self.symbol = symbol
            super().__init__()

    def __init__(self, symbols: list[str], **kwargs):
        super().__init__(id="watchlist-panel", **kwargs)
        self.border_title = "WATCHLIST"
        self._symbols = [s.upper() for s in symbols]

    def compose(self):
        yield Static("Watchlist", id="watchlist-title")
        yield DataTable(id="watchlist-table", cursor_type="row", zebra_stripes=False)

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_column("Symbol", key="sym", width=13)
        table.add_column("Last", key="last", width=10)
        table.add_column("Chg", key="chg", width=8)
        for symbol in self._symbols:
            table.add_row(display_symbol(symbol), "-", "-", key=symbol)

    def set_symbols(self, symbols: list[str]) -> None:
        table = self.query_one(DataTable)
        new_set = {s.upper() for s in symbols}
        old_set = set(self._symbols)
        for symbol in old_set - new_set:
            if symbol in table.rows:
                table.remove_row(symbol)
        for symbol in new_set - old_set:
            table.add_row(display_symbol(symbol), "-", "-", key=symbol)
        self._symbols = list(new_set)

    def update_quote(self, symbol: str, last: str, change_text: Text) -> None:
        table = self.query_one(DataTable)
        symbol = symbol.upper()
        if symbol not in table.rows:
            return
        table.update_cell(symbol, "last", last)
        table.update_cell(symbol, "chg", change_text)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.row_key.value is not None:
            self.post_message(self.SymbolSelected(str(event.row_key.value)))
