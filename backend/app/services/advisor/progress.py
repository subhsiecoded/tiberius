"""Live progress reporting for streamed answers.

A context variable carries an optional callback through the whole answer
pipeline (engine steps, research-mode tool calls) without threading it
through every function signature. Nothing happens when no stream is open.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Callable

LABELS = {
    "quotes": "Pulling live quotes",
    "get_quotes": "Pulling live quotes",
    "price_history": "Analysing up to 5 years of price history",
    "get_price_history_stats": "Analysing up to 5 years of price history",
    "quant_model": "Running the market-trained quant model",
    "run_quant_model": "Running the market-trained quant model",
    "nse_screener": "Scanning the NSE",
    "screen_nse": "Scanning the NSE",
    "ipo_calendar": "Checking the IPO calendar",
    "get_ipos": "Checking the IPO calendar",
    "search_news": "Reading the latest news",
    "get_company_news": "Reading company news",
    "web_search": "Searching the web",
    "investment_calculator": "Doing the maths",
    "market_knowledge": "Consulting the knowledge base",
    "tiberius_research": "Running the Tiberius research engine",
    "search_instruments": "Looking up instruments",
    "market_scan": "Scanning every NSE stock",
    "correlation": "Checking the picks don't move in lockstep",
    "understanding": "Understanding your question",
    "llm": "Writing a considered answer",
    "thinking": "Thinking it through",
    "writing": "Writing the answer",
    "briefing": "Preparing today's briefing",
    "market_pulse": "Reading today's tape and headlines",
    "option_chain": "Reading the option chain",
    "get_option_chain": "Reading the option chain",
    "mutual_funds": "Analysing mutual fund NAVs",
    "fundamentals": "Checking the company's fundamentals",
    "company_fundamentals": "Checking the company's fundamentals",
    "corporate_actions": "Pulling dividends and corporate actions",
    "technical_levels": "Reading the chart levels",
    "analyze_portfolio": "Reviewing your portfolio",
    "market_calendar": "Checking the exchange calendar",
    "news": "Reading the latest news",
    "web_lookup": "Searching the web",
}

_callback: ContextVar[Callable[[str, str], None] | None] = ContextVar("tiberius_progress", default=None)


def set_callback(callback: Callable[[str, str], None] | None):
    return _callback.set(callback)


def reset(token) -> None:
    _callback.reset(token)


def notify(step: str) -> None:
    callback = _callback.get()
    if callback is not None:
        try:
            callback(step, LABELS.get(step, step.replace("_", " ").capitalize()))
        except Exception:  # noqa: BLE001 - progress must never break an answer
            pass
