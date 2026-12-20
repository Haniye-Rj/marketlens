"""
The web API: lets the website ask questions.

    POST /api/ask   {"question": "..."}  ->  {"answer": "...", "sources": ["..."]}

Run it on your computer:
    python -m uvicorn marketlens.api:app --port 8000
Then open the website:  http://localhost:8000/marketlens.html
or only the API:        http://localhost:8000/docs
"""

import logging
import time
from collections import Counter
from contextlib import asynccontextmanager
from threading import Event, Lock, Thread

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config.companies import (
    API_WARM_UP,
    MAX_QUESTION_CHARS,
    MAX_QUESTIONS_PER_DAY,
    MAX_QUESTIONS_PER_MINUTE,
    PROJECT_ROOT,
)
from marketlens.embeddings import embed_query
from marketlens.pipeline.ask import answer_question

logger = logging.getLogger("uvicorn.error")
ready = Event()  # set when the server can answer questions


def warm_up():
    """Answer one question nobody asked, so the first visitor does not have to wait for it."""
    started = time.time()
    try:
        embed_query("warm up")
        answer_question("What was the net income of Apple in 2024?")
        logger.info("Warm-up finished in %.0f seconds", time.time() - started)
    except Exception:
        logger.exception("Warm-up failed")
    ready.set()  # also after a failure: then visitors get the normal error message


@asynccontextmanager
async def lifespan(app):
    if API_WARM_UP:
        Thread(target=warm_up, daemon=True).start()
    else:
        ready.set()
    yield


app = FastAPI(title="MarketLens", lifespan=lifespan)


class Limiter:
    """
    Counts questions in memory. The counts are only right with ONE running server,
    and they start again at 0 when the server restarts.
    """

    def __init__(self):
        self._lock = Lock()
        self._minute = self._day = None
        self._per_visitor = Counter()
        self._today = 0

    def check(self, visitor):
        """Count one question, or raise an error if there were too many."""
        minute = int(time.time() // 60)
        day = minute // (60 * 24)
        with self._lock:
            if minute != self._minute:
                self._minute, self._per_visitor = minute, Counter()
            if day != self._day:
                self._day, self._today = day, 0

            if self._today >= MAX_QUESTIONS_PER_DAY:
                raise HTTPException(429, "MarketLens has reached its limit for today. Please come back tomorrow.")
            if self._per_visitor[visitor] >= MAX_QUESTIONS_PER_MINUTE:
                raise HTTPException(429, "That's a lot of questions! Please wait a minute and try again.")
            self._per_visitor[visitor] += 1
            self._today += 1


limiter = Limiter()


def get_visitor(request):
    """The visitor's IP address. Online, the proxy in front of us puts it in a header."""
    # This header can be faked, so the limit per day is the one that really protects the bill
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


class Question(BaseModel):
    question: str


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/ask")
def ask(body: Question, request: Request):
    question = body.question.strip()
    if not question:
        raise HTTPException(400, "Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise HTTPException(400, f"Please keep your question under {MAX_QUESTION_CHARS} characters.")
    if not ready.is_set():
        # The website sees "Retry-After" and asks again by itself
        raise HTTPException(503, "MarketLens is waking up. Please try again in a few minutes.",
                            headers={"Retry-After": "5"})
    limiter.check(get_visitor(request))

    try:
        return answer_question(question)
    except Exception:
        # The details go to our log. Visitors only see a friendly message.
        logger.exception("Could not answer a question")
        raise HTTPException(503, "MarketLens can't answer right now. Please try again in a moment.") from None


# On your computer, this server also shows the website. Online, Firebase does that
# and the portfolio folder is not there. This must stay below the /api routes.
WEBSITE_DIR = PROJECT_ROOT / "portfolio"
if WEBSITE_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEBSITE_DIR, html=True))
