import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/py-codemode/templates'))
import codemode

class Client:
    def echo(self, value):
        return value

    def hang(self):
        time.sleep(5)

    def broken(self):
        raise OSError('private detail')

class CodeModeTests(unittest.TestCase):
    def test_internal_errors_are_hidden(self):
        code = 'async def main(api):\n    try:\n        await api.broken()\n    except RuntimeError as e:\n        return str(e)\n'
        with patch.object(codemode, 'OPS', ('broken',)):
            out = codemode.run_code(Client(), code)
        self.assertEqual(out['result'], 'SourceError: request failed')

    def run_code(self, code, **kwargs):
        with patch.dict('os.environ', {'CODEMODE_SANDBOX': 'process'}), patch.object(codemode, 'OPS', ('echo', 'broken')):
            return codemode.run_code(Client(), code, **kwargs)

    def test_calls_logs_and_audit(self):
        out = self.run_code('async def main(api):\n    x = await api.echo(value="a")\n    print(x)\n    return await api.echo(value=x + "b")')
        self.assertEqual((out['status'], out['result'], out['logs']), ('completed', 'ab', 'a\n'))
        self.assertEqual(len(out['calls']), 2)

    def test_limits_and_failure(self):
        out = self.run_code('async def main(api):\n    print("x" * 100000)\n    return "y" * 100000')
        self.assertTrue(out['truncated'])
        self.assertLess(len(out['logs']), 25000)
        out = self.run_code('async def main(api):\n    await api.nope()')
        self.assertEqual(out['error'], 'RuntimeError')
        out = self.run_code('async def main(api):\n    while True: pass', timeout=.1)
        self.assertEqual(out['error'], 'Timeout')
        for timeout in (0, 301, float('nan'), float('inf'), 'bad'):
            self.assertEqual(self.run_code('', timeout=timeout)['status'], 'error')

    def test_call_and_output_limits(self):
        out = self.run_code('async def main(api):\n    for i in range(201):\n        await api.echo(value=i)')
        self.assertEqual(out['message'], 'Too many calls')
        out = self.run_code('async def main(api):\n    await api.echo(value="x" * 2000)')
        self.assertIsInstance(out['calls'][0]['args'], str)
        with patch.object(codemode, 'MAX_READ', 1000):
            out = self.run_code('async def main(api):\n    await api.echo(value="x" * 2000)')
        self.assertEqual(out['message'], 'Output exceeds 16 MB')

    def test_invalid_protocol_and_stderr(self):
        for script in ('print("[1]")', 'print(\'{"done": 1}\')', 'print(\'{"fail": 1}\')'):
            with patch.object(codemode, 'sandbox_command', return_value=[sys.executable, '-c', script]):
                out = codemode.run_code(Client(), 'x')
            self.assertEqual(out['error'], 'ProtocolError')
        with patch.object(codemode, 'sandbox_command', return_value=[sys.executable, '-c', 'import sys; sys.stderr.write("x" * 1000000)']):
            out = codemode.run_code(Client(), 'x')
        self.assertLessEqual(len(out['message']), codemode.MAX_STDERR)

    def test_process_env_has_no_docker_or_secret(self):
        code = 'import os\nasync def main(api):\n    return sorted(os.environ)'
        with patch.dict('os.environ', {'DOCKER_HOST': 'tcp://x', 'MY_SECRET': 's'}):
            out = self.run_code(code)
        self.assertFalse([k for k in out['result'] if k.startswith('DOCKER_') or k == 'MY_SECRET'], out)

    def test_hung_binding_call_times_out(self):
        start = time.monotonic()
        with patch.dict('os.environ', {'CODEMODE_SANDBOX': 'process'}), patch.object(codemode, 'OPS', ('hang',)):
            out = codemode.run_code(Client(), 'async def main(api):\n    await api.hang()', timeout=1)
        self.assertEqual(out['error'], 'Timeout')
        self.assertLess(time.monotonic() - start, 2)

    def test_logs_bounded_while_running(self):
        out = self.run_code('async def main(api):\n    for i in range(200000):\n        print("line", i)')
        self.assertEqual(out['status'], 'completed')
        self.assertLess(len(out['logs']), 25000)
        self.assertIn('[logs truncated', out['logs'])

    def test_invalid_mode_and_timeout(self):
        with patch.dict('os.environ', {'CODEMODE_SANDBOX': 'Docker'}):
            self.assertEqual(codemode.run_code(Client(), '')['error'], 'ValueError')
        self.assertEqual(self.run_code('', timeout='bad')['error'], 'ValueError')

    def test_unserializable_result_reports_error(self):
        out = self.run_code('async def main(api):\n    a = []\n    a.append(a)\n    return a')
        self.assertEqual(out['error'], 'ValueError')
        self.assertIn('Circular', out['message'])

    def test_subprocess_stdout_does_not_corrupt_protocol(self):
        out = self.run_code('import subprocess, sys\nasync def main(api):\n    subprocess.run([sys.executable, "-c", "print(123)"])\n    return 42')
        self.assertEqual(out.get('result'), 42, out)

    def test_missing_docker(self):
        with patch.object(codemode, 'sandbox_command', return_value=['/nonexistent/docker']):
            self.assertEqual(codemode.run_code(Client(), '')['error'], 'SandboxError')


def docker_ready():
    import subprocess
    try:
        return subprocess.run(['docker', 'info'], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

@unittest.skipUnless(docker_ready(), 'Docker unavailable')
class DockerTests(unittest.TestCase):
    def test_network_and_secret_isolation(self):
        code = 'import os, socket\nasync def main(api):\n    try:\n        socket.create_connection(("1.1.1.1", 53), 2)\n        net = True\n    except OSError:\n        net = False\n    return [net, "CODEMODE_TEST_SECRET" in os.environ]'
        with patch.dict('os.environ', {'CODEMODE_SANDBOX': 'docker', 'CODEMODE_TEST_SECRET': 'secret'}):
            out = codemode.run_code(Client(), code, timeout=30)
        if 'docker pull' in out.get('message', ''):
            self.skipTest(out['message'])
        self.assertEqual(out.get('result'), [False, False], out)
