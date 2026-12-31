# service_litellm

> **Deprecated: this role moved to
> [`richard_lynch.litellm.litellm`](https://github.com/code-is-magic/ansible-collection-litellm/tree/main/ansible/roles/litellm).**
> It still works here and is removed in `richard_lynch.services` 3.0.0. To switch,
> install `richard_lynch.litellm` 1.3.0 or later and change only the role's name: the
> `litellm_*` settings and the entry points `open_webui_connections` and
> `open_webui_task_model` keep theirs. 1.3.0 renders the same files as this copy.
> Changes are made only there, and this copy ignores settings added since.

Deploys **LiteLLM** — an OpenAI-compatible gateway in front of several LLM
providers — together with its **Postgres** database, an optional **Redis** for
state shared across the proxy's workers, and an **Open WebUI** chat frontend, as
a single docker-compose stack.

One role rather than two because the containers are one deployable unit: Open
WebUI is configured against the proxy's compose-internal address, so splitting
them would mean a role that cannot converge without the other and a cross-role
variable carrying a container name.

## What it gives you

|                               |                                                                                                                                                                                               |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `http://<host>:4000`          | OpenAI-compatible API — point any OpenAI client at it                                                                                                                                         |
| `http://<host>:4000/ui`       | LiteLLM admin UI (virtual keys, spend, model management)                                                                                                                                      |
| `http://<host>:4000/metrics/` | Prometheus metrics — on v1.104.2 they **require the master key** as a bearer token. Note the **trailing slash**: `/metrics` answers 307 and Prometheus does not follow redirects on a scrape. |
| `http://<host>:8089`          | Open WebUI chat frontend, pre-wired to the proxy                                                                                                                                              |

Beyond chat, the same endpoint serves `/v1/embeddings`,
`/v1/images/generations`, `/v1/audio/speech`, `/v1/audio/transcriptions`,
`/v1/moderations`, `/v1/responses`, `/v1/files`, `/v1/batches` and
`/v1/vector_stores` with no extra configuration. See
[Non-chat capabilities](#non-chat-capabilities-what-works-and-why-none-of-it-is-configured-here).

Every model the gateway enumerates appears in Open WebUI automatically: the UI
treats the proxy as its OpenAI backend
(`OPENAI_API_BASE_URL=http://litellm:4000/v1`), so adding a provider needs no
change on the UI side.

## Inputs

See [`meta/argument_specs.yml`](meta/argument_specs.yml) for every option of the
three entrypoints (`main`, `open_webui_connections`, `open_webui_task_model`).

Four options are **required and have no default**, because they are credentials
the calling play supplies from its secret store: `litellm_master_key`,
`litellm_salt_key`, `litellm_postgres_password`,
`litellm_open_webui_secret_key`. `litellm_redis_password` is required too while
`litellm_redis_enabled` is true (the default).

`litellm_ollama_api_base` also has no default deliberately — the address of an
Ollama host is an installation fact, so it belongs in inventory, and enabling
Ollama without it fails a preflight assert rather than rendering an entry that
points nowhere.

## Minimal usage

```yaml
- name: Deploy the LiteLLM gateway
  ansible.builtin.include_role:
    name: richard_lynch.services.service_litellm
  vars:
    litellm_master_key: "{{ vault_litellm_master_key }}" # must start with sk-
    litellm_salt_key: "{{ vault_litellm_salt_key }}" # create once, never rotate
    litellm_postgres_password: "{{ vault_litellm_postgres_password }}"
    litellm_redis_password: "{{ vault_litellm_redis_password }}"
    litellm_open_webui_secret_key: "{{ vault_open_webui_secret_key }}"
    litellm_anthropic_api_key: "{{ vault_anthropic_api_key | default('') }}"
    litellm_network: gateway-net
    litellm_open_webui_name: "Example LLM"
  no_log: true
```

## Providers

A provider block is rendered **only if its key resolved non-empty**. This
matters: a `model_list` entry with an empty `api_key` loads fine and fails at
_request_ time, so an absent key would present as a working proxy that errors on
use. Resolve a provider you have not onboarded yet to `''`, and the role omits
it.

The role **hard-gates on at least one provider being configured** — a gateway
with an empty `model_list` answers every request with a routing error, and that
is worth failing the play for.

Wildcard model names (`anthropic/*`, `openai/*`, `gemini/*`, `openrouter/*`,
`elevenlabs/*`, `typesafe/*`) are used per provider, so a new upstream model is usable the day
it ships with no config change. Ollama is listed explicitly because Ollama has
no wildcard support.

### Making OpenRouter models pickable

The `openrouter/*` wildcard **routes** every OpenRouter model but **enumerates
none**: OpenRouter has no provider model-info class on LiteLLM v1.104.2, so it
contributes nothing to `GET /v1/models`, and Open WebUI builds its picker from
exactly that endpoint. Each id in `litellm_openrouter_models` is rendered as its
own `model_list` entry beside the wildcard, which makes it selectable. The
wildcard stays, so the list can only ever lag a preference, never break a route.

### Stable aliases

`litellm_model_aliases` declares local model **names** that clients ask for
instead of a vendor id (`{name, model, fallback?}`), so re-pointing a model is a
one-line inventory change and no client moves. The role refuses an alias whose
provider has no key, and a `fallback` that is not another alias on a
**different** provider (a fallback on the same provider fails with the thing it
covers).

An alias may also carry two optional keys, each rendered into its own
deployment only when present:

| key             | type                  | rendered as                                             |
| --------------- | --------------------- | ------------------------------------------------------- |
| `model_info`    | dict, passed as given | the deployment's `model_info` (beside `litellm_params`) |
| `extra_headers` | dict of string values | `litellm_params.extra_headers`, sent on every request   |

Both are written into `config.yaml` in clear text, so never put a credential
in `extra_headers`; provider keys belong in the `os.environ/` references the
role already renders.

The role refuses a `model_info.supports_box_questions` that is not a real
boolean (LiteLLM ignores the string `"true"`, so a quoted flag turns box
questions off silently) and an `extra_headers` value that is not a string (an
unquoted `true` in YAML is a boolean, and a header value is text).

An alias may also carry **metadata** for the people who maintain the list, so
one manifest can say who uses an alias, why it points where it does and when to
move it:

| key              | type            | meaning                                         |
| ---------------- | --------------- | ----------------------------------------------- |
| `used_by`        | list of strings | the consumers that ask for this name            |
| `rationale`      | string          | why this alias points at this model             |
| `upgrade_policy` | string          | when and how to re-point it, and what to prove  |

The role checks their types and leaves them out of `config.yaml`: LiteLLM
validates each `model_list` entry strictly and has no field for them. Any key
that is neither rendered nor metadata is **refused**, so a misspelt option (say
`fallbak`) fails the run instead of being silently ignored.

### TypeSafe (Jev) decision models

`litellm_typesafe_api_key` renders a `typesafe/*` deployment and lets an alias
name a `typesafe/` model. Jev returns typed decisions (a probability, a choice,
a score) rather than chat completions, and LiteLLM (1.106.0 or later) serves
them through `model_list` like any other model:

- `POST /v1/systemone` takes the System One request format;
- `POST /v1/decisions` takes the OpenAI Decisions format;

each with `model: <alias>` and a **virtual key**, not the master key. A typical
alias:

```yaml
litellm_model_aliases:
  - name: decide
    model: typesafe/jev-latest
    model_info:
      supports_box_questions: true  # a boolean; needs LiteLLM 1.107.0 or later
      mode: evaluation  # also lists the model in the Decisions playground
    extra_headers:
      TypeSafe-Danger-Zone-Images: "true"  # needed for images and box questions
```

Set `supports_box_questions` explicitly on **every** deployment of a given
model: a deployment without the flag can inherit it from a sibling. The flag
alone does not add the `TypeSafe-Danger-Zone-Images` header, which TypeSafe
needs for images and box questions, so set both.

Decision options (`model_info`, `extra_headers`) are set **per alias**; the
bare `typesafe/*` wildcard carries none, so call decision models **through an
alias**: `model: typesafe/jev-latest` sent directly
gets neither the box flag nor the image header. Note also that Open WebUI talks
to the gateway with the master key, so a decision alias appears in its chat
model picker and fails if chosen there: it is not a chat model. A `typesafe/*`
key on its own does not satisfy the at-least-one-provider gate.

Version thresholds are from LiteLLM's decisions documentation
(docs.litellm.ai/docs/decisions).

The same key also drives LiteLLM's older `/typesafe/*` pass-through (called with
the master key). **LiteLLM removes that pass-through in v1.113.0**, after which
it answers 404. To migrate a caller, change `/typesafe/v1/systemone` to
`/v1/systemone` with `model: <alias>` and a virtual key.

### Ollama is wired but OFF by default

`litellm_ollama_enabled` defaults to `false`: a rendered entry with no Ollama
host behind it would advertise models that cannot answer. Enable it from
inventory, with `litellm_ollama_api_base` and `litellm_ollama_models`, once an
Ollama host exists.

## Non-chat capabilities: what works, and why none of it is configured here

The gateway is not chat-only. Embeddings, image generation, text-to-speech,
transcription, moderation, tool calling, the Responses API, files, batches and
vector stores **all work**, and **none of them needs a config change** — worth
writing down, because the instinct on finding a capability list is to go and
wire each one.

They work because `model_list` carries a **wildcard per provider**. A wildcard
is not chat-scoped: LiteLLM resolves the concrete model name against its own
cost map at request time and picks the mode from there. So
`openai/text-embedding-3-small` routes to `/v1/embeddings`,
`openai/gpt-image-1-mini` to `/v1/images/generations`, and
`openai/gpt-4o-mini-tts` to `/v1/audio/speech`, all from the single wildcard
entry. `/model_group/info` reports each one's inferred `mode`, and every one of
these models is listed by `/v1/models`, so clients discover them without help.

**Adding explicit per-model entries would therefore add no capability** — only a
second, hand-maintained list of model names to drift out of date. That is why
this role has no `litellm_embedding_models`-style option. The wildcard is the
feature.

What it does mean is that the capabilities are **untested by construction** —
nothing in the deploy proves an embedding still returns a vector. Cover that
with a separate, opt-in check that _uses_ each billed capability and asserts on
what came back (a vector of the right dimension, PNG magic bytes, a TTS→STT
round trip, a tool call whose arguments parse); keep it off a timer, since it
spends real money.

### Web search: a search TOOL, not a model

Brave Search is wired by `litellm_brave_search_api_key`, and the thing worth
knowing is that it is **not a provider**. On v1.104.2 search providers live in a
registry of their own:

- `brave` appears **nowhere** in `litellm.provider_list` and has **no cost-map
  entry** — so grepping the installed package for it reads as "unsupported";
- `/search_tools/ui/available_providers` nonetheless lists it as **"Brave
  Search"**.

So it is configured through a **top-level `search_tools:` block** (read by
`config.get("search_tools")` in `proxy_server.py`), with the schema
`search_tool_name` + `litellm_params.search_provider` from
`litellm/types/search.py` — _not_ a `model_list` entry. The proxy serves it at
**`POST /v1/search/<name>`**, and also accepts the name in the body at
`POST /v1/search`.

One trap: a generic `auth_type: api_key` would be **wrong** for Brave. That form
sends `Authorization: ApiKey ...`, while Brave reads **`X-Subscription-Token`**.
The config therefore references `os.environ/BRAVE_API_KEY` and lets
`BraveSearchConfig.validate_environment` build the header itself.

### Text to speech via ElevenLabs

`litellm_elevenlabs_api_key` adds an `elevenlabs/*` wildcard to `model_list`,
because ElevenLabs **is** a native provider: `LlmProviders.ELEVENLABS` is in
`provider_list`, and the cost map carries `elevenlabs/*` models whose modes are
`audio_speech` and `audio_transcription`. LiteLLM maps the **OpenAI voice
names** (`alloy`, `sage`, `onyx`, …) onto ElevenLabs voice ids, so an existing
OpenAI TTS client reaches it by changing only the model name.

A key scoped for synthesis only (without `user_subscription_read`) answers
`GET /v1/user/subscription` with **401 `missing_permissions`** while synthesis
works — do not read that 401 as a dead key; assert on returned audio instead.

### MCP servers: the gateway's database, or `config.yaml` for what only it can set

The gateway's **database** is the usual home for an MCP server: register it
through the admin API (`/v1/mcp/server`) or the `BerriAI/litellm` OpenTofu
provider (`litellm_mcp_server`). A database server carries its upstream
credential write-only (never in a file, never in OpenTofu state) and can be
changed without a converge.

Declare a server in **`config.yaml`** instead, with `litellm_mcp_servers`, when
it needs a setting LiteLLM reads from that file only (checked in the v1.112.2
source, `load_servers_from_config`):

- **`allow_elicitation`**. There is no database column or admin API field for
  it. Without it the gateway does not pass an upstream's request for user
  confirmation (MCP elicitation) to the client, and the call fails.
- **a `server_id` you choose**. Without one LiteLLM derives the id from the
  name, URL, transport and auth type, so editing any of them mints a new id and
  everything stored against the old one (a key's permission, a user's OAuth
  token) stops matching. A pinned id is rendered exactly as given.

**A server must not be in both places.** Declared here and registered in the
database under another id, the gateway lists it twice; with the same
`server_id` the database copy wins and this one is never reached. Move a
server, do not copy it.

```yaml
litellm_mcp_servers:
  example_workspace:
    server_id: "example-workspace" # pinned: stays the same across edits
    url: "https://mcp.example.com/mcp"
    transport: http
    protocol_version: "2026-07-28" # QUOTED: unquoted, YAML reads a date
    auth_type: oauth2
    oauth2_flow: authorization_code # required with oauth2
    client_id: "example-client-id"
    client_secret: os.environ/EXAMPLE_MCP_CLIENT_SECRET # a reference, never the value
    authorization_url: "https://auth.example.com/authorize"
    token_url: "https://auth.example.com/token"
    scopes: ["openid", "documents.read"]
    allow_elicitation: true
    timeout: 30
    description: "Example workspace documents"
litellm_mcp_server_env:
  EXAMPLE_MCP_CLIENT_SECRET: "{{ vault_example_mcp_client_secret }}"
# Optional. Unset, the key is not rendered and LiteLLM keeps its own default.
litellm_mcp_advertised_versions: ["2025-11-25", "2026-07-28"]
```

The keys are `server_id`, `url` (required), `transport` (`http` or `sse`),
`protocol_version`, `auth_type`, `oauth2_flow`, `client_id`, `client_secret`,
`authentication_token`, `authorization_url`, `token_url`, `scopes`,
`allowed_tools`, `static_headers`, `access_groups`, `allow_all_keys`,
`allow_elicitation`, `timeout` and `description`. Each is rendered under its
own name with its type kept: a string is quoted, a boolean stays a boolean, a
number a number. A server name is letters, digits and underscores (LiteLLM
refuses a hyphen, which separates server from tool in a tool's name).

**Relaying an upstream's confirmation prompt needs two settings, not one.**
Google's Workspace servers ask for confirmation through MCP elicitation and
answer JSON-RPC `-32021` (HTTP 400) to a gateway that cannot relay it. On a
v1.112.2 gateway `allow_elicitation: true` alone still gave that 400; adding
`protocol_version: "2026-07-28"` relayed the prompt, to clients speaking
2025-11-25 and 2026-07-28 alike. Set both on the server.
`litellm_mcp_advertised_versions` is a separate, optional setting: the
revisions the gateway itself offers its clients
(`general_settings.mcp_advertised_versions`).

**A credential is never written to `config.yaml`**, which is group-readable by
the gateway and printed by `--diff`. `client_secret`, `authentication_token`
and every `static_headers` value must be written as `os.environ/NAME`, and the
value goes in `litellm_mcp_server_env`, which the role writes only to `app.env`
(`0600`, its task `no_log`). LiteLLM replaces a string that starts with
`os.environ/` by that variable's value when it loads the file, at any depth of
mapping, so a header's variable holds the **whole** header value
(`Bearer ...` included). `client_id` is not a secret and may be written out;
it may also be a reference, since a client id is often kept beside its secret.
It is public by design (LiteLLM sends it to the browser in the authorization
URL), so the one thing it must not name is a variable a server uses as a
credential or as a URL given by reference (that variable may hold a URL with a
key in it). A `description` is shown to whoever lists the servers, so it is
never a reference. A URL written out (`url`, `authorization_url`,
`token_url`) is scheme, host, port and path only: one with a user name, a
password, a query string or a fragment is refused, because that is where a key
travels. Give such a URL as `os.environ/NAME` too, with the URL itself in
`litellm_mcp_server_env`. The role cannot tell a key carried in a URL's
**path** from any other path, so a URL like that also goes by reference.

A reference keeps a value out of `config.yaml`, not out of the gateway. LiteLLM
(read in v1.112.2) masks `client_secret` and `authentication_token`, but not a
URL or a `static_headers` value: an admin sees both in `/v1/mcp/server` (other
callers do not), and the debug log prints them. An `authorization_url` is sent
to the browser of whoever signs in, so never put a key in that one. Where the
upstream accepts it, send the key as `authentication_token`.

**An empty list is not "none".** LiteLLM applies `allowed_tools` only when the
list has an entry, so `allowed_tools: []` would offer every tool the upstream
has, and it reads an empty `scopes` as unset and requests whatever the upstream
advertises. The role refuses both: leave the key out to mean that, or list what
is allowed. An empty `access_groups` is the same as leaving it out, and is
accepted.

The role refuses all of the following **before it renders or stops anything**,
each with a message naming the server and the key, and never a value:

- a server name with any other character, or `context7` while
  `litellm_mcp_context7_enabled` is on (one block cannot hold it twice)
- an unknown key (a misspelt `allow_elicitaton` would be ignored by LiteLLM
  without a word)
- a wrong type: an unquoted `protocol_version`, a quoted boolean (LiteLLM reads
  the string `"false"` as true), a `timeout` that is not a number of seconds
  above zero and at most 86400 (one day; an infinite one would be written as a
  string), a list setting that is not a list of strings
- no `url`, a URL that is not `http://` or `https://` or that carries a user
  name, password, query string or fragment, a `transport` other than `http` or
  `sse`, an `auth_type` whose settings the role does not render
- an empty `allowed_tools` or `scopes`, and an empty string (or one of spaces
  only) in any list
- `auth_type: oauth2` with no `oauth2_flow` (`client_credentials` or
  `authorization_code`); LiteLLM refuses to load that
- a `server_id` that is malformed, shared by two servers, or another server's
  name
- a reference in `description`, and a `client_id` that names a variable a
  server uses as a credential or as a URL given by reference
- `litellm_mcp_servers` or `litellm_mcp_server_env` given with no value
  (null), as a list or as a string: write `{}` or leave it unset for none (a
  null `litellm_mcp_advertised_versions` is the same as unset)
- a literal where a reference is required, and a reference to a variable
  `litellm_mcp_server_env` does not define (LiteLLM resolves an unset variable
  to nothing and loads the server without its secret)
- in `litellm_mcp_server_env`: a name the role itself writes into `app.env`,
  and a value Docker Compose would change when it reads the file (a quote, a
  backslash, `$`, `#`, a space at either end)

`litellm_mcp_context7_enabled` is a **one-release shim**, removed in 3.0.0.
When true the role still renders the hosted Context7 server (`transport: http`,
`auth_type: none`) into `config.yaml` and prints a deprecation notice on every
run. It shares the one `mcp_servers` block with `litellm_mcp_servers`. Move
that server to the database, then drop the flag.

After a deploy the role reads `/v1/mcp/server` back and fails if a server
`config.yaml` declares is not listed by name. Whichever way a server is
registered, **an entry pointing at a dead URL registers fine and simply exposes
no tools**, so registration is not proof a tool can be invoked; that needs an
MCP session against the upstream.

### Client addresses behind a reverse proxy

`litellm_use_x_forwarded_for` (default false) renders
`general_settings.use_x_forwarded_for`, so the proxy takes the client address
from `X-Forwarded-For` instead of the TCP peer. Address-based checks (IP
allow-lists, the MCP gateway's internal-caller check) then see the real client.
Turn it on only when every caller reaches the port through a proxy that sets
the header: a caller that can reach the port directly could otherwise claim any
address.

### Other capabilities

| Capability                     | State                                                                                                                                                             |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Rerank                         | Routes, but needs a rerank provider key (Cohere/Jina); without one `/v1/rerank` returns "no healthy deployments" — correct behaviour for an unconfigured feature. |
| Guardrails / prompt management | **Runtime tenancy state**, created through the admin API, not deployment config — the same boundary that keeps virtual keys and budgets out of this role.         |
| Vector stores                  | Work. Deliberately **not pre-created**: a vector store holds data, and which corpora exist is a decision, not infrastructure.                                     |

`general_settings.public_routes` is **Enterprise-gated and silently no-ops** on
the free tier — `route_in_additonal_public_routes` returns False before it ever
reads the config. Treat any LiteLLM feature as premium-gated until proven
otherwise **on the build you run**, because the failure mode is a config that is
accepted and ignored rather than rejected.

## Branding

Every branding option defaults to empty, which renders nothing — each UI keeps
its own upstream look. `litellm_open_webui_name` sets Open WebUI's `WEBUI_NAME`
(default `Open WebUI`).

**LiteLLM admin UI** (`litellm_ui_logo_path`, `litellm_ui_logo_path_dark`,
`litellm_ui_favicon_path`) sets `UI_LOGO_PATH` / `UI_LOGO_PATH_DARK` /
`LITELLM_FAVICON_URL` as plain container env vars. In v1.104.2's
`proxy_server.py` (`/get_image`, `/get_favicon`) these are bare `os.getenv()`
reads with **no `premium_user` gate**, so they work on the free tier. An
`http(s)` value is fetched by the **browser**, not the proxy — for an
internal-only UI that means the browser makes a request out to the public
internet on every page load. For a **local** path, the role mounts
`<litellm_config_dir>/branding` onto `/app/branding:ro` whenever any of the
three options is set: set e.g. `litellm_ui_logo_path: /app/branding/logo.png`
and place the file at `<litellm_config_dir>/branding/logo.png` on the host (the
caller's job; the role creates only the mount). The proxy reads it as its
runtime user, so the directory and file must be readable by
`litellm_runtime_gid` (see Safety notes).

**Open WebUI** (`litellm_open_webui_logo_path`,
`litellm_open_webui_favicon_path`) has **no** logo/favicon env var in v0.11.4:
on every process start it deletes everything under `STATIC_DIR` and re-copies
the bundled assets, so a file placed at `static/logo.png` is wiped on the next
restart. These options bind-mount a **host file** read-only directly over that
one asset path; OWUI's own copy step only logs the failed overwrite, so the
custom file survives. The role asserts each configured path exists **on the
target host** before deploy — Docker would otherwise silently bind-mount an
empty directory at a missing source path.

**Open WebUI's own `LICENSE`** permits removing or replacing its name/logo
branding (including `WEBUI_NAME`) only for a deployment with **50 or fewer end
users**, or under an enterprise license. Check that condition before setting any
of these.

## Open WebUI connections beyond LiteLLM (`tasks_from: open_webui_connections`)

A second entrypoint adds other OpenAI-compatible backends (for example an
agent's API) to Open WebUI's model picker without touching the LiteLLM
connection the stack deploys with.

**Why not the compose env.** Open WebUI 0.11 seeds every setting into its
`config` table on first boot and reads `openai.*` from there, so
`OPENAI_API_BASE_URLS` is ignored once the instance exists.
`ENABLE_PERSISTENT_CONFIG=false` would make the environment win for _every_
setting and throw away the administrator's admin-UI choices. The entrypoint uses
`POST /openai/config/update` instead, the same call the admin UI makes. It is
live without a restart.

**How it authenticates.** It mints a two-minute session JWT _inside_ the Open
WebUI container from that container's own `WEBUI_SECRET_KEY`, for the
earliest-created admin, and calls the API on loopback. The signing key never
leaves the host and no standing admin credential exists. This works because Open
WebUI's token is an HS256 JWT carrying only the user id, checked against a
revocation list only when Redis is configured for Open WebUI (`utils/auth.py` at
v0.11.4). Re-read that before bumping the image.

**What it changes.** It matches connections by URL. A new URL is appended, and a
present one has its key replaced and its config keys merged. Every other
connection keeps its index, URL, key and config, and a HARD GATE checks that
before anything is written (Open WebUI keys configs by index, so moving the
LiteLLM connection would hand it another connection's config). It reports by
default and writes only with `litellm_open_webui_connections_apply: true`. It
then reads back the connection list and `/api/models`, and fails if a declared
model id is not in the picker.

**Who sees the model.** Open WebUI shows a model that has no `model` table row
**to admins only**, and refuses it to everyone else (`get_filtered_models` /
`check_model_access`). The entrypoint creates no model row, so a connection
added here stays admin-only until someone grants access in the admin UI. That
matters for an agent backend that executes tools: an agent's interactive
approval prompts (for example streamed `approval.request` events) are not
rendered by Open WebUI, so a turn that needs one stalls and is then refused.

**Background tasks: `tasks_from: open_webui_task_model`.** Open WebUI runs
title, tag and follow-up generation on `task.model.external`. Upstream leaves it
empty, which means the chat's own model, so a chat with an agent model would
also start agent turns for those prompts. This sibling entrypoint sets that one
key to `litellm_open_webui_task_model_external` (typically a cheap alias). The
id must appear in `/api/models`. `POST /api/v1/tasks/config/update` replaces
every task setting at once, so the entrypoint writes the full config it just
read with only that key changed, and a HARD GATE fails if any other key reads
back different. It reports by default and writes only with
`litellm_open_webui_task_model_apply: true`.

## Safety notes

**`litellm_salt_key` is IMMUTABLE.** It encrypts provider credentials at rest in
Postgres. If it changes, every key already stored becomes undecryptable and
there is no recovery but re-entering them through the admin UI. Create it once,
never rotate it, and have the calling play use a create-if-absent secret step
rather than a generate-or-fail one.

**This endpoint spends real money.** It holds live provider credentials and will
bill anyone who reaches it with the master key. If you publish it, put an
authenticating proxy in front (a token-only gate, so no browser session can
reach `/ui`, whose password is the master key unless
`litellm_disable_env_credential_login` is true), give every client its own
scoped **virtual key** (budgeted, revocable alone) and never the master key.
Verify a publish from **off-network**: with split-horizon DNS an on-LAN check
never passes through the gate it means to test.

**`litellm_disable_env_credential_login` (default true) needs an admin account
first.** It stops the master key doubling as a proxy-admin console login.
LiteLLM refuses a password on `/user/new`, so the account is created from an
invitation link; set the option false only to recover a lost account.

**Open WebUI's first account cannot be created by this role** — Open WebUI only
accepts it through its own signup endpoint, and `ENABLE_SIGNUP: false` stops
every account _after_ the first. Until that first admin exists the signup page
is open to anything that can reach the UI, so create it immediately after the
first deploy — and again after wiping its `data/open-webui` volume.

**`/health` is not a health check here.** It requires auth _and_ issues a real,
billed API call to every configured model on every hit — upstream's own
docstring says _"USE `/health/liveliness` to health check the proxy"_. The role
and the compose healthcheck both use `/health/liveliness`, which is unprotected
and free. Never point a monitor at `/health`.

**There is no host allowlist on Open WebUI.** It has no `*_ALLOWED_HOSTS`
variable; the nearest equivalent is `CORS_ALLOW_ORIGIN`, which is
**semicolon**-separated and needs only one origin because FastAPI serves the
built frontend and the backend from the same origin. A comma-joined value fails
its scheme/netloc validation outright.

**Data directories are owned per service.** Redis and Postgres servers run as
root but write through child processes running as the image's own user, so a
root-owned data directory passes every manual write test and still fails every
background save / every query. The role owns each directory by the uid/gid in
`litellm_redis_uid`/`_gid` and `litellm_postgres_uid`/`_gid` (999 and 70 in the
alpine images).

**The gateway's config is readable by its runtime GID, not by everyone.** The
proxy reads `config.yaml` through a read-only mount of
`<litellm_config_dir>/config` at `/app/config`, and upstream's image runs as
`65532:65532` from v1.111.x on (earlier images ran as root). So the role writes
that directory `root:<litellm_runtime_gid> 0750` and `config.yaml`
`root:<litellm_runtime_gid> 0640`: only root writes them, the gateway reads them
through its group, and nothing is world-readable. `litellm_runtime_gid`
defaults to `65532`; set it to the image's own gid when using another image (an
image that runs as root reads the files either way). A root-owned `0640` file
here is exactly what crash-loops a non-root image at start with
`PermissionError: ... /app/config/config.yaml`. The same applies to a local
branding file under `<litellm_config_dir>/branding`: it must be readable by the
runtime gid (a logo is not a secret, so `0644` is fine).

## What this role deliberately does NOT do

- **Create a DNS name, a reverse-proxy route or an authenticating gateway.**
  Those belong to the calling play. A `service_*` role does not own its
  service's _uses_.
- **Register Prometheus scrape targets, alert rules or uptime monitors.** If you
  monitor the gateway, probe **`/health/liveliness`** — not the bare host (the
  API, which 404s an unauthenticated GET) and never `/health`.
- **Create the host, install Docker or configure networking.**
- **Back up the Postgres volume.** Spend history and virtual keys live there;
  back the host or the volume up by other means.
- **Manage virtual keys or budgets.** Those are runtime state in Postgres,
  created through the admin UI or API. Ansible owns the deployment, not the
  tenancy.

## Which version is actually running

`litellm_image` is the DESIRED version; a changed pin changes nothing until the
play is re-run. To read what is really running, read the image of the live proxy
container AND the `litellm` package version inside it, and fail rather than
report a blank. Two obvious reads are wrong on v1.104.2:
`docker ps --filter ancestor=ghcr.io/berriai/litellm` (no tag) matches
**nothing** against a running tagged container, and `/health/readiness` carries
no `litellm_version` field.

## Testing

`molecule/default` is **render-only** and honest about it: this role needs a
Docker daemon, a live Postgres and a reachable proxy. The scenario renders the
templates for **two** variants — all providers set, and only one set — and
asserts structurally (`from_yaml`-parsed, not just substring-matched) that:

- images are pinned, every service exists on the external network, both ports
  map
- LiteLLM depends on a **healthy** Postgres (`pg_isready`), so it cannot race
  its DB on a cold boot
- Open WebUI points at the proxy by service name and has signup disabled
- the healthcheck uses `/health/liveliness`, never the billed `/health`
- unconfigured providers are **omitted entirely**, and no entry carries an empty
  `api_key`
- `config.yaml` references credentials as `os.environ/NAME` only — no literal
  secret in a file that lands `0640` on the host
- `app.env` exports exactly the configured providers
- with `litellm_mcp_servers`, `litellm_mcp_server_env` and
  `litellm_mcp_advertised_versions` left at their defaults, `config.yaml` and
  `app.env` are **byte-identical** to what the role rendered before those
  variables existed (their sha256 is pinned in `verify.yml`)
- declared MCP servers render whole and typed (`protocol_version` a string,
  booleans and numbers as such, `server_id` as given), in **one** `mcp_servers`
  block with the Context7 shim's server, with every credential a reference in
  `config.yaml` and a value only in `app.env`; a second render of the same
  input changes nothing
- `docker-compose.yml` (also `0640`) carries **no credential**: the Postgres
  password, Open WebUI's backend key (the master key) and secret key, and the
  Redis password are each in a `0600` env file the service names by `env_file`
  (`postgres.env`, `open-webui.env`, `redis.env`); Redis takes `requirepass`
  from `redis/redis.conf` (`0600`, the redis uid's, a read-only directory
  mount), so the password is on no command line (`ps`, `docker inspect`), and
  its healthcheck authenticates through `REDISCLI_AUTH`

Both directions are tested on purpose: rendering a single variant cannot
distinguish a correct conditional from an always-true one.

**The gateway must also START**, which no render can show: a config file the
image's user cannot read renders perfectly and crash-loops the proxy. So the
role's boot test, `tests/boot/run.sh`, run in CI by
`.github/workflows/role-boot.yml` on a hosted runner with Docker, renders the
stack through the role's own `config` tasks (`tasks/config.yml`, which `main`
imports; internal to the test: it has no argument spec and skips `main`'s
preflight gates other than the MCP servers gate, which is its first task, so
callers use `main`), brings the gateway and its Postgres up from the rendered
compose file with the role's default image, and requires:

- a second converge to report `changed=0`
- `GET /health/liveliness` to answer 200 (on failure it prints the gateway's
  log)
- the gateway process to be non-root and in `litellm_runtime_gid`, so a new
  image with another gid fails the test rather than a converge
- the config directory and `config.yaml` to be root-owned, group-owned by
  `litellm_runtime_gid` and not world-readable
- the MCP server its inventory declares in `config.yaml` to be registered under
  its pinned `server_id`, and every `litellm_mcp_server_env` value to be in the
  gateway's environment unchanged (a render cannot show that the image accepts
  the block)

The MCP servers gate is tested by running the role's own
`tasks/_mcp_servers_gate.yml` in a nested `ansible-playbook` per case
(`mcp_gate_cases.yml`): two inputs it accepts, then every refusal, each required
to fail on its own message. The credential cases run at `-vvv` and require the
refused value to be absent from the whole output. The gate is the first task
of the role's `config` tasks, so neither `main` nor `tasks_from: config`
renders `config.yaml` without it. The template has a second lock for a render
that goes through neither, tested without the gate: a literal credential, a
URL with a query string, and a URL with a user name and password each fail
the render and write no file.

The `open_webui_connections` merge is tested by running the role's own
`tasks/_owui_connections_merge.yml` over stub lists in three cases: append,
already-converged (no change) and replace-in-place.

The live converge is proven by the role's own read-backs: every container
running (reported as `<name>=<status>`, with `ABSENT` for one that does not
exist), a 200 from `/health/liveliness`, a **non-empty parsed** `/v1/models` (so
a provider block that failed to load cannot present as "no models yet"), the
search tool and every MCP server `config.yaml` declares registered by name, and a 200 from
Open WebUI. The compose tasks deliberately carry **no `wait:`**: it would impose
a second, stricter deadline in front of those retrying read-backs and fail the
play while a cold-boot migration is still legitimately running.
