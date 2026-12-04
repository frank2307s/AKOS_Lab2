import argparse
import random
import string
import time
import unicodedata

from channel import Channel, DEFAULT_PATH

S_WAIT, S_PROCESS, S_ERROR, S_SEND = "1 ожидание запроса", "2.1 обработка запроса", \
    "2.2 ошибка", "3 отправка ответа"


def log(state, msg=""):
    print(f"[server] [{state}] {msg}", flush=True)


def is_punct(c):
    return c.isspace() or c in string.punctuation or unicodedata.category(c).startswith("P")


def clean(text):
    start, end = 0, len(text)
    while start < end and is_punct(text[start]):
        start += 1
    while end > start and is_punct(text[end - 1]):
        end -= 1
    return text[start:end].lower()


ap = argparse.ArgumentParser()
ap.add_argument("--file", default=DEFAULT_PATH)
ap.add_argument("--poll", type=float, default=0.05, help="период опроса, с")
ap.add_argument("--fail-rate", type=float, default=0.0,
                help="вероятность внутреннего сбоя при обработке")
args = ap.parse_args()

ch = Channel(args.file)
state, seq, reason, request = S_WAIT, 0, "", ""
log(state, f"канал: {args.file}")
try:
    while True:
        if state == S_WAIT:
            data = ch.read()
            if data.startswith("REQ"):
                request = data
                state = S_PROCESS
            else:
                time.sleep(args.poll)

        elif state == S_PROCESS:
            log(state, f"получено: {request!r}")
            parts = request.split(None, 2)
            text = parts[2] if len(parts) == 3 else ""
            if len(parts) < 2 or not parts[1].isdigit():
                seq, reason, state = 0, "bad_request", S_ERROR
            elif not text.strip():
                seq, reason, state = int(parts[1]), "empty_request", S_ERROR
            elif clean(text) != "ping":
                seq, reason, state = int(parts[1]), "bad_request", S_ERROR
            elif random.random() < args.fail_rate:
                seq, reason, state = int(parts[1]), "internal_error", S_ERROR
            else:
                seq = int(parts[1])
                time.sleep(0.1)
                state = S_SEND

        elif state == S_ERROR:
            log(state, f"seq={seq}, причина={reason}")
            ch.write(f"ERR {seq} {reason}")
            state = S_WAIT

        elif state == S_SEND:
            log(state, f"RESP {seq} pong")
            ch.write(f"RESP {seq} pong")
            state = S_WAIT
except KeyboardInterrupt:
    pass
finally:
    ch.close()
