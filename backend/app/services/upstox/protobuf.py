"""A small, dependency-free decoder for Upstox's Market Data Feed V3 frames.

The feed is Protobuf-encoded (MarketDataFeedV3.proto). Rather than ship
generated code and the protobuf runtime, this reads the wire format
directly - it is only a few message types - and returns plain dicts.

Wire format recap: every field is a key varint (field_number << 3 | wire_type)
followed by its value - 0 varint, 1 fixed 64-bit, 2 length-delimited bytes,
5 fixed 32-bit. Doubles are fixed64, int64/enums/bools are varints, nested
messages, strings and map entries are length-delimited.
"""

from __future__ import annotations

import struct

FEED_TYPES = {0: "initial_feed", 1: "live_feed", 2: "market_info"}
MARKET_STATUS = {0: "PRE_OPEN_START", 1: "PRE_OPEN_END", 2: "NORMAL_OPEN", 3: "NORMAL_CLOSE",
                 4: "CLOSING_START", 5: "CLOSING_END"}
REQUEST_MODES = {0: "ltpc", 1: "full", 2: "option_greeks", 3: "full_d30"}


class DecodeError(ValueError):
    pass


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = result = 0
    while True:
        if i >= len(buf):
            raise DecodeError("truncated varint")
        byte = buf[i]
        i += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, i
        shift += 7
        if shift > 70:
            raise DecodeError("varint too long")


def _signed(value: int) -> int:
    return value - (1 << 64) if value >= 1 << 63 else value


def fields(buf: bytes):
    """Yield (field_number, value) for every field in a message. Fixed-width
    fields become floats (every fixed field in this schema is a double/float)."""
    i, n = 0, len(buf)
    while i < n:
        key, i = _varint(buf, i)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, i = _varint(buf, i)
            yield number, _signed(value)
        elif wire == 1:
            if i + 8 > n:
                raise DecodeError("truncated fixed64")
            yield number, struct.unpack_from("<d", buf, i)[0]
            i += 8
        elif wire == 2:
            length, i = _varint(buf, i)
            if i + length > n:
                raise DecodeError("truncated bytes")
            yield number, buf[i:i + length]
            i += length
        elif wire == 5:
            if i + 4 > n:
                raise DecodeError("truncated fixed32")
            yield number, struct.unpack_from("<f", buf, i)[0]
            i += 4
        else:
            raise DecodeError(f"unsupported wire type {wire}")


def _message(buf: bytes, schema: dict) -> dict:
    """Decode with a {field_number: (name, kind)} schema; unknown fields are skipped.
    kind is "num", "str", a nested schema dict, or ("repeated", schema)."""
    out: dict = {}
    for number, value in fields(buf):
        spec = schema.get(number)
        if spec is None:
            continue
        name, kind = spec
        if kind == "num":
            out[name] = value
        elif kind == "str":
            out[name] = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
        elif isinstance(kind, tuple) and kind[0] == "repeated":
            out.setdefault(name, []).append(_message(value, kind[1]) if isinstance(value, bytes) else value)
        elif isinstance(kind, dict) and isinstance(value, bytes):
            out[name] = _message(value, kind)
    return out


DOUBLE_VALUE = {1: ("value", "num")}
LTPC = {1: ("ltp", "num"), 2: ("ltt", "num"), 3: ("ltq", "num"), 4: ("cp", "num"), 5: ("iep", DOUBLE_VALUE)}
QUOTE = {1: ("bidQ", "num"), 2: ("bidP", "num"), 3: ("askQ", "num"), 4: ("askP", "num")}
MARKET_LEVEL = {1: ("bidAskQuote", ("repeated", QUOTE))}
OHLC = {1: ("interval", "str"), 2: ("open", "num"), 3: ("high", "num"), 4: ("low", "num"), 5: ("close", "num"),
        6: ("vol", "num"), 7: ("ts", "num")}
MARKET_OHLC = {1: ("ohlc", ("repeated", OHLC))}
GREEKS = {1: ("delta", "num"), 2: ("theta", "num"), 3: ("gamma", "num"), 4: ("vega", "num"), 5: ("rho", "num")}
MARKET_FULL_FEED = {1: ("ltpc", LTPC), 2: ("marketLevel", MARKET_LEVEL), 3: ("optionGreeks", GREEKS),
                    4: ("marketOHLC", MARKET_OHLC), 5: ("atp", "num"), 6: ("vtt", "num"), 7: ("oi", "num"),
                    8: ("iv", "num"), 9: ("tbq", "num"), 10: ("tsq", "num")}
INDEX_FULL_FEED = {1: ("ltpc", LTPC), 2: ("marketOHLC", MARKET_OHLC)}
FULL_FEED = {1: ("marketFF", MARKET_FULL_FEED), 2: ("indexFF", INDEX_FULL_FEED)}
FIRST_LEVEL = {1: ("ltpc", LTPC), 2: ("firstDepth", QUOTE), 3: ("optionGreeks", GREEKS), 4: ("vtt", "num"),
               5: ("oi", "num"), 6: ("iv", "num")}
FEED = {1: ("ltpc", LTPC), 2: ("fullFeed", FULL_FEED), 3: ("firstLevelWithGreeks", FIRST_LEVEL),
        4: ("requestMode", "num")}


def _map(entries: list[bytes], value_decoder) -> dict:
    out = {}
    for entry in entries:
        key, value = "", None
        for number, raw in fields(entry):
            if number == 1 and isinstance(raw, bytes):
                key = raw.decode("utf-8", "replace")
            elif number == 2:
                value = value_decoder(raw)
        if key:
            out[key] = value
    return out


def decode_feed_response(buf: bytes) -> dict:
    """FeedResponse -> {"type", "feeds": {instrument_key: feed}, "current_ts", "segment_status"}."""
    kind, current_ts = 0, None
    feed_entries: list[bytes] = []
    market_info = b""
    for number, value in fields(buf):
        if number == 1:
            kind = value
        elif number == 2 and isinstance(value, bytes):
            feed_entries.append(value)
        elif number == 3:
            current_ts = value
        elif number == 4 and isinstance(value, bytes):
            market_info = value
    segments = {}
    if market_info:
        status_entries = [v for n, v in fields(market_info) if n == 1 and isinstance(v, bytes)]
        # proto3 omits default values: a missing status means 0 (PRE_OPEN_START).
        segments = {k: MARKET_STATUS.get(v if isinstance(v, int) else 0, str(v))
                    for k, v in _map(status_entries, lambda raw: raw).items()}
    feeds = _map(feed_entries, lambda raw: _message(raw, FEED) if isinstance(raw, bytes) else {})
    return {"type": FEED_TYPES.get(kind, str(kind)), "feeds": feeds, "current_ts": current_ts,
            "segment_status": segments}
