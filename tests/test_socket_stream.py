import errno
import gc
import socket
import threading
import unittest
import rpyc
from rpyc.core.stream import SocketStream


class _TransientTimeoutSocket:
    def __init__(self, sock, errors=()):
        self._sock = sock
        self._errors = list(errors)
        self.closed = False

    def queue_errors(self, errors):
        self._errors.extend(errors)

    def send(self, data):
        if self._errors:
            err = self._errors.pop(0)
            if err is not None:
                raise err
        return self._sock.send(data[:4])

    def recv(self, count):
        return self._sock.recv(count)

    def fileno(self):
        return self._sock.fileno()

    def shutdown(self, how):
        return self._sock.shutdown(how)

    def close(self):
        self.closed = True
        return self._sock.close()


class TestSocketStream(unittest.TestCase):
    def test_write_retries_on_socket_timeout_and_eagain(self):
        s1, s2 = socket.socketpair()
        wrapped = _TransientTimeoutSocket(
            s1,
            [socket.timeout("timed out"), None, OSError(errno.EAGAIN, "try again")],
        )
        writer = SocketStream(wrapped)
        reader = SocketStream(s2)
        try:
            writer.write(b"hello world")
            self.assertFalse(writer.closed)
            self.assertEqual(reader.read(11), b"hello world")
        finally:
            writer.close()
            reader.close()

    def test_write_closes_on_fatal_socket_error(self):
        s1, s2 = socket.socketpair()
        wrapped = _TransientTimeoutSocket(s1, [ConnectionResetError("reset")])
        writer = SocketStream(wrapped)
        try:
            with self.assertRaises(EOFError):
                writer.write(b"hello")
            self.assertTrue(writer.closed)
        finally:
            s2.close()

    def test_netref_del_survives_transient_send_timeout(self):
        s1, s2 = socket.socketpair()
        wrapped = _TransientTimeoutSocket(s1)
        server = rpyc.connect_stream(SocketStream(s2), service=rpyc.SlaveService)
        server_thread = threading.Thread(target=server.serve_all, daemon=True)
        server_thread.start()
        client = rpyc.connect_stream(SocketStream(wrapped), service=rpyc.MasterService)
        try:
            objs = [client.builtins.list([i]) for i in range(5)]
            wrapped.queue_errors([socket.timeout("send buffer full")])
            del objs
            gc.collect()
            self.assertFalse(client.closed)
            self.assertEqual(client.eval("1 + 1"), 2)
        finally:
            client.close()
            server.close()
            server_thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
