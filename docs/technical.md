# Technical details

The host holds the client binding and credentials. The sandbox runs `async def main(api)` and exchanges JSON lines with the host. Fill in `OPS` and `ERRORS` in the template; only expose exceptions whose messages are safe to disclose. Other errors become `SourceError: request failed`. Load credentials in a wrapper just before starting the CLI.

The default `CODEMODE_SANDBOX=process` filters the environment, but code still has access to the user's network, files, and secret-store tools such as `kc-get`. Use it only for trusted code. `CODEMODE_SANDBOX=docker` uses a network-isolated, read-only container; prepare it with `docker pull python:3.12-slim`. Set `CODEMODE_IMAGE` to use another image. Invalid sandbox modes return an error.

Timeouts must be greater than zero and at most 300 seconds. The host limits each run to 200 calls, 4 MB per line, 16 MB total output, and 64 KB of captured stderr. Audit arguments longer than 1,000 characters are previewed. Results and logs are capped at approximately 24,000 characters. A timeout returns even if a host operation hangs, but cannot cancel its thread; configure timeouts in the client too. Subprocess or native output written directly to stdout is redirected to stderr and is not included in logs.

Tests use the Python standard library and the process sandbox. The Docker test runs when Docker and the image are available. There is no CI: run `python3 -m unittest discover -s tests` before pushing.
