# SPDX-License-Identifier: GPL-3.0-or-later
"""The firewall entrypoint on a guest with a real systemd and a real iptables.

What a render cannot show: that the kernel prints the script's rules in the form the role compares,
that a preview names exactly what an apply changes, and that an apply writes two files and no more.
Run: roles/service_hosting/tests/boot/run.sh
"""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLLECTION = HERE.parents[3]
IMAGE = "service-hosting-firewall-boot"
SAME = "No difference against the live firewall."
PROVEN = "The live firewall is the rendered one, rule for rule."
WRITTEN = {
    "/usr/local/sbin/hosting-firewall.sh",
    "/etc/systemd/system/hosting-firewall.service",
    "/etc/systemd/system/multi-user.target.wants/hosting-firewall.service",
}

PLAY = """
- hosts: guest
  gather_facts: false
  tasks:
    - ansible.builtin.include_role:
        name: richard_lynch.services.service_hosting
        tasks_from: firewall
"""

VARS = {
    "hosting_tiers": {
        "dev": {"entrypoint_port": 8080, "bridge": "hst-dev"},
        "prod": {"entrypoint_port": 8081, "bridge": "hst-prod"},
    },
    "hosting_ingress_sources": ["192.0.2.3", "192.0.2.2"],
    "hosting_egress_allow": [
        {
            "app": "console",
            "service": "api",
            "subnet": "203.0.113.0/28",
            "address": "203.0.113.2",
            "cidr": "198.51.100.9/32",
            "ports": [7443, "7500:7510"],
        },
        {
            "app": "dynamic-mcp",
            "service": "api",
            "subnet": "203.0.113.16/28",
            "address": "203.0.113.18",
            "destinations": [
                {"cidr": "198.51.100.10/32", "ports": [4000]},
                {"cidr": "198.51.100.77/255.255.255.0", "ports": [53], "proto": "UDP"},
            ],
        },
    ],
}
NEW = {
    "app": "new-app",
    "service": "api",
    "subnet": "203.0.113.32/28",
    "address": "203.0.113.34",
    "cidr": "198.51.100.11/32",
    "ports": [443],
}
NEW_RULE = "-A HOSTING-FW -s 203.0.113.34/32 -d 198.51.100.11/32 -i hst-a-new-app -p tcp --dport 443 -j RETURN"


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True).stdout


class Firewall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docker("build", "--tag", IMAGE, str(HERE))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        # The collection under its own name, wherever this checkout is.
        namespace = self.tmp / "ac/ansible_collections/richard_lynch"
        namespace.mkdir(parents=True)
        (namespace / "services").symlink_to(COLLECTION)
        (self.tmp / "play.yml").write_text(PLAY)
        self.guest = docker(
            "run", "--detach", "--privileged", "--cgroupns=private", "--tmpfs=/run", IMAGE
        ).strip()
        self.addCleanup(docker, "rm", "--force", "--volumes", self.guest)
        for dummy in range(60):
            # Some unit always fails in a container: what counts is that the boot is over.
            if self.sh("systemctl is-system-running || true").strip() in ("running", "degraded"):
                break
            time.sleep(0.5)
        else:
            self.fail("systemd did not come up in the guest")
        self.sh("systemctl start docker")

    def sh(self, script: str) -> str:
        return docker("exec", self.guest, "sh", "-c", script)

    def rules(self) -> str:
        return self.sh("iptables -S")

    def role(self, *flags: str, grants: list | None = None) -> tuple[int, str, int]:
        """(return code, output, changed tasks) of one run of the entrypoint."""
        given = copy.deepcopy(VARS)
        given["hosting_egress_allow"] += grants or []
        (self.tmp / "vars.json").write_text(json.dumps(given))
        inherited = os.environ.get("ANSIBLE_COLLECTIONS_PATH", "")
        env = os.environ | {
            "ANSIBLE_COLLECTIONS_PATH": os.pathsep.join(filter(None, [str(self.tmp / "ac"), inherited])),
            "ANSIBLE_FORCE_COLOR": "0",
            "ANSIBLE_NOCOLOR": "1",
        }
        inventory = (
            f"guest ansible_host={self.guest} ansible_connection=community.docker.docker"
            " ansible_python_interpreter=/usr/bin/python3\n"
        )
        (self.tmp / "inventory").write_text(inventory)
        done = subprocess.run(
            ["ansible-playbook", "-i", "inventory", "-e", "@vars.json", "play.yml", *flags],
            cwd=self.tmp, env=env, capture_output=True, text=True, check=False,
        )  # fmt: skip
        out = done.stdout + done.stderr
        changed = re.search(r"changed=(\d+)", out)
        self.assertIsNotNone(changed, out)
        return done.returncode, out, int(changed[1])

    def difference(self, out: str) -> list[str]:
        """The rules the preview prints, each as it is in the message's JSON."""
        return re.findall(r'"([+-]-A [^"]*)"', out)

    def test_a_first_apply_writes_its_files_and_is_proven_and_then_changes_nothing(self):
        self.sh("touch /marker && sleep 1")
        code, out, dummy = self.role()
        self.assertEqual(code, 0, out)
        self.assertIn(PROVEN, out)
        found = self.sh("find /etc /usr /opt /srv /var/lib /root -newer /marker ! -type d")
        mine = {path for path in found.split() if "/.ansible/" not in path}
        self.assertEqual(mine, WRITTEN)

        for flags in (["--check"], []):
            code, out, changed = self.role(*flags)
            self.assertEqual((code, changed), (0, 0), out)
            self.assertIn(SAME, out)

    def test_a_new_grant_is_one_rule_in_the_preview_and_in_the_kernel(self):
        self.assertEqual(self.role()[0], 0)
        before = self.rules()
        code, out, changed = self.role("--check", grants=[NEW])
        self.assertEqual(code, 0, out)
        self.assertGreater(changed, 0)
        self.assertEqual(self.difference(out), ["+" + NEW_RULE])
        self.assertEqual(self.rules(), before)

        code, out, dummy = self.role(grants=[NEW])
        self.assertEqual(code, 0, out)
        added = set(self.rules().splitlines()) - set(before.splitlines())
        self.assertEqual(added, {NEW_RULE.replace("-p tcp", "-p tcp -m tcp")})

        # Left out again, it is the one rule that goes.
        code, out, dummy = self.role("--check")
        self.assertEqual(self.difference(out), ["-" + NEW_RULE])

    def test_a_kernel_that_left_the_script_is_seen_and_mended_though_no_file_changes(self):
        self.assertEqual(self.role()[0], 0)
        before = self.rules()
        self.sh("iptables -I HOSTING-FW 2 -i br-+ -d 198.51.100.0/24 -j RETURN")
        self.sh("iptables -D INPUT -j HOSTING-IN")
        code, out, dummy = self.role("--check")
        self.assertEqual(code, 0, out)
        self.assertEqual(
            self.difference(out),
            ["--A HOSTING-FW -d 198.51.100.0/24 -i br-+ -j RETURN", "+-A INPUT -j HOSTING-IN"],
        )
        self.assertEqual(self.role()[0], 0)
        self.assertEqual(self.rules(), before)
        self.assertEqual(self.role()[2], 0)

    def test_an_apply_whose_rules_did_not_all_arrive_fails(self):
        # An iptables that says yes and adds nothing for one port.
        lie = '#!/bin/sh\ncase "$*" in *"--dport 4000"*) exit 0 ;; esac\nexec /usr/sbin/iptables "$@"\n'
        (self.tmp / "iptables").write_text(lie)
        (self.tmp / "iptables").chmod(0o755)
        docker("cp", str(self.tmp / "iptables"), f"{self.guest}:/usr/local/sbin/iptables")
        code, out, dummy = self.role()
        self.assertNotEqual(code, 0, out)
        self.assertIn("The live firewall is not the rendered one", out)
        self.assertIn("--dport 4000", out.partition("is not the rendered one")[2])


if __name__ == "__main__":
    unittest.main()
