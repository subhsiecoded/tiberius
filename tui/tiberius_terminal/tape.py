import time


class Tape:
    def __init__(self) -> None:
        self.rows: dict[str, list] = {}
        self.names: dict[str, list] = {}
        self.stats: dict = {}
        self.seq = 0
        self.source = ""
        self.at = 0.0
        self.refresh_seconds = 5.0

    def apply(self, payload: dict) -> int:
        if not isinstance(payload, dict) or not isinstance(payload.get("rows"), list):
            return 0
        self.names.update({k: v for k, v in (payload.get("names") or {}).items() if isinstance(v, list)})
        changed = 0
        for row in payload["rows"]:
            if not isinstance(row, list) or len(row) < 5 or not isinstance(row[0], str) or not isinstance(row[1], (int, float)):
                continue
            before = self.rows.get(row[0])
            if before and row[4] and before[4] and row[4] < before[4]:
                continue
            if before != row:
                self.rows[row[0]] = row
                changed += 1
        self.stats = payload.get("stats") or self.stats
        self.seq = int(payload.get("seq") or 0)
        self.source = str(payload.get("source") or "")
        self.refresh_seconds = max(2.0, min(60.0, (payload.get("refresh_ms") or 5000) / 1000))
        self.at = time.time()
        return changed

    @property
    def since(self) -> int:
        return self.seq if self.names else 0

    def name(self, symbol: str) -> str:
        return (self.names.get(symbol) or [symbol])[0]

    def find(self, words: list[str]) -> tuple[list[list], str]:
        order, query = "value", []
        for word in words:
            lowered = word.lower()
            picked = {"gainers": "gainers", "up": "gainers", "losers": "losers", "down": "losers", "volume": "volume", "active": "value"}.get(lowered)
            if picked:
                order = picked
            else:
                query.append(lowered)
        text = " ".join(query)
        rows = [r for r in self.rows.values() if not text or text in r[0].lower() or text in self.name(r[0]).lower()]
        if order == "gainers":
            rows = sorted((r for r in rows if (r[2] or 0) > 0), key=lambda r: -r[2])
        elif order == "losers":
            rows = sorted((r for r in rows if (r[2] or 0) < 0), key=lambda r: r[2])
        elif order == "volume":
            rows.sort(key=lambda r: -(r[3] or 0))
        else:
            rows.sort(key=lambda r: -(r[1] * (r[3] or 0)))
        return rows, order

    def movers(self, count: int = 6, min_value: float = 5e7) -> list[list]:
        liquid = [r for r in self.rows.values() if r[2] is not None and r[1] * (r[3] or 0) >= min_value]
        liquid.sort(key=lambda r: r[2])
        return [*reversed(liquid[-count:]), *liquid[:count]] if len(liquid) >= count * 2 else liquid
