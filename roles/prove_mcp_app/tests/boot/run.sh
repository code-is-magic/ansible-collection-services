#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# The role in a real ansible-playbook, against stand-ins for the app, docker, Cloudflare and a
# gateway: everything runs on this machine, and no container is started.
# .github/workflows/role-boot.yml runs it.
set -euo pipefail
cd "$(dirname "$0")"
python -B test_proof.py -v
