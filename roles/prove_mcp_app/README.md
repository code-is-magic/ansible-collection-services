# prove_mcp_app

Proves after a deploy that an MCP app of [`service_hosting`](../service_hosting/README.md) works. It
changes nothing, stops at the first thing that is wrong and says what that is.

Run it on the hosting guest. It checks, in this order:

1. Every container of the app is running the image that its definition pins.
2. The readiness path says what `prove_mcp_app_ready` asks for. It is asked again for about a minute.
3. Each MCP path lists the tools it must, and none that it must not.
4. A tool call is refused with 401 on each path, both without a token and with a made-up one.
5. With `prove_mcp_app_access`: Cloudflare Access keeps a stranger out and lets the service token in.
6. With `prove_mcp_app_gateway_url`: one tool call through an MCP gateway works.

The last two run from the controller. Number 5 needs `curl` there.

## Usage

```yaml
- hosts: hosting
  tasks:
    - ansible.builtin.include_role:
        name: richard_lynch.services.prove_mcp_app
      vars:
        prove_mcp_app_definition: "{{ hosting_app }}"
        prove_mcp_app_tier: "{{ hosting_tiers[hosting_app.tier] }}"
        prove_mcp_app_ready: { status: ok, failing: [] }
        prove_mcp_app_paths:
          - { path: /all/mcp, must: [search, delete] }
          - { path: /readonly/mcp, must: [search], must_not: [delete] }
        prove_mcp_app_access: true
        prove_mcp_app_access_client_id: "{{ vault_access_client_id }}"
        prove_mcp_app_access_client_secret: "{{ vault_access_client_secret }}"
```

Every variable is in [`meta/argument_specs.yml`](meta/argument_specs.yml), which is generated from
`meta/argument_specs.py`. Three that need a word more:

- **`prove_mcp_app_ready`** compares parts of a JSON answer. A nested part is a dotted path, such as
  `accounts.example.reader.status: ok`. A part that is missing fails.
- **`prove_mcp_app_paths`**: the first tool of `must` is also the one that is called without a valid
  token, with no arguments. Name one that only reads. An entry with `token` lists its tools with that
  bearer token, for an app that asks for one.
- **`prove_mcp_app_gateway_url`**: the app's own checks can pass while the gateway's signed tokens do
  not work, for example when the gateway serves no key yet. Only this call shows that they do. Leave
  it out while the gateway does not serve the app yet.

## What it prints

Statuses, tool names and the readiness answer. Requests that carry a token, and answers that could
hold somebody's data, are hidden at every verbosity. That includes the answer to a call that should
have been refused.

## Testing

- `tests/unit/test_mcp_proof.py`: each way an answer can be wrong, without a play.
- `tests/boot/run.sh`: one play at `-vvv` against stand-ins, with a working app and one broken in each
  task. It checks where each ends and that no secret is printed. CI's `role-boot` workflow runs it.

It has not been used for an app outside these tests yet.
