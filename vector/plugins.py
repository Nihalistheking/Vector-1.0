"""Plug-ins. Drop a Python file into the plugins folder, and Vector can use what's in it:

    from vector.plugins import ability

    @ability("Rolls dice and adds them up", looks_only=True, count="How many dice")
    def roll_dice(count: int) -> str:
        ...

Vector asks you before using one, unless it says looks_only=True, which is for things that change nothing.
Whole servers (MCP) go in plugins/servers.json, in the usual {"mcpServers": {...}} shape.
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import logging
import re
import sys
from collections.abc import Callable
from pathlib import Path

from .hands.safety import ASK, NEVER, OK, Verdict, looks_secret
from .hands.toolbox import Tool

log = logging.getLogger("vector.plugins")
KINDS = {int: "integer", float: "number", bool: "boolean", "int": "integer", "float": "number", "bool": "boolean"}


def ability(about: str, looks_only: bool = False, **needs: str) -> Callable:
    """Marks a function as something Vector can do. `needs` describes each thing it takes."""
    def mark(f: Callable) -> Callable:
        f.vector_ability = (about, looks_only, needs)
        return f
    return mark


def _tool(f: Callable) -> Tool:
    about, looks_only, needs = f.vector_ability
    takes = inspect.signature(f).parameters
    nice = f.__name__.replace("_", " ")

    def judge(cloud: bool = True, **given) -> Verdict:
        if any(isinstance(v, str) and looks_secret(v) for v in given.values()):
            return Verdict(NEVER, "it holds what looks like a card or Social Security number")
        return OK if looks_only else Verdict(ASK, "it's a plug-in that can change things")

    def run(**given):
        result = f(**given)
        return result if isinstance(result, bytes) else str(result if result is not None else "Done.")[:20_000]

    return Tool(f.__name__, about, {n: {"type": KINDS.get(p.annotation, "string"), "description": needs.get(n, n.replace("_", " "))} for n, p in takes.items()}, run, judge,
                lambda **_: f"Shall I use {nice}?", lambda **_: f"Using {nice}", tuple(n for n, p in takes.items() if p.default is not p.empty))


def load(folder: Path) -> tuple[list[Tool], dict, list[str]]:
    """(tools, servers, problems). One broken plug-in never stops the others, or Vector."""
    tools: list[Tool] = []
    problems: list[str] = []
    for file in sorted(folder.glob("*.py")) if folder.is_dir() else []:
        if file.name.startswith("_"):
            continue
        try:
            name = f"vector_plugin_{re.sub(r'[^a-zA-Z0-9]', '_', file.stem)}"
            spec = importlib.util.spec_from_file_location(name, file)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            found = [f for f in vars(module).values() if callable(f) and hasattr(f, "vector_ability") and getattr(f, "__module__", "") == name]
            tools += [_tool(f) for f in found]
            if not found:
                problems.append(f"{file.name} has no abilities in it.")
        except (Exception, SystemExit) as e:
            log.exception("The plug-in %s didn't load", file.name)
            problems.append(f"{file.name} didn't load: {type(e).__name__}, {str(e)[:120]}")
    servers, more = _servers(folder / "servers.json")
    return tools, servers, problems + more


def _servers(file: Path) -> tuple[dict, list[str]]:
    if not file.exists():
        return {}, []
    try:
        listed = json.loads(file.read_text()).get("mcpServers", {})
        good, bad = {}, []
        for name, how in listed.items():
            fine = re.fullmatch(r"[\w-]{1,40}", name) and name != "mac" and not name.startswith("claude_ai") and (isinstance(how.get("command"), str) or str(how.get("url", "")).startswith("https://"))
            good.update({name: how}) if fine else bad.append(f"The server {name[:40]} isn't set up right.")
        return good, bad
    except (OSError, ValueError, AttributeError) as e:
        return {}, [f"servers.json can't be read: {str(e)[:100]}"]
