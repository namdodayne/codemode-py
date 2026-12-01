"""Code Mode host: run agent-written `async def main(api)` in a sandbox without secrets.

Copy into <package>/codemode.py next to sandbox_runner.py. Set OPS to the binding's
public method names and ERRORS to the exceptions that are safe to show the sandbox.
"""
import asyncio
import inspect
import json
import os
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

OPS: tuple[str, ...] = ()  # e.g. ('vpn_user', 'jira_search'); the sandbox can call only these
ERRORS: tuple[type[Exception], ...] = (ValueError, TypeError)  # add the package's ConfigError, SourceError
BOOTSTRAP = "import sys,json;exec(json.loads(sys.stdin.readline())['runner'],{'__name__':'__main__'})"
RUNNER = (Path(__file__).parent / 'sandbox_runner.py').read_text()
MAX_LINE = 4 * 1024 * 1024


def describe(binding, op: str | None = None) -> str:
    """Return `async def` stubs (signature + docstring) for every op, or one op."""
    if op is not None and op not in OPS:
        raise ValueError(f'Unknown op: {op}')
    stubs = []
    for name in (op,) if op else OPS:
        method = getattr(binding, name)
        signature = str(inspect.signature(method)).replace('(self, ', '(', 1)
        doc = (inspect.getdoc(method) or '').replace('\n', '\n    ')
        stubs.append(f'async def {name}{signature}:\n    """{doc}"""')
    return '\n\n'.join(stubs)


def sandbox_command(name: str) -> list[str]:
    """Docker without network when CODEMODE_SANDBOX=docker; otherwise a local process with no secrets in env."""
    if os.environ.get('CODEMODE_SANDBOX') != 'docker':
        return [sys.executable, '-I', '-c', BOOTSTRAP]
    image = os.environ.get('CODEMODE_IMAGE', 'python:3.12-slim')
    return ['docker', 'run', '--rm', '-i', '--pull', 'never', '--name', name, '--network', 'none', '--read-only',
            '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--user', '65534:65534', '--memory', '256m',
            '--pids-limit', '64', image, 'python', '-I', '-c', BOOTSTRAP]


def _call(binding, op, args):
    if op not in OPS:
        raise ValueError(f'Op not allowed: {op}')
    if not isinstance(args, dict):
        raise TypeError('args must be a JSON object')
    result = getattr(binding, op)(**args)
    return asyncio.run(result) if inspect.isawaitable(result) else result


def run_code(binding, code: str, *, timeout: float = 60) -> dict:
    """Run code defining `async def main(api)`; return {status: completed|error, result|error, logs, calls}."""
    name = f'codemode-{uuid.uuid4()}'
    command = sandbox_command(name)
    docker = command[0] == 'docker'
    # Only these variables reach the sandbox process; secrets stay in this process.
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME') or k.startswith('DOCKER_')}
    calls, timed_out = [], threading.Event()
    with tempfile.TemporaryFile() as stderr:
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr, env=env)

        def kill():
            timed_out.set()
            if docker:
                subprocess.run(['docker', 'kill', name], capture_output=True, timeout=10, check=False)
            proc.kill()

        timer = threading.Timer(timeout, kill)  # deadline for the whole run, even a silent infinite loop
        timer.start()

        def send(message):
            proc.stdin.write(json.dumps(message, ensure_ascii=False, default=str).encode() + b'\n')
            proc.stdin.flush()

        def error(kind, message):
            return {'status': 'error', 'error': kind, 'message': message, 'logs': '', 'calls': calls}

        try:
            send({'runner': RUNNER})
            send({'code': code})
            while True:
                line = proc.stdout.readline(MAX_LINE + 1)
                if timed_out.is_set():
                    return error('Timeout', f'Exceeded {timeout}s')
                if not line:
                    stderr.seek(0)
                    detail = stderr.read().decode(errors='replace').strip()
                    if 'No such image' in detail:
                        return error('SandboxError', f'Image missing; run: docker pull {command[-5]}')
                    return error('SandboxError', detail or 'Sandbox exited without result')
                if len(line) > MAX_LINE:
                    return error('ProtocolError', 'Line exceeds 4 MB')
                message = json.loads(line)
                if 'done' in message:
                    return {'status': 'completed', **message['done'], 'calls': calls}
                if 'fail' in message:
                    return {'status': 'error', **message['fail'], 'calls': calls}
                op, args = message.get('call'), message.get('args')
                try:
                    reply = {'ok': _call(binding, op, args)}
                except ERRORS as exc:
                    reply = {'error': {'type': type(exc).__name__, 'message': str(exc)}}
                calls.append({'op': op, 'args': args, 'ok': 'ok' in reply})
                send(reply)
        except (BrokenPipeError, json.JSONDecodeError) as exc:
            return error('Timeout', f'Exceeded {timeout}s') if timed_out.is_set() else error('ProtocolError', str(exc))
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
            proc.communicate()
