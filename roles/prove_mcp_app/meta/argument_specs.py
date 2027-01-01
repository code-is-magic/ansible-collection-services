# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from ansible_devkit.argspec.models import ArgumentSpec, ArgumentSpecs, OptionSpec

# NEVER put literal Jinja delimiters in a description (Ansible templates the argspec).

argument_specs = ArgumentSpecs(
    argument_specs={
        "main": ArgumentSpec(
            short_description="Prove after a deploy that an MCP app of service_hosting works",
            description=[
                "Runs on the hosting guest and changes nothing. Fails at the first thing that is wrong,",
                "and says what. No token, key or tool result is printed.",
            ],
            version_added="3.1",
            author="Collection maintainers",
            options={
                "prove_mcp_app_definition": OptionSpec(
                    type="dict",
                    required=True,
                    description=[
                        "The app's definition, as service_hosting deploys it. Used are its name, its tier,",
                        "its health_path and the image of each of its compose services.",
                    ],
                ),
                "prove_mcp_app_tier": OptionSpec(
                    type="dict",
                    required=True,
                    description=[
                        "The app's tier, the entry of hosting_tiers. Used are suffix and entrypoint_port.",
                    ],
                ),
                "prove_mcp_app_ready_path": OptionSpec(
                    type="str",
                    default="/readyz",
                    description=["Path that answers in JSON whether the app works."],
                ),
                "prove_mcp_app_ready": OptionSpec(
                    type="dict",
                    default={"status": "ok"},
                    description=[
                        "What that answer must say. A key is a dotted path into the answer, for example",
                        "accounts.example.reader.status, and its value is the value that must be there.",
                    ],
                ),
                "prove_mcp_app_ready_retries": OptionSpec(
                    type="int",
                    default=7,
                    min_value=1,
                    description=["How many more times to ask until the app is ready."],
                ),
                "prove_mcp_app_retry_delay_s": OptionSpec(
                    type="int",
                    default=10,
                    min_value=0,
                    description=["Seconds between two tries, of this and of the checks from outside."],
                ),
                "prove_mcp_app_paths": OptionSpec(
                    type="list",
                    elements="dict",
                    required=True,
                    min_length=1,
                    no_log=True,
                    description=[
                        "Each MCP path of the app, as path, must (names of tools it has to list), must_not",
                        "(names it must not list) and token (a bearer token, if listing needs one). The",
                        "first tool of must is the one that is called without a valid token, so name one",
                        "that only reads. Path and must are required.",
                    ],
                ),
                "prove_mcp_app_access": OptionSpec(
                    type="bool",
                    default=False,
                    description=[
                        "Also check from the controller that Cloudflare Access keeps a stranger out of",
                        "health_path and lets the service token in.",
                    ],
                ),
                "prove_mcp_app_access_client_id": OptionSpec(
                    type="str",
                    default="",
                    no_log=True,
                    description=["Client id of the tier's Cloudflare Access service token."],
                ),
                "prove_mcp_app_access_client_secret": OptionSpec(
                    type="str",
                    default="",
                    no_log=True,
                    description=["Client secret of that service token."],
                ),
                "prove_mcp_app_resolver": OptionSpec(
                    type="str",
                    default="https://1.1.1.1",
                    description=[
                        "DNS-over-HTTPS resolver that is asked for the app's public address, because a",
                        "network's own DNS may lead past Cloudflare.",
                    ],
                ),
                "prove_mcp_app_gateway_url": OptionSpec(
                    type="str",
                    default="",
                    description=[
                        "MCP URL of this app on a gateway. With it, one tool is called through the gateway",
                        "from the controller. Empty leaves this out.",
                    ],
                ),
                "prove_mcp_app_gateway_headers": OptionSpec(
                    type="dict",
                    default={},
                    no_log=True,
                    description=["Headers that carry the caller's key to the gateway."],
                ),
                "prove_mcp_app_gateway_tool": OptionSpec(
                    type="str",
                    default="",
                    description=["Tool to call, by the gateway's name for it. Name one that only reads."],
                ),
                "prove_mcp_app_gateway_arguments": OptionSpec(
                    type="dict",
                    default={},
                    description=["Arguments of that call."],
                ),
            },
        ),
    }
)
