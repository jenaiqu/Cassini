# Quasar CLI

Quasar is a local-first personal intelligence runtime. It stores conversation
history separately from memories you explicitly save. It uses the same state
when you switch models. It requires Python 3.11+ and SQLite with FTS5.

Run from the repository root with `python -m cassini`. For a checkout on your
Python path, it also runs from another working directory. The CLI keeps its
databases under `~/.quasar/data` by default. Use `--data-dir PATH` and
`--config PATH` before the command to choose different paths.

## SKEVRO desktop

SKEVRO is Quasar's native desktop interface. It includes graphical local-model setup,
conversations, knowledge and operations inspection, and a dockable technical console.
The Windows installer build and clean-machine acceptance procedure are documented in
[SKEVRO Desktop](docs/SKEVRO_DESKTOP.md).

## Configure a provider

The default config path is `~/.quasar/cassini.toml`. For a local
OpenAI-compatible server, adjust the port and model to match your server:

```toml
[providers.local]
base_url = "http://127.0.0.1:11434/v1"
keyless = true
request_timeout = 60

[roles]
chat = [{ provider = "local", model = "your-local-model", context_limit = 4096 }]
```

A cloud provider uses HTTPS and an `api_key_env` setting with the name of the
environment variable that supplies its credential. Only use cloud inference
when you're comfortable sending the request and selected context to that
provider. Quasar excludes configurations marked `paid = true`; it cannot
verify the billing policy of an endpoint declared free in your config.
The standalone smoke command also skips paid targets before credential lookup.
The built-in transport connects directly to loopback endpoints even when
proxy environment variables are set. Remote HTTPS retains its configured
proxy behavior. HTTP bodies larger than 8 MiB are rejected without fallback.

## Commands

```sh
python -m cassini --help
python -m cassini version
python -m cassini models list
python -m cassini status
python -m cassini diagnostics
python -m cassini ask "What did we decide?" --project orbit
python -m cassini chat --project orbit
python -m cassini conversations list
python -m cassini conversations show CONVERSATION_ID
python -m cassini conversations resume CONVERSATION_ID
python -m cassini memory remember "Use SQLite" --project orbit --kind decision --pinned
python -m cassini memory search "SQLite" --project orbit
python -m cassini memory list --project orbit
python -m cassini memory get 1
python -m cassini memory update 1 --text "Use SQLite with FTS5"
python -m cassini memory forget 1
```

`ask`, `chat` and `conversations resume` accept `--role` and
`--max-tokens`. `ask` also accepts `--conversation ID`. The CLI prints
the conversation ID on stderr. Ctrl+C interrupts and exits 130. EOF ends
chat cleanly. Lists and status are JSON. A one-shot command exits 1 on
failure, including a storage warning, and still prints a generated reply
if it has one. Model output is text and never runs tools or saves memories.

## Context and recovery

Quasar preserves system instructions and your current input. It budgets
optional memory and complete recent dialogue turns using an approximate
character-based estimator. Project scopes include global memories. With no
project, the brain's existing unfiltered scope applies.

The runtime saves the request before calling a model. An interrupted call
or a failed outcome write can leave an incomplete turn. Quasar reports a
generated reply even if the outcome write fails; keep that reply yourself
if you need it later. Resubmitting is a new interaction and may call the
provider again. Quasar does not automatically retry incomplete turns.
The CLI is designed for sequential use within each conversation.

### Stored credentials and data paths

Quasar rejects current input containing a known configured credential. It omits
optional memory blocks and completed history pairs containing one, and checks
the assembled messages before sending them. Provider authentication still uses
the configured credential in its authentication header. Existing local records
remain readable and are retained as written.

If an older note or conversation contains a real credential, revoke or rotate
it through the provider. Close Quasar and verify a private backup before
changing records. For memory, forget the affected note by ID and re-enter a
cleaned version. For conversations, keep the old store in a protected archive
and use a new private data directory if you need to exclude that history. The
conversation store is append-only. Protect archived databases and backups that
may still contain the old value.

On POSIX, new runtime data-directory components request mode `0700`.
New database files request `0600`, and SQLite creates their journals and WAL
files. Existing modes are preserved. For an existing installation, close
Quasar, verify a private backup, and check the access settings of the data
directory, files, sidecars, backups and any writable parent or shared
location. On Windows, verify the directory's inherited ACL grants access only
to the intended accounts. POSIX mode checks do not verify Windows access.

## Structured knowledge

Use the Knowledge Web to keep a claim with its source, inspect competing evidence, and revise what you learned. Start with private local records. A record marked `reference` can be selected for model context in its exact project. A shareable record can also be exported by ID.

```sh
python -m cassini knowledge --project orbit acquire preference "Use metric units"
python -m cassini knowledge --project orbit search "metric"
python -m cassini knowledge --project orbit pending
python -m cassini knowledge --project orbit diagnostics
python -m cassini knowledge --help
```

See the [learning and CLI guide](docs/M3_LEARNING.md), [architecture and recovery](docs/M3_ARCHITECTURE.md), [local-model evaluation](docs/M3_LOCAL_MODEL.md), [benchmarks](docs/M3_PERFORMANCE.md) and [acceptance record](docs/M3_ACCEPTANCE.md).

## Local operations

Run `python -m cassini ops --help` to discover the operational commands. Arithmetic and scoped evidence queries run locally. Creating a private scratch note requires single-use approval for the exact action in the local terminal. [Operations guide](docs/M4_OPERATIONS.md)

## Verification

Run `python -m pytest -q`, `ruff check .`,
`python tools/check_size.py cassini`, `python tools/check_size.py tools`,
and `python -m compileall -q cassini tools tests`. Provider acceptance
uses fake providers and loopback HTTP, without a live model.
