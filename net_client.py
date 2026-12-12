import argparse
import random
import socket
import time

S_CREATE, S_WAIT, S_READ, S_ERROR = "1 создание запроса", "2 ожидает ответ", \
    "3 читает ответ", "4 обработка ошибки"


def log(state, msg=""):
    print(f"[client] [{state}] {msg}", flush=True)


MAX_LINE = 4096


def recv_line(sock, buf):
    while b"\n" not in buf:
        if len(buf) > MAX_LINE:
            raise OSError("слишком длинное сообщение")
        chunk = sock.recv(4096)
        if not chunk:
            return None, buf
        buf += chunk
    line, _, buf = buf.partition(b"\n")
    return line.decode(errors="replace").rstrip("\r"), buf


ap = argparse.ArgumentParser()
ap.add_argument("--host", default="127.0.0.1", help="IP-адрес или имя компьютера с сервером")
ap.add_argument("--port", type=int, default=5000)
ap.add_argument("--auto", type=int, default=0, metavar="N",
                help="автоматический режим: сделать N попыток без ввода с клавиатуры")
ap.add_argument("--timeout", type=float, default=2.0, help="таймаут ожидания ответа, с")
ap.add_argument("--corrupt-rate", type=float, default=0.0,
                help="(только с --auto) вероятность отправить испорченный запрос")
args = ap.parse_args()
auto = args.auto > 0

try:
    sock = socket.create_connection((args.host, args.port), timeout=args.timeout)
except OSError as e:
    print(f"Не удалось подключиться к {args.host}:{args.port}: {e}")
    raise SystemExit(1)

state, seq, done, attempts, response, lost, buf = S_CREATE, 1, 0, 0, "", False, b""
print(f"Подключено к {args.host}:{args.port}")
if not auto:
    print("Вводите ping (выход: exit).")
try:
    while not (auto and attempts >= args.auto):
        if state == S_CREATE:
            if auto:
                text = "pang" if random.random() < args.corrupt_rate else "ping"
            else:
                try:
                    text = input("> ")
                except EOFError:
                    break
                if text.strip().lower() in ("exit", "quit"):
                    break
            msg = f"REQ {seq} {text}"
            log(state, f"отправляю {msg!r}")
            try:
                sock.sendall((msg + "\n").encode())
            except OSError as e:
                response, lost, state = f"сетевая ошибка: {e}", True, S_ERROR
                continue
            state = S_WAIT

        elif state == S_WAIT:
            try:
                response, buf = recv_line(sock, buf)
                if response is None:
                    response, lost = "соединение закрыто сервером", True
            except socket.timeout:
                response, lost = "timeout (сервер не отвечает)", True
            except OSError as e:
                response, lost = f"сетевая ошибка: {e}", True
            state = S_READ

        elif state == S_READ:
            if lost:
                state = S_ERROR
                continue
            log(state, f"получено: {response!r}")
            if response == f"RESP {seq} pong":
                print("Ответ сервера: pong")
                done += 1
                attempts += 1
                seq += 1
                state = S_CREATE
            else:
                state = S_ERROR

        elif state == S_ERROR:
            log(state, f"ошибка: {response!r}")
            print(f"Ошибка: {response}")
            attempts += 1
            seq += 1
            if lost:
                sock.close()
                buf = b""
                try:
                    sock = socket.create_connection((args.host, args.port), timeout=args.timeout)
                    lost = False
                    print("Переподключился к серверу")
                except OSError as e:
                    print(f"Не удалось переподключиться: {e}")
                    break
            if auto:
                time.sleep(0.2)
            state = S_CREATE
    log(S_CREATE, f"завершено, успешных обменов: {done} из {attempts}")
except KeyboardInterrupt:
    pass
finally:
    sock.close()
