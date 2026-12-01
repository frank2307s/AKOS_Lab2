"""Канал обмена через ОДИН файл по файловому дескриптору (Linux и Windows).

Формат содержимого файла (одна строка):
    REQ  <seq> ping      - запрос клиента
    RESP <seq> pong      - успешный ответ сервера
    ERR  <seq> <reason>  - ответ сервера об ошибке
    (пусто)              - канал свободен

Безопасность доступа обеспечивается блокировкой файла:
  * Linux:   fcntl.flock(LOCK_EX)
  * Windows: msvcrt.locking по одному «служебному» байту далеко за концом данных
Любое чтение/запись выполняется только под блокировкой.
"""
import os
import sys
import tempfile
import time
from contextlib import contextmanager

IS_WINDOWS = sys.platform.startswith("win")
DEFAULT_PATH = os.path.join(tempfile.gettempdir(), "pingpong.chan")

if IS_WINDOWS:
    import msvcrt
    _LOCK_OFFSET = 1 << 30          # служебный байт, данные его не затрагивают
else:
    import fcntl


class Channel:
    def __init__(self, path: str = DEFAULT_PATH):
        flags = os.O_RDWR | os.O_CREAT
        if IS_WINDOWS:
            flags |= os.O_BINARY     # без преобразования \n -> \r\n
        self.fd = os.open(path, flags, 0o666)

    # ---------- блокировка ----------
    @contextmanager
    def locked(self):
        if IS_WINDOWS:
            while True:              # LK_NBLCK не ждёт -> опрашиваем сами
                try:
                    os.lseek(self.fd, _LOCK_OFFSET, os.SEEK_SET)
                    msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.005)
            try:
                yield
            finally:
                os.lseek(self.fd, _LOCK_OFFSET, os.SEEK_SET)
                msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(self.fd, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(self.fd, fcntl.LOCK_UN)

    # --- методы ниже вызывать ТОЛЬКО внутри `with ch.locked():` ---
    def _read(self) -> str:
        size = os.fstat(self.fd).st_size
        os.lseek(self.fd, 0, os.SEEK_SET)
        return os.read(self.fd, size).decode(errors="replace").strip()

    def _write(self, text: str) -> None:
        os.ftruncate(self.fd, 0)
        os.lseek(self.fd, 0, os.SEEK_SET)
        os.write(self.fd, text.encode())
        os.fsync(self.fd)

    # --- атомарные операции ---
    def read(self) -> str:
        with self.locked():
            return self._read()

    def write(self, text: str) -> None:
        with self.locked():
            self._write(text)

    def close(self) -> None:
        os.close(self.fd)
