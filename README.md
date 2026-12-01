# Python Code Mode

A reusable agent skill for building Python CLIs with Code Mode. An agent writes `async def main(api)` to combine API calls; the host owns the API client and its credentials. The design draws on Cloudflare Code Mode and the CLI-Anything workflow.

The default process sandbox filters environment variables, but it can still access the user's files, network, and secret-store tools. Use it only for trusted code. For stronger isolation, select Docker with `CODEMODE_SANDBOX=docker`.

## Install the skill

Clone this repository, then link the skill so updates are picked up automatically.

macOS / Linux, from the repository directory:

```sh
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s "$PWD/skills/py-codemode" ~/.claude/skills/py-codemode
ln -s "$PWD/skills/py-codemode" ~/.agents/skills/py-codemode
```

Windows PowerShell, from the repository directory:

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills", "$HOME\.agents\skills" | Out-Null
New-Item -ItemType Junction -Path "$HOME\.claude\skills\py-codemode" -Target "$PWD\skills\py-codemode"
New-Item -ItemType Junction -Path "$HOME\.agents\skills\py-codemode" -Target "$PWD\skills\py-codemode"
```

## Use

Ask your agent to build a Python CLI with Code Mode for an API. It will copy the templates, implement a client, define the allowed operations, and create a wrapper that loads credentials from your secret store.

The resulting CLI supports individual operations, `describe`, and multi-step code:

```python
async def main(api):
    hanoi = await api.forecast(city='Hanoi')
    saigon = await api.forecast(city='Saigon')
    print('Fetched both forecasts')
    return {'hanoi': hanoi, 'saigon': saigon}
```

Run it with `weather run_code < forecast.py`. The response includes the result, captured logs, and an audit trail of calls.

## Credentials

Load credentials in a wrapper immediately before launching the CLI; do not export them in the agent's shell. Choose your platform's secret store: macOS Keychain (`security` or `kc-get`), Linux Secret Service (`secret-tool`), or Windows PowerShell SecretManagement. Follow the `secrets-env` skill when available. Ensure exception messages returned to the sandbox never contain credentials.

## Test

```sh
python3 -m unittest discover -s tests -v
```

The Docker test requires a running Docker daemon and the `python:3.12-slim` image. Run tests manually before pushing. See [technical details](docs/technical.md) for limits and sandbox behavior.
