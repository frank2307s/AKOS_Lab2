#!/usr/bin/env python3
"""Сервер (n2). Состояния по диаграмме:
  1   ожидание запроса
  2.1 обработка запроса
  2.2 ошибка
  3   отправка ответа
Переходы: 1 -> 2.1 -> 3 -> 1   и   1 -> 2.2 -> 1
"""
import argparse
import random
import time

from channel import Channel, DEFAULT_PATH

S_WAIT, S_PROCESS, S_ERROR, S_SEND = "1 ожидание запроса", "2.1 обработка запроса", \
    "2.2 ошибка", "3 отправка ответа"


def log(state, msg=""):
    print(f"[server] [{state}] {msg}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=DEFAULT_PATH)
    ap.add_argument("--poll", type=float, default=0.05, help="период опроса, с")
    ap.add_argument("--fail-rate", type=float, default=0.0,
                    help="вероятность внутреннего сбоя при обработке (для демонстрации 2.2)")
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
                parts = request.split()
                if len(parts) != 3 or not parts[1].isdigit() or parts[2] != "ping":
                    seq = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
                    reason, state = "bad_request", S_ERROR
                elif random.random() < args.fail_rate:
                    seq, reason, state = int(parts[1]), "internal_error", S_ERROR
                else:
                    seq = int(parts[1])
                    time.sleep(0.1)                 # «полезная работа»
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


if __name__ == "__main__":
    main()
