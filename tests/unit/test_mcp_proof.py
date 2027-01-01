# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the verdicts of prove_mcp_app (plugins/filter/mcp_proof.py).

One case for an answer that proves what it should, and one for each way it can be wrong.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "plugins", "filter"))

from mcp_proof import (  # noqa: E402
    mcp_proof_called,
    mcp_proof_ready,
    mcp_proof_refused,
    mcp_proof_tools,
)


def answer(result, status=200, **more):
    return {"status": status, "content": json.dumps({"jsonrpc": "2.0", "id": 1, "result": result, **more})}


def stream(result):
    return {"status": 200, "content": f": ping\r\nevent: message\r\ndata: {answer(result)['content']}\r\n\r\n"}


NESTED = {"accounts": {"code-is-magic": {"reader": {"status": "ok"}, "writer": {"status": "no token"}}}}


@pytest.mark.parametrize(
    ("body", "wanted", "problems"),
    [
        ({"status": "ok", "failing": []}, {"status": "ok", "failing": []}, []),
        (NESTED, {"accounts.code-is-magic.reader.status": "ok"}, []),
        (NESTED, {"accounts.code-is-magic.writer.status": "ok"}, ['accounts.code-is-magic.writer.status is "no token", not "ok"']),
        ({"status": "not ready", "failing": ["store"]}, {"failing": []}, ['failing is ["store"], not []']),
        ({"status": "ok"}, {"status.deeper": "ok"}, ['status.deeper is null, not "ok"']),
        (["ok"], {"status": "ok"}, ['status is null, not "ok"']),
        (None, {"status": "ok"}, ['status is null, not "ok"']),  # a page that is not JSON
    ],
)
def test_ready(body, wanted, problems):
    assert mcp_proof_ready({"json": body} if body is not None else {}, wanted) == problems


TOOLS = {"tools": [{"name": "search"}, {"name": "label"}]}


@pytest.mark.parametrize(
    ("given", "problems"),
    [
        (answer(TOOLS), []),
        (stream(TOOLS), []),
        (answer({"tools": [{"name": "label"}]}), ["search is missing"]),
        (answer({"tools": [*TOOLS["tools"], {"name": "delete"}]}), ["delete is served, and must not be"]),
        (answer({**TOOLS, "nextCursor": "2"}), ["tools/list answers in pages, so what it must not serve cannot be ruled out"]),
        (answer({"tools": []}), ["tools/list answers with no tools"]),
        (answer(None, error={"code": 1}), ["tools/list answers with no tools"]),
        ({"status": 200, "content": "<html>"}, ["tools/list answers with no tools"]),
        ({"status": 200}, ["tools/list answers with no tools"]),
        (answer(TOOLS, 503), ["tools/list answers 503, not 200"]),
        ({"status": -1}, ["tools/list answers -1, not 200"]),  # no connection
    ],
)
def test_tools(given, problems):
    assert mcp_proof_tools(given, ["search"], ["delete"]) == problems


@pytest.mark.parametrize("status", [200, 403, 404, 500, -1])
def test_only_a_401_is_a_refusal(status):
    assert mcp_proof_refused({"status": 401}) == []
    assert mcp_proof_refused({"status": status}) == [f"the call is answered with {status}, not 401"]


TEXT = [{"type": "text", "text": "somebody's mail"}]


@pytest.mark.parametrize(
    ("given", "problems"),
    [
        (answer({"content": TEXT}), []),
        (stream({"content": TEXT}), []),
        (answer({"content": TEXT, "isError": True}), ["the tool answers with an error"]),
        (answer(None, error={"message": "somebody's mail"}), ["the call has no result"]),
        (answer({"content": TEXT}, 401), ["the call is answered with 401, not 200"]),
    ],
)
def test_called(given, problems):
    assert mcp_proof_called(given) == problems
