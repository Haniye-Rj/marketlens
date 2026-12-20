"""
Talk to an LLM: Gemini (on Google Cloud), with Ollama (on your own computer) as a backup.
LLM_PROVIDER in the config decides which one is used. This is the only file that knows
about them; the rest of the code just uses new_chat().

Test that it works:
    python -m marketlens.llm
"""

import json

from config.companies import (
    GEMINI_LOCATION,
    GEMINI_MODEL,
    LLM_PROVIDER,
    MAX_TOOL_ROUNDS,
    OLLAMA_CONTEXT_SIZE,
    OLLAMA_MODEL,
    PROJECT_ID,
)

NO_ANSWER = "(The model returned no answer.)"


class LLMError(Exception):
    """The LLM could not answer."""


# The chats below remember earlier messages and have send(message) -> text.
# "tools" are Python functions the LLM may use. It reads their names and docstrings.

class OllamaChat:
    def __init__(self, instructions, tools, history=()):
        self._messages = [{"role": "system", "content": instructions}, *history]
        self._tools = {tool.__name__: tool for tool in tools}

    def send(self, message):
        import ollama

        # Work on a copy, so a failed question does not stay in the conversation
        messages = self._messages + [{"role": "user", "content": message}]
        for _ in range(MAX_TOOL_ROUNDS + 1):
            try:
                reply = ollama.chat(
                    model=OLLAMA_MODEL,
                    messages=messages,
                    tools=list(self._tools.values()),
                    options={"temperature": 0, "num_ctx": OLLAMA_CONTEXT_SIZE},
                ).message
            except ConnectionError:
                raise LLMError("Ollama is not running. Open the Ollama app and try again.") from None
            except ollama.ResponseError as error:
                hint = f" Run: ollama pull {OLLAMA_MODEL}" if error.status_code == 404 else ""
                raise LLMError(f"{error}{hint}") from None

            messages.append(reply)
            if not reply.tool_calls:
                self._messages = messages
                return reply.content or NO_ANSWER

            # The model wants to look something up: run the tools and send back the results
            for call in reply.tool_calls:
                result = self._run_tool(call.function.name, call.function.arguments)
                messages.append({"role": "tool", "tool_name": call.function.name,
                                 "content": json.dumps(result, ensure_ascii=False)})
        raise LLMError("The model kept looking things up without answering. Try a simpler question.")

    def _run_tool(self, name, arguments):
        try:
            return self._tools[name](**arguments)
        except Exception as error:  # tell the model what went wrong, so it can correct itself
            return {"error": f"{type(error).__name__}: {error}"}


class GeminiChat:
    """Uses the same Google login as BigQuery, so there is no API key."""

    def __init__(self, instructions, tools):
        from google import genai

        # enterprise=True means: use my Google Cloud project, not an AI Studio API key
        self._client = genai.Client(enterprise=True, project=PROJECT_ID, location=GEMINI_LOCATION)
        self._chat = self._client.chats.create(
            model=GEMINI_MODEL,
            config={"system_instruction": instructions, "tools": tools, "temperature": 0},
        )

    def send(self, message):
        from google.genai import errors

        try:
            # The Gemini library runs the tools by itself
            return self._chat.send_message(message).text or NO_ANSWER
        except errors.APIError as error:
            raise LLMError(str(error)) from None


class AutoChat:
    """Gemini first. If it fails, the rest of this conversation uses Ollama."""

    def __init__(self, instructions, tools):
        self._instructions, self._tools = instructions, tools
        self._history = []  # questions and answers so far, to hand over to Ollama
        self._backup = None
        self._gemini = None

    def send(self, message):
        if self._backup is None:
            try:
                if self._gemini is None:
                    self._gemini = GeminiChat(self._instructions, self._tools)
                answer = self._gemini.send(message)
                self._history += [{"role": "user", "content": message},
                                  {"role": "assistant", "content": answer}]
                return answer
            except Exception as error:  # whatever went wrong, the backup may still work
                print(f"   [Gemini failed, switching to Ollama. Reason: {str(error)[:200]}]")
                self._backup = OllamaChat(self._instructions, self._tools, self._history)
        return self._backup.send(message)


PROVIDERS = {"auto": AutoChat, "gemini": GeminiChat, "ollama": OllamaChat}


def new_chat(instructions, tools=()):
    """Start a conversation with the LLM chosen in the config."""
    if LLM_PROVIDER not in PROVIDERS:
        raise ValueError(f"LLM_PROVIDER must be one of {', '.join(PROVIDERS)}, not {LLM_PROVIDER!r}")
    return PROVIDERS[LLM_PROVIDER](instructions, list(tools))


if __name__ == "__main__":
    print(f"Asking {LLM_PROVIDER}... (the first time is slow, the model has to load)")
    try:
        print(new_chat("Answer in one short sentence.").send("Say hello to MarketLens."))
    except LLMError as llm_error:
        print(f"LLM error: {llm_error}")
