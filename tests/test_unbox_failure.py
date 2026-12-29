import unittest
import rpyc


class MyService(rpyc.Service):
    def exposed_orphan(self):
        """
        Returns a netref of a closed connection,
        so the client fails to inspect it when unboxing the reply.
        """
        with rpyc.connect_thread() as conn:
            return conn.root


class Test_ReplyUnboxFailure(unittest.TestCase):
    """
    A reply that fails to unbox must raise in the caller awaiting the result,
    not in the thread that happens to serve the reply,
    and must not leave the connection's receive lock held.
    """

    def setUp(self):
        self.conn = rpyc.connect_thread(remote_service=MyService)

    def tearDown(self):
        self.conn.close()

    def test_unbox_failure_of_reply(self):
        res = rpyc.async_(self.conn.root.orphan)()
        rpyc.spawn(self.conn.serve).join()
        self.assertTrue(res.error)
        self.assertRaises(EOFError, lambda: res.value)

        # times out if the serving thread did not release the receive lock
        self.conn.ping()


if __name__ == "__main__":
    unittest.main()
