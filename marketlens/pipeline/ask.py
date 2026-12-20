"""
Ask questions about your data in normal language.

    python -m marketlens ask                                   (conversation)
    python -m marketlens ask "What was Apple's revenue in 2024?"  (one question)

The web app can also use it:
    from marketlens.pipeline.ask import start_chat
    chat = start_chat()
    print(chat.send("What was Apple's revenue in 2024?"))
"""

import functools
import inspect
import re
import sys
from typing import Optional

from config.companies import COMPANIES, END_YEAR, FINANCIAL_METRICS, START_YEAR
from marketlens import llm
from marketlens.financials import get_yearly_values
from marketlens.pipeline.search import search

INSTRUCTIONS = f"""
You are MarketLens, an assistant that answers questions about company 10-K reports.

Companies: {", ".join(f"{t} ({info['name']})" for t, info in COMPANIES.items())}
Fiscal years: {START_YEAR} to {END_YEAR}. A fiscal year is named after the year it ends in.

Rules:
- Use get_financials for numbers, and search_filings for explanations, risks and strategy.
- The reports of all these companies and years are available. For every question about them,
  use a tool BEFORE you answer. Never say that something is not available without looking first.
- Answer only from what these tools return, never from your own memory.
  If the tools return nothing useful, say so. If the company is not in the list, say so.
- If the question is about several years, give the number of every year, also the ones in between.
- Do not add reasons, notes or background that the tools did not return.
- After each fact from search_filings, cite the "id" of that piece in square brackets.
  Copy the id exactly. Never make up an id.
- Numbers from get_financials have no id. Do not put square brackets after them.
- Always name the fiscal year of a number.
- Per-share numbers of older years may not be adjusted for later stock splits.
  Mention this when you compare them between years.
- Use simple language and keep answers short. Write plain text, without ** or tables.
- Do not give investment advice.
"""


def _check_ticker(ticker):
    ticker = ticker.upper()
    if ticker not in COMPANIES:
        raise ValueError(f"Unknown ticker {ticker}. Use one of: {', '.join(COMPANIES)}")
    return ticker


def _readable(value, unit):
    """93736000000.0, "USD" -> "93.736 billion USD" (LLMs make mistakes with long numbers)"""
    if abs(value) >= 1_000_000_000:
        return f"{value / 1_000_000_000:,.3f} billion {unit}"
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:,.3f} million {unit}"
    return f"{value:,} {unit}"


# ---------- the tools: the LLM reads the docstrings to decide which one to use ----------
def search_filings(query: str, ticker: Optional[str] = None, year: Optional[int] = None) -> list[dict]:
    """Search the text of the 10-K reports: business, risk factors, management discussion.

    Args:
        query: What to look for, in words that a 10-K report would use.
        ticker: Only this company, for example NVDA. Leave out to search all companies.
        year: Only this fiscal year, for example 2024. Leave out to search all years.
    """
    if ticker:
        ticker = _check_ticker(ticker)
    print(f"   [searching reports: {query!r}, {ticker or 'all companies'}, {year or 'all years'}]")
    return [{"id": r["id"], "text": r["text"]} for r in search(query, ticker=ticker, year=year)]


def get_financials(ticker: str, metric: str) -> list[dict]:
    """Get the exact yearly values of one financial number, for all available years."""
    ticker = _check_ticker(ticker)
    if metric not in FINANCIAL_METRICS:
        raise ValueError(f"Unknown metric {metric}. Use one of: {', '.join(FINANCIAL_METRICS)}")
    print(f"   [looking up numbers: {ticker} {metric}]")
    return [{"fiscal_year": r["fiscal_year"], "year_end": str(r["end_date"]),
             "value": _readable(r["value"], r["unit"])}
            for r in get_yearly_values(ticker, metric)]


# Tell the LLM which tickers and metrics exist
get_financials.__doc__ += f"""

    Args:
        ticker: One of {", ".join(COMPANIES)}.
        metric: One of {", ".join(FINANCIAL_METRICS)}.
    """


TOOLS = [search_filings, get_financials]


def start_chat():
    """Start a new conversation. Use .send(question) to get an answer."""
    return llm.new_chat(INSTRUCTIONS, tools=TOOLS)


# ---------- one question with its sources, for the website ----------
CITATION = re.compile(r"\s*\[([A-Z]+_\d{4}_item_\w+?_\d{4}(?:\s*[,;]\s*[A-Z]+_\d{4}_item_\w+?_\d{4})*)\]")


def _recorded(tool, lookups):
    """Return the same tool, but remember what it was asked and what it returned."""
    @functools.wraps(tool)  # keeps the name and docstring, which the LLM reads
    def wrapper(*args, **kwargs):
        result = tool(*args, **kwargs)
        lookups.append((tool, inspect.signature(tool).bind(*args, **kwargs).arguments, result))
        return result
    return wrapper


def _source_name(chunk_id):
    """NVDA_2024_item_1a_0018 -> "NVDA 2024 · Item 1A" """
    ticker, year, _, item, _ = chunk_id.split("_")
    return f"{ticker} {year} · Item {item.upper()}"


def answer_question(question):
    """Answer one question. Returns {"answer": text, "sources": [names]}."""
    lookups = []
    chat = llm.new_chat(INSTRUCTIONS, tools=[_recorded(tool, lookups) for tool in TOOLS])
    answer = chat.send(question)

    sources = []
    found_ids = []
    for tool, arguments, result in lookups:
        if tool is get_financials and result:
            metric = arguments["metric"].replace("_", " ")
            sources.append(f"{arguments['ticker'].upper()} · SEC financial data ({metric})")
        elif tool is search_filings:
            found_ids += [piece["id"] for piece in result]

    # Show the pieces the answer cites. Ids that were never found are made up: ignore them.
    # If it cites none, show everything it was given to read.
    cited_ids = re.findall(r"[A-Z]+_\d{4}_item_\w+?_\d{4}", " ".join(CITATION.findall(answer)))
    used_ids = [i for i in cited_ids if i in found_ids] or found_ids
    sources += [_source_name(i) for i in used_ids]

    return {"answer": CITATION.sub("", answer).strip(),
            "sources": list(dict.fromkeys(sources))}  # without duplicates, same order


# ---------- terminal ----------
def add_arguments(parser):
    parser.add_argument("question", nargs="?",
                        help="ask one question; leave out to have a conversation")


def _answer(chat, question):
    print("   (thinking...)")
    try:
        print(f"\n{chat.send(question)}\n")
    except llm.LLMError as error:
        print(f"\nThe LLM returned an error: {error}\n")


def run(args):
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # so Windows prints quotes and dashes
    except Exception:
        pass

    chat = start_chat()
    if args.question:
        _answer(chat, args.question)
        return

    print("Ask me about the 10-K reports. Type 'exit' to stop.\n")
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in ("exit", "quit"):
            break
        if question:
            _answer(chat, question)
    print("Bye!")
