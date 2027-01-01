# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright: (c) 2027, Richard Lynch
# GNU General Public License v3.0+ (see https://www.gnu.org/licenses/gpl-3.0.txt)
"""The verdicts of the role prove_mcp_app: what is wrong with an app's answers, as sentences.

An empty list means that the answer proves what it should. Each function gets what
ansible.builtin.uri registered (`status`, `content`, `json`). A sentence never quotes an answer's
text, because a tool's answer can be somebody's data; it names statuses, tools and the values of
readiness parts only.
"""

from __future__ import annotations

import json


def _message(answer: dict) -> dict:
    """The JSON-RPC answer, which is the whole body or a `data:` line of an event stream."""
    for line in [answer.get("content") or "", *(answer.get("content") or "").splitlines()]:
        try:
            message = json.loads(line.removeprefix("data:"))
        except ValueError:
            continue  # an `event:` line, a ping or a page that is not MCP: no answer so far
        if isinstance(message, dict) and "id" in message:
            return message
    return {}


def mcp_proof_ready(answer: dict, wanted: dict) -> list[str]:
    """`wanted`: a part, as a dotted path into the readiness answer, and the value it must have."""
    problems = []
    for path, value in wanted.items():
        found = answer.get("json")
        for key in path.split("."):
            found = found.get(key) if isinstance(found, dict) else None
        if found != value:
            problems.append(f"{path} is {json.dumps(found)}, not {json.dumps(value)}")
    return problems


def mcp_proof_tools(answer: dict, must: list, must_not: list) -> list[str]:
    if answer.get("status") != 200:
        return [f"tools/list answers {answer.get('status')}, not 200"]
    result = _message(answer).get("result")
    tools = result.get("tools") if isinstance(result, dict) else None
    if not tools:
        return ["tools/list answers with no tools"]
    if result.get("nextCursor"):
        return ["tools/list answers in pages, so what it must not serve cannot be ruled out"]
    names = {tool.get("name") for tool in tools}
    return [f"{name} is missing" for name in must if name not in names] + [
        f"{name} is served, and must not be" for name in must_not if name in names
    ]


def mcp_proof_refused(answer: dict) -> list[str]:
    if answer.get("status") == 401:
        return []
    return [f"the call is answered with {answer.get('status')}, not 401"]


def mcp_proof_called(answer: dict) -> list[str]:
    if answer.get("status") != 200:
        return [f"the call is answered with {answer.get('status')}, not 200"]
    result = _message(answer).get("result")
    if not isinstance(result, dict) or not result.get("content"):
        return ["the call has no result"]
    return ["the tool answers with an error"] if result.get("isError") else []


class FilterModule:
    def filters(self):
        return {
            "mcp_proof_ready": mcp_proof_ready,
            "mcp_proof_tools": mcp_proof_tools,
            "mcp_proof_refused": mcp_proof_refused,
            "mcp_proof_called": mcp_proof_called,
        }
