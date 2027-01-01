# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the comparison of the hosting firewall's script with the kernel's rules.

LIVE is what `iptables -S` (1.8.10, nf_tables) printed after SCRIPT ran; that the two forms still meet
on a real kernel is roles/service_hosting/tests/boot's to show. Here: what must count as different.

Run: python -m pytest tests/unit -q (from the collection root)
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "plugins", "filter"))

from hosting import hosting_firewall_diff  # noqa: E402

SCRIPT = """#!/bin/sh
# Managed by service_hosting -- do not edit.
set -eu
IPT=iptables

$IPT -N HOSTING-FW 2>/dev/null || true
$IPT -F HOSTING-FW
$IPT -N HOSTING-IN 2>/dev/null || true
$IPT -F HOSTING-IN

$IPT -A HOSTING-FW -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
for b in docker0 'br-+' 'hst-+'; do
  $IPT -A HOSTING-FW -i "$b" -d 192.0.2.53 -p udp --dport 53 -j RETURN
  $IPT -A HOSTING-FW -i "$b" -d 192.0.2.53 -p tcp --dport 53 -j RETURN
done
$IPT -A HOSTING-FW -i hst-a-console -s 203.0.113.2 -d 198.51.100.9/32 -p tcp --dport 7443 -j RETURN
$IPT -A HOSTING-FW -i hst-a-console -s 203.0.113.2 -d 198.51.100.77/24 -p TCP --dport 7500:7510 -j RETURN
for b in docker0 'br-+' 'hst-+'; do
  $IPT -A HOSTING-FW -i "$b" -d 198.51.100.0/24 -j DROP
done
$IPT -A HOSTING-FW -s 192.0.2.3 -p tcp -m conntrack --ctorigdstport 8080 -j RETURN
$IPT -A HOSTING-FW -p tcp -m conntrack --ctstate NEW --ctorigdstport 8080 -m conntrack --ctstate DNAT -j DROP
$IPT -A HOSTING-FW -j RETURN

$IPT -A HOSTING-IN -i docker0 -m conntrack --ctstate NEW -j DROP
$IPT -A HOSTING-IN -j RETURN

$IPT -C DOCKER-USER -j HOSTING-FW 2>/dev/null || $IPT -I DOCKER-USER 1 -j HOSTING-FW
$IPT -C INPUT -j HOSTING-IN 2>/dev/null || $IPT -I INPUT 1 -j HOSTING-IN
"""

GRANT = "-A HOSTING-FW -s 203.0.113.2/32 -d 198.51.100.9/32 -i hst-a-console -p tcp -m tcp --dport 7443 -j RETURN"
LIVE = """-P INPUT ACCEPT
-P FORWARD DROP
-N DOCKER
-N DOCKER-USER
-N HOSTING-FW
-N HOSTING-IN
-A INPUT -j HOSTING-IN
-A FORWARD -j DOCKER-USER
-A DOCKER -d 203.0.113.2/32 ! -i hst-a-console -o hst-a-console -p tcp -m tcp --dport 80 -j ACCEPT
-A DOCKER-USER -j HOSTING-FW
-A HOSTING-FW -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN
-A HOSTING-FW -d 192.0.2.53/32 -i docker0 -p udp -m udp --dport 53 -j RETURN
-A HOSTING-FW -d 192.0.2.53/32 -i docker0 -p tcp -m tcp --dport 53 -j RETURN
-A HOSTING-FW -d 192.0.2.53/32 -i br-+ -p udp -m udp --dport 53 -j RETURN
-A HOSTING-FW -d 192.0.2.53/32 -i br-+ -p tcp -m tcp --dport 53 -j RETURN
-A HOSTING-FW -d 192.0.2.53/32 -i hst-+ -p udp -m udp --dport 53 -j RETURN
-A HOSTING-FW -d 192.0.2.53/32 -i hst-+ -p tcp -m tcp --dport 53 -j RETURN
%s
-A HOSTING-FW -s 203.0.113.2/32 -d 198.51.100.0/24 -i hst-a-console -p tcp -m tcp --dport 7500:7510 -j RETURN
-A HOSTING-FW -d 198.51.100.0/24 -i docker0 -j DROP
-A HOSTING-FW -d 198.51.100.0/24 -i br-+ -j DROP
-A HOSTING-FW -d 198.51.100.0/24 -i hst-+ -j DROP
-A HOSTING-FW -s 192.0.2.3/32 -p tcp -m conntrack --ctorigdstport 8080 -j RETURN
-A HOSTING-FW -p tcp -m conntrack --ctstate NEW --ctorigdstport 8080 -m conntrack --ctstate DNAT -j DROP
-A HOSTING-FW -j RETURN
-A HOSTING-IN -i docker0 -m conntrack --ctstate NEW -j DROP
-A HOSTING-IN -j RETURN
""" % GRANT


def _rules(diff):
    return [line for line in diff if line.startswith(("-", "+")) and line[:3] not in ("---", "+++")]


def test_the_script_and_what_it_leaves_in_the_kernel_are_the_same():
    assert hosting_firewall_diff(LIVE, SCRIPT) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ("203.0.113.2/32 -d 198.51.100.9/32", "203.0.113.3/32 -d 198.51.100.9/32"),
        ("198.51.100.9/32", "198.51.100.8/31"),
        ("-i hst-a-console -p tcp -m tcp --dport 7443", "-i hst-+ -p tcp -m tcp --dport 7443"),
        ("--dport 7443", "--dport 7444"),
        ("--dport 7443 -j RETURN", "--dport 7443 -j DROP"),
        ("-p tcp -m tcp --dport 7443", "-p udp -m udp --dport 7443"),
        ("-s 203.0.113.2/32 -d 198.51.100.9/32", "! -s 203.0.113.2/32 -d 198.51.100.9/32"),
        ("--dport 7443", "--dport 7443 -m comment --comment 'by hand'"),
        ("--ctorigdstport 8080 -j RETURN", "--ctorigdstport 8081 -j RETURN"),
        ("RELATED,ESTABLISHED", "NEW,RELATED,ESTABLISHED"),
    ],
)
def test_one_changed_rule_is_one_rule_out_and_one_in(old, new):
    assert old in LIVE
    changed = _rules(hosting_firewall_diff(LIVE.replace(old, new, 1), SCRIPT))
    assert sorted(line[0] for line in changed) == ["+", "-"]


def test_a_missing_an_extra_and_a_repeated_rule_are_each_named():
    want = GRANT.replace(" -m tcp", "")
    assert _rules(hosting_firewall_diff(LIVE.replace(GRANT + "\n", ""), SCRIPT)) == ["+" + want]
    twice = LIVE.replace(GRANT, GRANT + "\n" + GRANT)
    assert _rules(hosting_firewall_diff(twice, SCRIPT)) == ["-" + want]


def test_the_order_inside_a_chain_counts():
    # The drop ahead of the grant: the same rules, and the grant is dead.
    drop = "-A HOSTING-FW -d 198.51.100.0/24 -i hst-+ -j DROP\n"
    moved = LIVE.replace(drop, "").replace(GRANT, drop + GRANT)
    assert _rules(hosting_firewall_diff(moved, SCRIPT))


@pytest.mark.parametrize("hook", ["-A INPUT -j HOSTING-IN", "-A DOCKER-USER -j HOSTING-FW"])
def test_a_chain_that_nothing_jumps_to_is_a_difference(hook):
    assert _rules(hosting_firewall_diff(LIVE.replace(hook + "\n", ""), SCRIPT)) == ["+" + hook]


def test_a_guest_without_the_firewall_gets_every_rule():
    diff = _rules(hosting_firewall_diff("-P INPUT ACCEPT\n-N DOCKER-USER\n", SCRIPT))
    assert len(diff) == 19
    assert all(line.startswith("+") for line in diff)


@pytest.mark.parametrize(
    "line",
    [
        "$IPT -I HOSTING-FW 1 -j ACCEPT",
        "$IPT -D HOSTING-FW 1",
        "$IPT -P FORWARD ACCEPT",
        "iptables -F",
        "if true; then",
        "$IPT -C INPUT -j HOSTING-IN 2>/dev/null || $IPT -I FORWARD 1 -j HOSTING-IN",
        "for b in docker0; do",
    ],
)
def test_a_script_line_that_is_not_understood_is_refused(line):
    with pytest.raises(ValueError):
        hosting_firewall_diff(LIVE, SCRIPT + line + "\n")


def test_an_empty_script_is_refused():
    with pytest.raises(ValueError, match="no rules"):
        hosting_firewall_diff(LIVE, "")
