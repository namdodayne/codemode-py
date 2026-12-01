"""Run agent code in a secret-free sandbox; the host holds the API binding."""
import asyncio
import contextlib
import inspect
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

OPS: tuple[str, ...] = ()  # Fill in allowed binding methods.
ERRORS: tuple[type[Exception], ...] = (ValueError, TypeError)  # Add safe package exceptions.
BOOTSTRAP = "import sys,json;exec(json.loads(sys.stdin.readline())['runner'],{'__name__':'__main__'})"
RUNNER = (Path(__file__).parent / 'sandbox_runner.py').read_text()
MAX_LINE = 4 * 1024 * 1024
MAX_READ = 16 * 1024 * 1024
MAX_STDERR = 64 * 1024
MAX_CALLS = 200


def describe(binding, op: str | None = None) -> str:
    """Stub async def của các hàm tra cứu, hoặc của một op."""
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
    mode = os.environ.get('CODEMODE_SANDBOX', 'process')
    if mode not in ('process', 'docker'):
        raise ValueError('CODEMODE_SANDBOX must be process or docker')
    if mode == 'process':
        return [sys.executable, '-I', '-c', BOOTSTRAP]
    image = os.environ.get('CODEMODE_IMAGE', 'python:3.12-slim')
    return ['docker', 'run', '--rm', '-i', '--pull', 'never', '--name', name, '--network', 'none', '--read-only',
            '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--user', '65534:65534', '--memory', '256m',
            '--memory-swap', '256m', '--cpus', '1', '--pids-limit', '64', image, 'python', '-I', '-c', BOOTSTRAP]


def sandbox_env(docker: bool) -> dict:
    """Env tối thiểu: DOCKER_* chỉ cho docker CLI, không bao giờ cho process sandbox."""
    keep = {'PATH', 'HOME'} | ({'SYSTEMROOT', 'TEMP', 'TMP'} if os.name == 'nt' else set())
    return {k: v for k, v in os.environ.items() if k.upper() in keep or (docker and k.startswith('DOCKER_'))}


def _call(binding, op, args):
    if op not in OPS:
        raise ValueError(f'Op not allowed: {op}')
    if not isinstance(args, dict):
        raise TypeError('args must be a JSON object')
    result = getattr(binding, op)(**args)
    return asyncio.run(result) if inspect.isawaitable(result) else result


def run_code(binding, code: str, *, timeout: float = 60) -> dict:
    """Chạy code định nghĩa async def main(api); trả completed/error kèm result, logs, calls."""
    name = f'codemode-{uuid.uuid4()}'
    image = os.environ.get('CODEMODE_IMAGE', 'python:3.12-slim')
    calls, timed_out, stderr = [], threading.Event(), bytearray()
    deadline = time.monotonic() + timeout if isinstance(timeout, (int, float)) else 0

    def error(kind, message):
        return {'status': 'error', 'error': kind, 'message': message, 'logs': '', 'calls': calls}

    try:
        if not isinstance(timeout, (int, float)) or not 0 < timeout <= 300:
            return error('ValueError', 'timeout must be in (0, 300]')
        command = sandbox_command(name)
        docker = command[0] == 'docker'
        env = sandbox_env(docker)
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    except ValueError as exc:
        return error('ValueError', str(exc))
    except (OSError, TypeError) as exc:
        return error('SandboxError', str(exc))

    def drain():
        # Giữ 64 KB đầu, đọc bỏ phần còn lại để child không bị chặn.
        while chunk := proc.stderr.read1(65536):
            stderr.extend(chunk[:MAX_STDERR - len(stderr)])
    reader = threading.Thread(target=drain, daemon=True)
    reader.start()

    def docker_kill():
        if docker:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                subprocess.run(['docker', 'kill', name], capture_output=True, timeout=10, check=False)

    def kill():
        timed_out.set()
        docker_kill()
        with contextlib.suppress(OSError):
            proc.kill()

    # Hạn chót cho cả lần chạy, kể cả khi code im lặng lặp vô hạn.
    timer = threading.Timer(timeout, kill)
    timer.start()

    def send(message):
        proc.stdin.write(json.dumps(message, ensure_ascii=False, default=str).encode() + b'\n')
        proc.stdin.flush()

    try:
        send({'runner': RUNNER})
        send({'code': code})
        total = 0
        while True:
            line = proc.stdout.readline(MAX_LINE + 1)
            if not line:
                if timed_out.is_set():
                    return error('Timeout', f'Exceeded {timeout}s')
                proc.wait()
                reader.join(5)
                detail = stderr.decode(errors='replace').strip()
                if 'No such image' in detail:
                    return error('SandboxError', f'Sandbox image missing; run: docker pull {image}')
                return error('SandboxError', detail or 'Sandbox exited without result')
            total += len(line)
            if len(line) > MAX_LINE:
                return error('ProtocolError', 'Line exceeds 4 MB')
            if total > MAX_READ:
                return error('ProtocolError', 'Output exceeds 16 MB')
            try:
                message = json.loads(line)
            except json.JSONDecodeError as exc:
                return error('Timeout', f'Exceeded {timeout}s') if timed_out.is_set() else error('ProtocolError', str(exc))
            if not isinstance(message, dict):
                return error('ProtocolError', 'Message must be a JSON object')
            for key, status in (('done', 'completed'), ('fail', 'error')):
                if key in message:
                    if not isinstance(message[key], dict):
                        return error('ProtocolError', f'{key} must be a JSON object')
                    # Dòng kết quả đầy đủ thắng timer bắn cùng lúc.
                    return {**message[key], 'status': status, 'calls': calls}
            if timed_out.is_set():
                return error('Timeout', f'Exceeded {timeout}s')
            if len(calls) >= MAX_CALLS:
                return error('ProtocolError', 'Too many calls')
            op, args = message.get('call'), message.get('args')
            box = {}

            def work():
                try:
                    box['reply'] = {'ok': _call(binding, op, args)}
                except ERRORS as exc:
                    box['reply'] = {'error': {'type': type(exc).__name__, 'message': str(exc)}}
                except Exception:
                    # Lỗi nội bộ (asyncpg, mạng...) không lộ chi tiết vào sandbox.
                    box['reply'] = {'error': {'type': 'SourceError', 'message': 'request failed'}}
            # shortcut: a hung call thread lingers (daemon) until process exit; fine for a one-shot CLI.
            worker = threading.Thread(target=work, daemon=True)
            worker.start()
            worker.join(max(0, deadline - time.monotonic()))
            if worker.is_alive() or timed_out.is_set():
                kill()
                return error('Timeout', f'Exceeded {timeout}s')
            reply = box['reply']
            preview = json.dumps(args, ensure_ascii=False, default=str)
            calls.append({'op': op, 'args': args if len(preview) <= 1000 else preview[:1000] + '...', 'ok': 'ok' in reply})
            send(reply)
    except Exception as exc:
        return error('Timeout', f'Exceeded {timeout}s') if timed_out.is_set() else error('ProtocolError', str(exc))
    finally:
        timer.cancel()
        # Kể cả sau done/fail sạch: bảo đảm container đã bị xoá.
        docker_kill()
        if proc.poll() is None:
            with contextlib.suppress(OSError):
                proc.kill()
        for pipe in (proc.stdin, proc.stdout):
            with contextlib.suppress(OSError):
                pipe.close()
        proc.wait()
        reader.join(5)
        proc.stderr.close()
