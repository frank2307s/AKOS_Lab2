import os
import subprocess
import sys
import tempfile
import time
import unittest

from channel import Channel

class TestAKOSLab2(unittest.TestCase):
    def setUp(self):
        
        fd, self.chan_path = tempfile.mkstemp(prefix="test_chan_")
        os.close(fd)

        self.server_proc = subprocess.Popen(
            [sys.executable, "server.py", "--file", self.chan_path, "--poll", "0.01"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        time.sleep(0.2)

    def tearDown(self):
       
        if self.server_proc:
            self.server_proc.terminate()
            try:
                self.server_proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.server_proc.kill()
                self.server_proc.wait()
            if self.server_proc.stdout:
                self.server_proc.stdout.close()
            if self.server_proc.stderr:
                self.server_proc.stderr.close()

        if os.path.exists(self.chan_path):
            os.remove(self.chan_path)

    def wait_server_reply(self, ch: Channel, timeout: float = 1.5) -> str:

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            data = ch.read()
            if data.startswith(("RESP", "ERR")):
                return data
            time.sleep(0.02)
        return ""

    def test_1_valid_ping_pong(self):
       
        ch = Channel(self.chan_path)
        try:
            ch.write("REQ 1 ping")
            reply = self.wait_server_reply(ch)
            self.assertEqual(reply, "RESP 1 pong")
        finally:
            ch.close()

    def test_2_punctuation_normalization(self):

        ch = Channel(self.chan_path)
        try:
            ch.write("REQ 2   PiNg!! ")
            reply = self.wait_server_reply(ch)
            self.assertEqual(reply, "RESP 2 pong")
        finally:
            ch.close()

    def test_3_bad_request_and_recovery(self):

        ch = Channel(self.chan_path)
        try:
            ch.write("REQ 3 pang")
            reply = self.wait_server_reply(ch)
            self.assertEqual(reply, "ERR 3 bad_request")

            # Проверяем, что сервер вернулся в состояние 1 и обрабатывает следующий запрос
            ch.write("REQ 4 ping")
            reply2 = self.wait_server_reply(ch)
            self.assertEqual(reply2, "RESP 4 pong")
        finally:
            ch.close()

    def test_4_empty_and_malformed_requests(self):

        ch = Channel(self.chan_path)
        try:
            ch.write("REQ 5    ")
            self.assertEqual(self.wait_server_reply(ch), "ERR 5 empty_request")

            ch.write("REQ abc ping")
            self.assertEqual(self.wait_server_reply(ch), "ERR 0 bad_request")
        finally:
            ch.close()

    def test_5_client_timeout_when_server_dead(self):

        self.server_proc.terminate()
        self.server_proc.wait(timeout=2)

        res = subprocess.run(
            [sys.executable, "client.py", "--file", self.chan_path, "--auto", "1", "--timeout", "0.3"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, "Клиент не должен падать с исключением при мертвом сервере")
        self.assertIn("timeout", res.stdout.lower())

if __name__ == "__main__":
    unittest.main(verbosity=2)

