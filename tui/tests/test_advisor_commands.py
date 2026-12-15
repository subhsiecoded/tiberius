from tiberius_terminal.screens.advisor import footer_lines
from tiberius_terminal.widgets.command_bar import looks_like_question, parse_command


def test_plain_language_routes_to_advisor():
    assert parse_command("which bank stock should I buy?")[0] == "ask"
    assert parse_command("I have 2 lakh to invest for 3 years")[0] == "ask"
    assert parse_command("tcs.ns") == ("select", ["TCS.NS"])
    verb, args = parse_command("ask Compare TCS and Infosys")
    assert verb == "ask" and args == ["Compare", "TCS", "and", "Infosys"]


def test_ai_suggest_distinguishes_symbols_from_prose():
    assert not looks_like_question(["tcs.ns", "infy.ns", "wipro.ns"])
    assert not looks_like_question(["india", "h=20", "risk=low"])
    assert not looks_like_question(["RELIANCE.NS", "TCS.NS"])
    assert looks_like_question(["I", "have", "2", "lakh,", "what", "should", "I", "buy"])
    assert looks_like_question(["best", "IT", "stock?"])


def test_footer_lists_tools_once_and_only_http_sources():
    text = footer_lines({
        "tools_used": [{"tool": "web_search"}, {"tool": "web_search"}, {"tool": "run_quant_model"}],
        "sources": [{"url": "https://nseindia.com", "title": "NSE"}, {"url": "javascript:alert(1)", "title": "x"}],
    })
    assert text.splitlines()[0] == "used: web research · quant model"
    assert "nseindia.com" in text and "javascript" not in text


def test_footer_shows_the_reasoning_steps():
    text = footer_lines({"elapsed_ms": 6400, "reasoning": [
        {"title": "Understood the question", "detail": "You want **stock picks**."},
        {"title": "Filtered for quality", "detail": "105 of 120 pass."}]})
    lines = text.splitlines()
    assert lines[0] == "how tiberius reasoned (2 steps, 6.4 s)"
    assert lines[1] == "  1. Understood the question: You want stock picks."
