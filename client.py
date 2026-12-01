#!/usr/bin/env python3
"""Клиент (n1). Состояния по диаграмме:
  1 создание запроса   (текст вводится с клавиатуры)
  2 ожидает ответ
  3 читает ответ
  4 обработка ошибки
Переходы: 1 -> 2 -> 3 -> 1 (успех);  3 -> 4 -> 1 (ошибка / неверный ответ / таймаут)

Обычный режим:      python client.py          (вводите ping, выход: exit)
Автоматический:     python client.py --auto 10 [--corrupt-rate 0.3]
"""
import argparse
import random
import time

from channel import Channel, DEFAULT_PATH

S_CREATE, S_WAIT, S_READ, S_ERROR = "1 создание запроса", "2 ожидает ответ", \
    "3 читает ответ", "4 обработка ошибки"


def log(state, msg=""):
    print(f"[client] [{state}] {msg}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=DEFAULT_PATH)
    ap.add_argument("--auto", type=int, default=0, metavar="N",
                    help="автоматический режим: сделать N обменов без ввода с клавиатуры")
    ap.add_argument("--timeout", type=float, default=2.0, help="таймаут ожидания ответа, с")
    ap.add_argument("--poll", type=float, default=0.05)
    ap.add_argument("--corrupt-rate", type=float, default=0.0,
                    help="(только с --auto) вероятность отправить испорченный запрос")
    args = ap.parse_args()
    auto = args.auto > 0

    ch = Channel(args.file)
    ch.write("")                                   # свободный канал
    state, seq, done, response, timed_out = S_CREATE, 1, 0, "", False
    if not auto:
        print("Вводите ping (выход: exit).")
    try:
        while not (auto and done >= args.auto):
            if state == S_CREATE:
                if auto:
                    text = "pang" if random.random() < args.corrupt_rate else "ping"
                else:
                    try:
                        text = input("> ").strip().lower()
                    except EOFError:
                        break
                    if text in ("exit", "quit"):
                        break
                    if not text:
                        continue
                msg = f"REQ {seq} {text}"
                log(state, f"отправляю {msg!r}")
                ch.write(msg)
                state = S_WAIT

            elif state == S_WAIT:
                deadline = time.monotonic() + args.timeout
                timed_out = True
                while time.monotonic() < deadline:
                    response = ch.read()
                    if response.startswith(("RESP", "ERR")):
                        timed_out = False
                        break
                    time.sleep(args.poll)
                state = S_READ

            elif state == S_READ:
                if timed_out:
                    response = "timeout (сервер не отвечает)"
                    state = S_ERROR
                    continue
                log(state, f"получено: {response!r}")
                if response == f"RESP {seq} pong":
                    print("Ответ сервера: pong")
                    done += 1
                    seq += 1
                    ch.write("")                   # освобождаем канал
                    state = S_CREATE               # 3 -> 1
                else:
                    state = S_ERROR                # 3 -> 4

            elif state == S_ERROR:
                log(state, f"ошибка: {response!r}")
                print(f"Ошибка: {response}")
                ch.write("")
                if auto:
                    time.sleep(0.2)                # в авто-режиме повторяем тот же seq
                else:
                    seq += 1                       # в ручном — новый запрос
                state = S_CREATE                   # 4 -> 1
        log(S_CREATE, f"завершено, успешных обменов: {done}")
    except KeyboardInterrupt:
        pass
    finally:
        ch.close()


if __name__ == "__main__":
    main()
