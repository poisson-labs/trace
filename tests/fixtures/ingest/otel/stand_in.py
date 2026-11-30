"""A stand-in for the OpenAI Chat Completions API, served on 127.0.0.1, for the OpenTelemetry
captures. It reads no network, holds no key and calls no model.

    python stand_in.py [--port 8811] [--version 1.0.0]

or, from a capture script, ``StandIn(version).start()`` in a thread of the capturing process.

It answers ``POST /v1/chat/completions``, plain or streamed (``"stream": true``, with a usage
chunk when ``stream_options.include_usage`` asks for one), deterministically, from the case
named in the conversation's latest user message (``PLANTED-PROMPT-cNN``, see ``task.py``) and
from how many tool results came after it. Each case follows the script in
``task.plan``: one tool call a turn, then an answer. The planted failures are the model's own:
case c05 of the old version is answered 429, and case c08 finishes ``content_filter`` with no
answer. A tool's failure is the tool's (``task.py`` raises it); the script only knows it is
coming, so the answer that follows it says the agent could not finish.

The model id it reports is ``gpt-4o-mini``, a real one, so tools that price by model name
price its token counts; nothing is sent to OpenAI.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import task  # loaded by the capture script, or found beside this file when it is run itself

MODEL = "gpt-4o-mini"
CASE = re.compile(r"PLANTED-PROMPT-(c\d\d)")
_ids = itertools.count(1)


def _text(content: Any) -> str:
    """The text of a message's content, whether a string or a list of parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return ""


def _turn(messages: list[dict[str, Any]]) -> tuple[str | None, int]:
    """The case of the conversation's latest turn (the last user message that names one) and how
    many tool results came after it. A multi-turn chat asks a new case each turn."""
    for at in range(len(messages) - 1, -1, -1):
        if messages[at].get("role") == "user":
            found = CASE.search(_text(messages[at].get("content")))
            if found:
                return found.group(1), sum(1 for m in messages[at:] if m.get("role") == "tool")
    for message in messages:  # a framework that folds the task into its system prompt
        found = CASE.search(_text(message.get("content")))
        if found:
            return found.group(1), sum(1 for m in messages if m.get("role") == "tool")
    return None, 0


def _usage(messages: list[dict[str, Any]], completion: int) -> dict[str, Any]:
    prompt = 20 + len(json.dumps(messages)) // 4
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion,
            "prompt_tokens_details": {"cached_tokens": 0, "audio_tokens": 0},
            "completion_tokens_details": {"reasoning_tokens": 0, "audio_tokens": 0,
                                          "accepted_prediction_tokens": 0, "rejected_prediction_tokens": 0}}


def answer(body: dict[str, Any], version: str) -> tuple[int, dict[str, Any]]:
    """The status and the reply for one request: ``{"error": …}`` for a failure, else
    ``{"content", "tool_call", "finish_reason", "usage"}``."""
    messages = body.get("messages") or []
    case, results = _turn(messages)
    if case is None:
        return 400, {"error": {"message": "the stand-in answers only the capture's cases", "type": "invalid_request_error",
                               "code": "unknown_case"}}
    step = task.plan(case, version, results)
    if step == "rate_limit":
        return 429, {"error": {"message": f"PLANTED-ERROR Rate limit reached for {MODEL} on requests per min (RPM): "
                                          "Limit 3, Used 3, Requested 1.", "type": "requests", "code": "rate_limit_exceeded"}}
    if step in task.TOOLS:
        arguments = task.arguments(step, case)
        return 200, {"content": None, "tool_call": {"id": f"call_{case}_{results}", "name": step,
                                                    "arguments": json.dumps(arguments)},
                     "finish_reason": "tool_calls", "usage": _usage(messages, 18)}
    if step == "content_filter":
        return 200, {"content": None, "tool_call": None, "finish_reason": "content_filter", "usage": _usage(messages, 0)}
    text = task.reply(case, version, step)
    return 200, {"content": text, "tool_call": None, "finish_reason": "stop", "usage": _usage(messages, len(text) // 4)}


class StandIn:
    """The server, run in a daemon thread of the process that captures."""

    def __init__(self, version: str = "1.0.0", port: int = 0) -> None:
        self.version = version
        self.requests = 0
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_GET(self) -> None:
                if self.path.rstrip("/").endswith("/models"):
                    self._json(200, {"object": "list", "data": [{"id": MODEL, "object": "model", "owned_by": "stand-in"}]})
                else:
                    self._json(404, {"error": {"message": "not found", "type": "invalid_request_error"}})

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                stand_in.requests += 1
                if not self.path.rstrip("/").endswith("/chat/completions"):
                    self._json(404, {"error": {"message": f"the stand-in does not serve {self.path}",
                                               "type": "invalid_request_error"}})
                    return
                status, reply = answer(body, stand_in.version)
                time.sleep(0.02)
                if status != 200:
                    self._json(status, reply, {"retry-after": "0"})
                elif body.get("stream"):
                    include = bool((body.get("stream_options") or {}).get("include_usage"))
                    self._stream(reply, include)
                else:
                    self._json(200, _completion(reply))

            def _json(self, status: int, payload: dict[str, Any], headers: dict[str, str] | None = None) -> None:
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("x-request-id", f"req_standin_{stand_in.requests}")
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            def _stream(self, reply: dict[str, Any], include_usage: bool) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                ident, created = f"chatcmpl-standin{next(_ids)}", int(time.time())

                def send(delta: dict[str, Any] | None, finish: str | None = None, usage: dict[str, Any] | None = None) -> None:
                    chunk: dict[str, Any] = {"id": ident, "object": "chat.completion.chunk", "created": created,
                                             "model": MODEL, "system_fingerprint": "fp_standin",
                                             "choices": [] if delta is None else
                                             [{"index": 0, "delta": delta, "logprobs": None, "finish_reason": finish}]}
                    if usage is not None:
                        chunk["usage"] = usage
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(0.005)

                send({"role": "assistant", "content": "", "refusal": None})
                call = reply["tool_call"]
                if call:
                    send({"tool_calls": [{"index": 0, "id": call["id"], "type": "function",
                                          "function": {"name": call["name"], "arguments": ""}}]})
                    send({"tool_calls": [{"index": 0, "function": {"arguments": call["arguments"]}}]})
                elif reply["content"]:
                    words = reply["content"].split(" ")
                    half = len(words) // 2
                    send({"content": " ".join(words[:half]) + " "})
                    send({"content": " ".join(words[half:])})
                send({}, reply["finish_reason"])
                if include_usage:
                    send(None, usage=reply["usage"])
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def start(self) -> StandIn:
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def _completion(reply: dict[str, Any]) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": reply["content"], "refusal": None, "annotations": []}
    if reply["tool_call"]:
        call = reply["tool_call"]
        message["tool_calls"] = [{"id": call["id"], "type": "function",
                                  "function": {"name": call["name"], "arguments": call["arguments"]}}]
    return {"id": f"chatcmpl-standin{next(_ids)}", "object": "chat.completion", "created": int(time.time()),
            "model": MODEL, "system_fingerprint": "fp_standin", "service_tier": "default",
            "choices": [{"index": 0, "message": message, "logprobs": None, "finish_reason": reply["finish_reason"]}],
            "usage": reply["usage"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8811)
    parser.add_argument("--version", default="1.0.0", choices=sorted(task.VERSIONS.values()))
    args = parser.parse_args()
    server = StandIn(args.version, args.port)
    print(f"stand-in on {server.base_url}, version {args.version}", flush=True)
    try:
        server.server.serve_forever()
    except KeyboardInterrupt:
        pass
