import os
import pty
import select
import threading


class PTYModem:
    """Small pseudo-terminal modem used by UART integration tests."""

    def __init__(self, responder):
        self.master, self.slave = pty.openpty()
        self.path = os.ttyname(self.slave)
        self.commands = []
        self.responder = responder
        self.stopped = False
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        buffer = b""
        try:
            while not self.stopped:
                if not select.select([self.master], [], [], 0.1)[0]:
                    continue
                buffer += os.read(self.master, 1024)
                while b"\r" in buffer:
                    raw, _, buffer = buffer.partition(b"\r")
                    value = raw.decode().strip()
                    if not value:
                        continue
                    self.commands.append(value)
                    self.responder(self, value)
        except OSError:
            pass

    def respond(self, value):
        os.write(self.master, value.encode())

    def close(self):
        self.stopped = True
        self.thread.join(0.5)
        os.close(self.master)
        os.close(self.slave)
        self.thread.join(0.3)
