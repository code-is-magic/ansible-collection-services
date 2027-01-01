#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# The firewall entrypoint against a real systemd and a real iptables, in a throwaway container
# (.github/workflows/role-boot.yml runs it). Needs docker, ansible-core and community.docker.
set -euo pipefail
cd "$(dirname "$0")"
exec python -B test_firewall.py -v
