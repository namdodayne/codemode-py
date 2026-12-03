<div align="center">

<img src="assets/logo.svg" width="96" alt="py-codemode logo">

# py-codemode

**A custom agent skill for Python Code Mode**

Build a CLI once. Let your agent compose API calls in Python.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Agent skill](https://img.shields.io/badge/Agent_skill-Claude_Code_%7C_Codex-7957D5)
![Sandbox](https://img.shields.io/badge/Sandbox-process_%7C_Docker-2496ED?logo=docker&logoColor=white)

[Install](#install-the-skill) &nbsp;·&nbsp; [How it works](#how-it-works) &nbsp;·&nbsp; [Use](#use) &nbsp;·&nbsp; [Security](#security--credentials)

</div>

---

## How it works

Give an agent a Python API and let it build a small CLI, a host-side client, and a sandbox runner. The agent writes `async def main(api)` to compose calls, while the host manages the API credentials.

The approach is inspired by [Cloudflare Code Mode](https://blog.cloudflare.com/code-mode-mcp/) and [Anthropic's code execution for agents](https://www.anthropic.com/research/code-execution-with-mcp), alongside the CLI-Anything workflow. This is an independent Python implementation, not an official Cloudflare or Anthropic project.

```text
Agent Python code → sandbox → allowed API calls → host client → API
```

The skill provides templates rather than a ready-made API integration.

| | What you get |
| --- | --- |
| 🧩 **Compose** | Combine API calls in a single Python function. |
| 🔎 **Discover** | Load operation signatures on demand with `describe`. |
| 🔐 **Control** | Allowlist operations and keep credentials in the host environment. |

> [!IMPORTANT]
> The default process sandbox filters environment variables, but can still access the user's files, network, and secret-store tools. Use it only for trusted code. For stronger isolation, select Docker with `CODEMODE_SANDBOX=docker`.

## Install the skill

Clone this repository, then link the skill so updates are picked up automatically.

macOS / Linux, from the repository directory:

```sh
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s "$PWD/skills/py-codemode" ~/.claude/skills/py-codemode
ln -s "$PWD/skills/py-codemode" ~/.agents/skills/py-codemode
```

<details>
<summary>🪟 Windows PowerShell</summary>

Run from the repository directory:

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills", "$HOME\.agents\skills" | Out-Null
New-Item -ItemType Junction -Path "$HOME\.claude\skills\py-codemode" -Target "$PWD\skills\py-codemode"
New-Item -ItemType Junction -Path "$HOME\.agents\skills\py-codemode" -Target "$PWD\skills\py-codemode"
```

</details>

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

## Security & credentials

Load credentials in a wrapper immediately before launching the CLI; do not export them in the agent's shell. Choose your platform's secret store: macOS Keychain (`security` or `kc-get`), Linux Secret Service (`secret-tool`), or Windows PowerShell SecretManagement. Follow the `secrets-env` skill when available. Ensure exception messages returned to the sandbox never contain credentials.

## Test

```sh
python3 -m unittest discover -s tests -v
```

The Docker test requires a running Docker daemon and the `python:3.12-slim` image. Run tests manually before pushing. See [technical details](docs/technical.md) for limits and sandbox behavior.
