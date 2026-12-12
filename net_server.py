import argparse
import random
import socket
import string
import sys
import threading
import time
import unicodedata

S_WAIT, S_PROCESS, S_ERROR, S_SEND = "1 ожидание запроса", "2.1 обработка запроса", \
    "2.2 ошибка", "3 отправка ответа"


def log(addr, state, msg=""):
    print(f"[server] [{addr[0]}:{addr[1]}] [{state}] {msg}", flush=True)


def is_punct(c):
    return c.isspace() or c in string.punctuation or unicodedata.category(c).startswith("P")


def clean(text):
    start, end = 0, len(text)
    while start < end and is_punct(text[start]):
        start += 1
    while end > start and is_punct(text[end - 1]):
        end -= 1
    return text[start:end].lower()


MAX_LINE = 4096


def recv_line(conn, buf):
    while b"\n" not in buf:
        if len(buf) > MAX_LINE:
            raise OSError("слишком длинное сообщение")
        chunk = conn.recv(4096)
        if not chunk:
            return None, buf
        buf += chunk
    line, _, buf = buf.partition(b"\n")
    return line.decode(errors="replace").rstrip("\r"), buf


def handle(conn, addr):
    state, seq, reason, request, buf = S_WAIT, 0, "", "", b""
    log(addr, state, "клиент подключился")
    try:
        while True:
            if state == S_WAIT:
                request, buf = recv_line(conn, buf)
                if request is None:
                    break
                state = S_PROCESS

            elif state == S_PROCESS:
                log(addr, state, f"получено: {request!r}")
                parts = request.split(None, 2)
                text = parts[2] if len(parts) == 3 else ""
                num = int(parts[1]) if len(parts) > 1 and parts[1].isdecimal() and len(parts[1]) <= 9 else None
                if len(parts) < 2 or parts[0] != "REQ" or num is None:
                    seq, reason, state = 0, "bad_request", S_ERROR
                elif not text.strip():
                    seq, reason, state = num, "empty_request", S_ERROR
                elif clean(text) != "ping":
                    seq, reason, state = num, "bad_request", S_ERROR
                elif random.random() < args.fail_rate:
                    seq, reason, state = num, "internal_error", S_ERROR
                else:
                    seq = num
                    time.sleep(0.1)
                    state = S_SEND

            elif state == S_ERROR:
                log(addr, state, f"seq={seq}, причина={reason}")
                conn.sendall(f"ERR {seq} {reason}\n".encode())
                state = S_WAIT

            elif state == S_SEND:
                log(addr, state, f"RESP {seq} pong")
                conn.sendall(f"RESP {seq} pong\n".encode())
                state = S_WAIT
    except OSError as e:
        log(addr, state, f"ошибка соединения: {e}")
    finally:
        conn.close()
        log(addr, state, "клиент отключился")


ap = argparse.ArgumentParser()
ap.add_argument("--host", default="0.0.0.0", help="на каком адресе слушать (0.0.0.0 = на всех)")
ap.add_argument("--port", type=int, default=5000)
ap.add_argument("--fail-rate", type=float, default=0.0,
                help="вероятность внутреннего сбоя при обработке")
args = ap.parse_args()

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
if sys.platform != "win32":
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((args.host, args.port))
srv.listen()
srv.settimeout(1.0)
print(f"[server] слушаю {args.host}:{args.port}", flush=True)
try:
    while True:
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        conn.settimeout(None)
        threading.Thread(target=handle, args=(conn, addr), daemon=True).start()
except KeyboardInterrupt:
    pass
finally:
    srv.close()
