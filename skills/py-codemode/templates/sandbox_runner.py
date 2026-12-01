"""Runner trong sandbox: chỉ stdlib; nhận code qua stdin, gọi host bằng từng dòng JSON."""
import asyncio
import json
import sys

LIMIT = 24000
proto_in, proto_out = sys.stdin, sys.stdout


class Logs:
    """Giữ tối đa LIMIT ký tự ngay khi chạy; phần sau chỉ đếm."""
    def __init__(self):
        self.parts, self.size, self.dropped = [], 0, 0

    def write(self, text):
        keep = text[:max(0, LIMIT - self.size)]
        self.parts.append(keep)
        self.size += len(keep)
        self.dropped += len(text) - len(keep)
        return len(text)

    def flush(self):
        pass

    def getvalue(self):
        text = ''.join(self.parts)
        return text + f'\n...[logs truncated, {self.dropped} chars dropped]' if self.dropped else text


logs = Logs()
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


def captured():
    return logs.getvalue()


def run():
    try:
        scope = {'__name__': 'sandbox'}
        exec(compile(json.loads(proto_in.readline())['code'], '<code>', 'exec'), scope)
        result = asyncio.run(scope['main'](Api()))
    except BaseException as exc:
        send({'fail': {'error': type(exc).__name__, 'message': str(exc), 'logs': captured()}})
        return
    done = {'result': result, 'logs': captured()}
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > LIMIT:
        done.update(result=text[:LIMIT], truncated=True)
    send({'done': done})


run()
