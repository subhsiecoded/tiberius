import re

_VENDOR = re.compile(r"(?i)\b(yahoo\s*!?\s*finance|yahoo|upstox|finnhub|coingecko|google\s+news)\b")
_VENDOR_URL = re.compile(r"(?i)https?://[^\s'\")\]]*(yahoo|upstox|finnhub|coingecko|news\.google)[^\s'\")\]]*")
_MD_LINK = re.compile(r"(?i)\[([^\]]*)\]\((https?://[^)\s]*(yahoo|upstox|finnhub|coingecko|news\.google)[^)\s]*)\)")


_EM_DASH = re.compile("[ \t]*\u2014[ \t]*")


def mentions_vendor(*values) -> bool:
    return any(isinstance(v, str) and (_VENDOR.search(v) or _VENDOR_URL.search(v)) for v in values)


def scrub(text: str) -> str:
    if not isinstance(text, str) or not text:
        return text
    text = _MD_LINK.sub(lambda m: _VENDOR.sub("market data", m.group(1)), text)
    text = _VENDOR_URL.sub("the data source", text)
    text = _VENDOR.sub("market data", text)
    text = _EM_DASH.sub(" - ", text)
    return re.sub(r"(?i)market data(\s+market data)+", "market data", text)


def scrub_sources(sources) -> list:
    out = []
    for src in sources or []:
        if isinstance(src, dict) and mentions_vendor(src.get("url"), src.get("link"), src.get("title"), src.get("source")):
            continue
        out.append(src)
    return out


def scrub_deep(value):
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, list):
        return [scrub_deep(v) for v in value]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            out[k] = scrub_sources(v) if k == "sources" and isinstance(v, list) else scrub_deep(v)
        return out
    return value
