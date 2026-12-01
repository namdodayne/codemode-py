---
name: py-codemode
description: Build a Python CLI plus Code Mode for a set of APIs or internal tools, so agents chain calls in one `async def main(api)` run while secrets stay in the host process. Use when wrapping APIs for agents, turning scripts into an agent CLI, or adding run_code/describe to an existing CLI.
---

# Python Code Mode

A port of Cloudflare Code Mode (`@cloudflare/codemode`) and the CLI-Anything SOP, cut down for Python and personal use. The **host** process holds secrets and calls the APIs. Agent code runs in a **sandbox** process whose env has no secrets and talks to the host over JSON lines on stdin/stdout.

The agent sees three things only:

- `<tool> <op> '<json>'` for one call.
- `<tool> describe` for signatures, fetched on demand.
- `<tool> run_code < main.py` for multi-step work.

Results and captured `logs` are truncated past 24 000 characters (logs are capped while running). The templates also enforce timeout (0 < t <= 300 seconds), 200 calls, 4 MB per line, 16 MB total protocol output, bounded stderr, and argument previews in the audit trail. The timeout also holds when a host op hangs. The process sandbox gets only `PATH` and `HOME`; `DOCKER_*` goes only to the docker CLI.

## Steps

1. **Inventory.** List every op: name, inputs, what it returns, read-only or side-effecting, and the env vars it needs.
   - Done when each op has all five.
   - Leave side-effecting ops out of `OPS` unless the user asks for them.
2. **Library.** Write one `Client` class with one public method per op, in `client.py`.
   - Type hints plus a docstring on each method, because `describe` shows exactly these.
   - Each method reads its secrets at call time with `required('VAR')`, which raises `ConfigError('Missing VAR')`.
   - Validate input at the method boundary.
   - Raise `SourceError` for upstream failures, with no secret in the message.
   - Return plain JSON-able data.
3. **CLI and Code Mode.** Copy `templates/codemode.py`, `templates/sandbox_runner.py` and `templates/__main__.py` into the package.
   - Fill in `OPS` and `ERRORS`; exception messages in `ERRORS` must never contain secrets.
   - Add `[project.scripts] <tool> = "<pkg>.__main__:main"`.
   - Done when `<tool> describe` lists every op.
4. **Secrets.** Install a wrapper at `~/.local/bin/<tool>` that loads each secret with `kc-get` and then runs `exec uv run --project <repo> <tool> "$@"` (pattern from the `secrets-env` skill).
   - Done when the agent shell has no secret var set and the wrapper call works.
5. **Sandbox level.** The default is a local process with a secret-free env.
   - That process can access the user’s files, network, and secret-store tools such as `kc-get`; use it only for trusted code.
   - Set `CODEMODE_SANDBOX=docker` in the wrapper when code may handle untrusted text (logs, tickets, web pages). That gives `--network none` and a read-only container.
   - Docker needs a one-time `docker pull python:3.12-slim`.
6. **Tests.** Write tests that mock `Client` methods and run `run_code` through the process sandbox.
   - Cover: two ops chained, `print` landing in `logs`, an op outside `OPS` rejected, an exception in the code giving `status: error`, a timeout, and a large result truncated.
7. **Agent skill.** Write the tool's own `SKILL.md`, with:
   - when to use one op versus `run_code`;
   - the domain facts the code cannot show;
   - "secrets live only in the wrapper; read config names, never values".

## Code shape (what the agent writes)

```python
async def main(api):
    user = await api.okta_user(username='alice')
    vpn = await api.vpn_user(username='alice')
    print('status', user['status'])          # goes to logs
    return {'status': user['status'], 'ip': (vpn['userid'] or {}).get('source.ip')}
```

- Return only the fields the answer needs; that keeps tokens low.
- Calls run one at a time. A failed op raises `RuntimeError('<Type>: <message>')`, which the code can catch.
- Output is `{"status":"completed","result","logs","calls"}` or `{"status":"error","error","message","logs","calls"}`.
- `calls` is the audit trail.
