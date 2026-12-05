import os
import rpyc
import tempfile
from rpyc.utils.server import Server, ThreadedServer, ThreadPoolServer
from rpyc import SlaveService
import unittest


class Test_ThreadedServer(unittest.TestCase):

    def setUp(self):
        self.server = ThreadedServer(SlaveService, port=18878, auto_register=False)
        self.server.logger.quiet = False
        self.server._start_in_thread()

    def tearDown(self):
        while self.server.clients:
            pass
        self.server.close()

    def test_connection(self):
        conn = rpyc.classic.connect("localhost", port=18878)
        print(conn.modules.sys)
        print(conn.modules["xml.dom.minidom"].parseString("<a/>"))
        conn.execute("x = 5")
        self.assertEqual(conn.namespace["x"], 5)
        self.assertEqual(conn.eval("1+x"), 6)
        conn.close()


class Test_ThreadedServerOverUnixSocket(unittest.TestCase):

    def setUp(self):
        self.socket_path = tempfile.mktemp()
        self.server = ThreadedServer(SlaveService, socket_path=self.socket_path, auto_register=False)
        self.server.logger.quiet = False
        self.server._start_in_thread()

    def tearDown(self):
        self.server.close()
        os.remove(self.socket_path)

    def test_connection(self):
        c = rpyc.classic.unix_connect(self.socket_path)
        print(c.modules.sys)
        print(c.modules["xml.dom.minidom"].parseString("<a/>"))
        c.execute("x = 5")
        self.assertEqual(c.namespace["x"], 5)
        self.assertEqual(c.eval("1+x"), 6)
        c.close()


class Test_ThreadPoolServer(Test_ThreadedServer):

    def setUp(self):
        self.server = ThreadPoolServer(SlaveService, port=18878, auto_register=False)
        self.server.logger.quiet = False
        self.server._start_in_thread()


if __name__ == "__main__":
    unittest.main()


class FakeConnection:
    """Stands in for a connection; records whether it was closed."""

    def __init__(self, poll_result=False, poll_error=None):
        self.poll_result = poll_result
        self.poll_error = poll_error
        self.closed = False

    def poll(self):
        if self.poll_error is not None:
            raise self.poll_error
        return self.poll_result

    def close(self):
        self.closed = True


class Test_ThreadPoolServerConnectionOwnership(unittest.TestCase):

    def setUp(self):
        # not started: no threads, and the listener is only bound, never served
        self.server = ThreadPoolServer(SlaveService, port=0, auto_register=False)

    def tearDown(self):
        Server.close(self.server)

    def test_stale_eof_does_not_close_the_connection_that_reused_the_fd(self):
        old = FakeConnection(poll_error=EOFError())
        new = FakeConnection()
        self.server.fd_to_conn[7] = new
        self.server._drop_connection(7, old)
        self.assertFalse(new.closed)
        self.assertIs(self.server.fd_to_conn[7], new)

    def test_drop_connection_without_owner_removes_current_connection(self):
        conn = FakeConnection()
        self.server.fd_to_conn[8] = conn
        self.server._drop_connection(8)
        self.assertTrue(conn.closed)
        self.assertNotIn(8, self.server.fd_to_conn)

    def test_eof_on_served_connection_drops_it(self):
        conn = FakeConnection(poll_error=EOFError())
        self.server.fd_to_conn[9] = conn
        self.server._serve_requests(9)
        self.assertTrue(conn.closed)
        self.assertNotIn(9, self.server.fd_to_conn)

    def test_serve_requests_on_dropped_fd_returns_without_requeueing(self):
        self.server._serve_requests(10)
        self.assertTrue(self.server._active_connection_queue.empty())
        self.assertNotIn(10, self.server.fd_to_conn)
