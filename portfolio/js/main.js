// Haniyeh Raji — portfolio scripts

// The address of the MarketLens backend (marketlens/api.py).
// If you empty it, the chat shows a friendly "coming soon" message.
const MARKETLENS_API_URL = "/api/ask";

// After this long, tell the visitor that we are still working
const SLOW_AFTER_MS = 10000;

// The server sleeps when nobody uses it. While it wakes up, keep asking for at most this long
const WAKE_UP_LIMIT_MS = 5 * 60 * 1000;

const GENERIC_ERROR = "Something went wrong. Please try again in a moment.";

// Keep the year in the footer up to date
document.querySelectorAll("[data-year]").forEach((el) => {
  el.textContent = new Date().getFullYear();
});

// ---------- MarketLens chat (marketlens.html) ----------
const form = document.getElementById("chat-form");
const log = document.getElementById("chat-log");

function addLine(className, text) {
  const p = document.createElement("p");
  p.className = className;
  p.textContent = text; // textContent, never innerHTML: keeps answers safe
  log.appendChild(p);
  return p;
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function ask(question, onWaking) {
  if (!MARKETLENS_API_URL) {
    return { answer: "The live chatbot isn’t connected yet. It’s coming soon." };
  }
  const started = Date.now();
  let response;
  while (true) {
    response = await fetch(MARKETLENS_API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    // 503 with "Retry-After" = still waking up. 504 = it woke up too slowly for Firebase
    const waking = (response.status === 503 && response.headers.has("Retry-After")) || response.status === 504;
    if (!waking || Date.now() - started > WAKE_UP_LIMIT_MS) break;
    onWaking();
    await wait(5000);
  }
  // Expected: { answer: "...", sources: ["AAPL 2023 · Item 1A"] }, or { detail: "..." } if it failed
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(`Server answered ${response.status}`);
    if (typeof data.detail === "string") error.friendly = data.detail;
    throw error;
  }
  return data;
}

if (form && log) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = form.elements.question;
    const button = form.querySelector("button");
    const question = input.value.trim();
    if (!question || button.disabled) return;

    addLine("chat-q", question);
    const pending = addLine("chat-a chat-loading", "Thinking…");
    const slowTimer = setTimeout(() => {
      pending.textContent = "Still reading the reports. This can take a moment…";
    }, SLOW_AFTER_MS);
    input.value = "";
    button.disabled = true;

    try {
      const data = await ask(question, () => {
        clearTimeout(slowTimer);
        pending.textContent = "MarketLens was asleep and is waking up. This can take a few minutes…";
      });
      pending.remove();
      addLine("chat-a", data.answer || "No answer found.");
      if (Array.isArray(data.sources) && data.sources.length) {
        addLine("chat-sources", `Sources: ${data.sources.join(", ")}`);
      }
    } catch (error) {
      pending.classList.remove("chat-loading");
      pending.textContent = error.friendly || GENERIC_ERROR;
      console.error(error);
    } finally {
      clearTimeout(slowTimer);
      button.disabled = false;
      input.focus();
    }
  });
}
