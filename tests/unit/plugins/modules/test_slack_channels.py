# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the slack_channels module's suite where ansible-test looks for the tests of modules.

On a Python that only a managed host has, ansible-test runs tests/unit/plugins/modules/ and nothing
else. The suite itself stays in roles/slack_channels/tests/, beside the stub workspace it needs.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SUITE = Path(__file__).resolve().parents[4] / "roles/slack_channels/tests/test_slack_channels.py"


def test_slack_channels_suite():
    done = subprocess.run(
        [sys.executable, str(SUITE)], capture_output=True, text=True, timeout=300, check=False
    )
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-4000:]
