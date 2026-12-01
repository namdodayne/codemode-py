"""CLI: `<tool> <op> '<json>'`, `<tool> describe ['{"op":...}']`, `<tool> run_code ['{"timeout":60}'] < main.py`.

JSON result on stdout (exit 0); JSON error on stderr (exit 1). Replace Client and the error types.
"""
import argparse
import asyncio
import inspect
import json
import sys

from .client import Client, ConfigError, SourceError
from .codemode import OPS, describe, run_code


def main():
    parser = argparse.ArgumentParser(description='Read-only lookups; arguments are one JSON object.')
    parser.add_argument('operation', choices=OPS + ('run_code', 'describe'))
    parser.add_argument('arguments', nargs='?', default='{}', help='JSON object; run_code reads code from stdin')
    args = parser.parse_args()
    try:
        arguments = json.loads(args.arguments)
        if not isinstance(arguments, dict):
            raise ValueError('arguments must be a JSON object')
        if args.operation == 'run_code':
            timeout = float(arguments.get('timeout', 60))
            if not 0 < timeout <= 300:
                raise ValueError('timeout must be in (0, 300]')
            result = run_code(Client(), sys.stdin.read(), timeout=timeout)
            print(json.dumps(result, ensure_ascii=False, default=str))
            return 0 if result['status'] == 'completed' else 1
        if args.operation == 'describe':
            print(describe(Client, arguments.get('op')))
            return 0
        result = getattr(Client(), args.operation)(**arguments)
        if inspect.isawaitable(result):
            result = asyncio.run(result)
        print(json.dumps(result, ensure_ascii=False, default=str))
    except (ConfigError, SourceError, ValueError, TypeError) as exc:
        print(json.dumps({'error': type(exc).__name__, 'message': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
