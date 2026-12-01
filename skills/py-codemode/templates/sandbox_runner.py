"""Runner trong sandbox: chỉ stdlib; nhận code qua stdin, gọi host bằng từng dòng JSON."""
import asyncio
import io
import json
import sys

LIMIT = 24000
proto_in, proto_out = sys.stdin, sys.stdout
logs = io.StringIO()
sys.stdout = sys.stderr = logs


def send(message):
    proto_out.write(json.dumps(message, ensure_ascii=False, default=str) + '\n')
    proto_out.flush()


class Api:
    def __getattr__(self, op):
        if op.startswith('__'):
            raise AttributeError(op)

        async def call(**args):
            # Chặn trên stdio nên mọi lời gọi tuần tự, kể cả khi dùng gather.
            send({'call': op, 'args': args})
            reply = json.loads(proto_in.readline())
            if 'error' in reply:
                raise RuntimeError(f"{reply['error']['type']}: {reply['error']['message']}")
            return reply['ok']
        return call


def run():
    try:
        scope = {'__name__': 'sandbox'}
        exec(compile(json.loads(proto_in.readline())['code'], '<code>', 'exec'), scope)
        result = asyncio.run(scope['main'](Api()))
    except BaseException as exc:
        send({'fail': {'error': type(exc).__name__, 'message': str(exc), 'logs': logs.getvalue()}})
        return
    done = {'result': result, 'logs': logs.getvalue()}
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > LIMIT:
        done.update(result=text[:LIMIT], truncated=True)
    send({'done': done})


run()
