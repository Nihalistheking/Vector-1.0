"""Claude, through Anthropic's own kit, signed in with your plan.

It keeps one conversation open for each effort level, so answers start in under a second. Vector gives it only the
tools listed here, and it never sees your Claude Code settings, your files, or anything marked private.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import subprocess
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Lock, Thread
from urllib.parse import urlparse

from ..core.choices import read_file, save_file
from ..core.config import ROOT
from .base import Brain, BrainError

log = logging.getLogger("vector.claude")
FOLDER = ROOT / "data" / "claude"   # an empty place to work, so it doesn't pick up instructions from any project
LIMITS = ROOT / "data" / "limits.json"
IDLE_SECONDS = 15 * 60
LONGEST = 40                         # messages before a conversation starts fresh with a recap
END = object()


class _Line:
    """One open conversation at one effort level."""
    def __init__(self, client, system: str) -> None:
        self.client, self.system = client, system
        self.known: set[str] = set()  # what has been said in it, so it's only told what it missed
        self.used = time.monotonic()
        self.busy = asyncio.Lock()


class ClaudeBrain(Brain):
    cloud = True
    shows_working = False  # it thinks privately, and must not be asked to write its thinking out

    def __init__(self, settings: dict) -> None:
        super().__init__(settings)
        self.model = settings.get("model", "claude-opus-5-6")
        self.keep_back = float(settings.get("keep_back_percent", 10))
        self.limits: dict = read_file(LIMITS, {})
        self.signed_in: bool | None = None  # not checked yet
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lines: dict[str, _Line] = {}
        self._lock = Lock()
        self.hands = None                  # what it can do on this Mac (see vector/hands)
        self.on_limits = lambda limits: None

    # Whether it can be used.
    def unavailable_reason(self) -> str | None:
        if self.signed_in is False:
            return "Claude isn't signed in."
        tight = self.tightest()
        if tight and tight["left"] < self.keep_back:
            return f"Claude is nearly used up until {tight['until']}."
        return None

    def tightest(self) -> dict | None:
        """The window with the least left: the last five hours, or this week."""
        now = time.time()
        open_ = [{"left": round(100 * (1 - w["utilization"])), "window": name, "resets": w["resetsAt"], "until": _clock(w["resetsAt"])}
                 for name, w in self.limits.items() if w.get("utilization") is not None and w.get("resetsAt", 0) > now]
        return min(open_, key=lambda w: w["left"]) if open_ else None

    def check_sign_in(self) -> bool:
        try:
            out = subprocess.run([str(_program()), "auth", "status"], capture_output=True, text=True, timeout=20, env=_clean_env()).stdout
            self.signed_in = bool(json.loads(out).get("loggedIn"))
        except (OSError, ValueError, subprocess.SubprocessError, ImportError):
            log.exception("Couldn't check the Claude sign-in")
            self.signed_in = False
        return self.signed_in

    def sign_in(self) -> bool:
        """Opens Claude's own sign-in page in your browser and waits for you to finish there."""
        try:
            subprocess.run([str(_program()), "auth", "login", "--claudeai"], stdin=subprocess.DEVNULL, capture_output=True, timeout=300, env=_clean_env())
        except (OSError, subprocess.SubprocessError):
            log.exception("The Claude sign-in didn't finish")
        return self.check_sign_in()

    # Opening and closing.
    def start(self) -> None:
        with self._lock:
            if self._loop is None:
                FOLDER.mkdir(parents=True, exist_ok=True)
                self._loop = asyncio.new_event_loop()
                Thread(target=self._loop.run_forever, name="claude", daemon=True).start()
                self._tidying = self._run(self._tidy())

    def prepare(self, messages: list[dict]) -> None:
        self.start()
        if self.signed_in is None:
            self.check_sign_in()
        if not self.unavailable_reason():
            self._run(self._line(messages[0]["content"], "medium")).result(30)

    def stop(self) -> None:
        with self._lock:
            loop, self._loop = self._loop, None
        if loop:
            self._tidying.cancel()
            try:
                asyncio.run_coroutine_threadsafe(self._close_all(), loop).result(5)
            except Exception:
                log.exception("Claude didn't close cleanly")
            loop.call_soon_threadsafe(loop.stop)

    def abandon(self) -> None:
        if self._loop:
            for line in list(self._lines.values()):
                self._run(line.client.disconnect())
            time.sleep(.3)

    def _run(self, work):
        return asyncio.run_coroutine_threadsafe(work, self._loop)

    async def _tidy(self) -> None:
        while True:
            await asyncio.sleep(60)
            for effort, line in list(self._lines.items()):
                if time.monotonic() - line.used > IDLE_SECONDS and not line.busy.locked():
                    await self._close(effort)

    async def _close(self, effort: str) -> None:
        if line := self._lines.pop(effort, None):
            try:
                await line.client.disconnect()
            except Exception:
                log.debug("A Claude conversation didn't close cleanly", exc_info=True)

    async def _close_all(self) -> None:
        for effort in list(self._lines):
            await self._close(effort)

    async def _line(self, system: str, effort: str) -> _Line:
        line = self._lines.get(effort)
        if line and (line.system != system or len(line.known) > LONGEST) and not line.busy.locked():
            await self._close(effort)
            line = None
        if line is None:
            from claude_agent_sdk import ClaudeSDKClient
            client = ClaudeSDKClient(self._options(system, effort))
            await client.connect()
            line = self._lines[effort] = _Line(client, system)
        line.used = time.monotonic()
        return line

    def _options(self, system: str, effort: str):
        from claude_agent_sdk import ClaudeAgentOptions
        web = ["WebSearch", "WebFetch"]
        return ClaudeAgentOptions(
            system_prompt=system, model=self.model, effort=effort, tools=web, permission_mode="dontAsk",
            allowed_tools=web + [f"mcp__mac__{name}" for name in (self.hands.tools if self.hands else ())],
            mcp_servers={"mac": self._toolbox()} if self.hands else {}, strict_mcp_config=True, setting_sources=[], include_partial_messages=True, cwd=str(FOLDER), max_turns=60,
            extra_args={"no-session-persistence": None}, env=_blanks(), stderr=lambda text: log.debug("claude: %s", text))

    def _toolbox(self):
        """Vector's own tools. Each one goes through the safety check in vector/hands before anything happens."""
        from claude_agent_sdk import create_sdk_mcp_server, tool

        def wrap(t):
            async def run(given, name=t.name):
                result = await asyncio.to_thread(self.hands.do, name, given)
                if isinstance(result, bytes):
                    return {"content": [{"type": "image", "data": base64.b64encode(result).decode(), "mimeType": "image/jpeg"}]}
                return {"content": [{"type": "text", "text": result}]}
            return tool(t.name, t.about, {"type": "object", "properties": t.needs, "required": [k for k in t.needs if k not in t.optional]})(run)
        return create_sdk_mcp_server("mac", tools=[wrap(t) for t in self.hands.tools.values()])

    # Answering.
    def reply(self, messages: list[dict], cancel: Event, effort: str | None = None) -> Iterator[str]:
        self.start()
        out: Queue = Queue()
        effort = effort or "medium"
        task = self._run(self._talk(messages, effort, out))
        finished = False
        try:
            while not cancel.is_set():
                try:
                    piece = out.get(timeout=0.05)
                except Empty:
                    continue
                if piece is END:
                    finished = True
                    return
                if isinstance(piece, BaseException):
                    finished = True
                    raise piece if isinstance(piece, BrainError) else BrainError("I lost contact with Claude. Try that again.") from piece
                yield piece
        finally:
            if not finished and not task.done():
                self._run(self._interrupt(effort))

    async def _interrupt(self, effort: str) -> None:
        if line := self._lines.get(effort):
            try:
                await line.client.interrupt()
            except Exception:
                await self._close(effort)

    async def _talk(self, messages: list[dict], effort: str, out: Queue) -> None:
        try:
            line = await self._line(messages[0]["content"], effort)
            async with line.busy:
                await self._ask(line, messages, effort, out)
        except BrainError as e:
            out.put(e)
        except Exception as e:
            log.exception("Claude didn't answer")
            await self._close(effort)
            out.put(e)
        else:
            out.put(END)

    async def _ask(self, line: _Line, messages: list[dict], effort: str, out: Queue) -> None:
        from claude_agent_sdk import AssistantMessage, RateLimitEvent, ResultMessage, StreamEvent, ToolUseBlock
        await line.client.query(catch_up(messages[1:], line.known))
        said: list[str] = []
        async for m in line.client.receive_response():
            if isinstance(m, StreamEvent):
                kind, delta = m.event.get("type"), m.event.get("delta", {})
                if kind == "content_block_delta" and delta.get("type") == "text_delta":
                    said.append(delta["text"])
                    out.put(delta["text"])
                elif kind == "content_block_start" and m.event["content_block"].get("type") == "text" and said:
                    said.append("\n")
                    out.put("\n")  # it stopped to use a tool, so this is a new sentence
            elif isinstance(m, AssistantMessage):
                for block in m.content:
                    if isinstance(block, ToolUseBlock) and not block.name.startswith("mcp__mac__"):  # those report themselves
                        self.report(describe(block.name, block.input))
            elif isinstance(m, RateLimitEvent):
                self._note_limits(m.rate_limit_info.raw)
            elif isinstance(m, ResultMessage) and m.is_error:
                log.warning("Claude couldn't answer: %s", (m.result or m.subtype)[:300])
                await self._close(effort)  # after some errors, the rest of that conversation would fail too
                raise BrainError(friendly(m.result or ""))
        line.known.update((messages[-1]["content"].partition("\n\n(Notes from this Mac")[0], "".join(said).strip()))
        line.known.update(x["content"] for x in messages[1:])

    def _note_limits(self, raw: dict) -> None:
        windows = raw.get("unifiedWindows") or {}
        self.limits = {name: {"utilization": w.get("utilization"), "resetsAt": w.get("resetsAt", 0)} for name, w in windows.items()}
        if raw.get("status") == "rejected" and raw.get("resetsAt"):
            self.limits[raw.get("rateLimitType", "now")] = {"utilization": 1.0, "resetsAt": raw["resetsAt"]}
        save_file(LIMITS, self.limits)
        self.on_limits(self.tightest())


def catch_up(history: list[dict], known: set[str]) -> str:
    """The new question, after a short recap of anything said while this conversation wasn't listening."""
    *before, question = history
    missed = [m for m in before if m["content"] not in known]
    if not missed:
        return question["content"]
    lines = "\n".join(f"{'User' if m['role'] == 'user' else 'You'}: {m['content']}" for m in missed)
    return f"(Said earlier in this conversation:\n{lines}\n)\n\n{question['content']}"


def describe(tool: str, given: dict) -> str:
    """What it's doing, in words for the step list on screen."""
    if tool == "WebSearch":
        return f"Searching the web for “{str(given.get('query', ''))[:60]}”"
    if tool == "WebFetch":
        return f"Reading {urlparse(str(given.get('url', ''))).netloc.removeprefix('www.') or 'a page'}"
    name = tool.rsplit("__", 1)[-1].replace("_", " ")
    return name[:1].upper() + name[1:]


def friendly(problem: str) -> str:
    said = problem.lower()
    if "limit" in said or "usage" in said:
        return "Claude's limit is used up for now."
    if "login" in said or "authenticat" in said or "oauth" in said or "api key" in said:
        return "Claude needs you to sign in again."
    if "flagged" in said or "usage policy" in said:
        return "Claude wouldn't take that one."
    return "Claude had a problem with that one."


def _clock(stamp: float) -> str:
    when, now = datetime.fromtimestamp(stamp), datetime.now()
    time_ = when.strftime("%-I:%M %p").replace(":00", "")
    return time_ if when.date() == now.date() or (when - now).total_seconds() < 12 * 3600 else f"{when.strftime('%A')} at {time_}"


def _program() -> Path:
    import claude_agent_sdk
    return Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude"


def _blanks() -> dict[str, str]:
    """Makes sure only your plan's sign-in is used, never a key left lying around in the environment."""
    found = {k: "" for k in os.environ if re.match(r"ANTHROPIC_|CLAUDE", k)}
    return {**found, "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}


def _clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not re.match(r"ANTHROPIC_|CLAUDE", k)}
