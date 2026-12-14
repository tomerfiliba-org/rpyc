from __future__ import with_statement
import rpyc
import unittest

from contextlib import contextmanager


class CatchingContext(object):
    def __init__(self, expected_type):
        self.expected_type = expected_type
        self.exc_info = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.exc_info = (exc_type, exc_val, exc_tb)
        return exc_type is not None and issubclass(exc_type, self.expected_type)


class MyService(rpyc.Service):

    on_context_enter = False
    on_context_exit = False
    on_context_exc = False
    caught_exc = None

    @contextmanager
    def exposed_context(self, y):
        self.on_context_enter = True
        try:
            yield 17 + y
        except Exception:
            self.on_context_exc = True
            raise
        finally:
            self.on_context_exit = True

    @contextmanager
    def exposed_suppressing_context(self):
        try:
            yield
        except ValueError as exc:
            self.caught_exc = exc

    def exposed_catching_context(self):
        self.last_ctx = CatchingContext(ValueError)
        return self.last_ctx

    def exposed_raise_value_error(self, msg):
        raise ValueError(msg)


class TestContextManagers(unittest.TestCase):
    def setUp(self):
        self.service = MyService()
        self.conn = rpyc.connect_thread(remote_service=self.service)

    def tearDown(self):
        self.conn.close()

    def test_context(self):
        service = self.service
        with self.conn.root.context(3) as x:
            self.assertTrue(service.on_context_enter)
            self.assertFalse(service.on_context_exc)
            self.assertFalse(service.on_context_exit)
            self.assertEqual(x, 20)
        self.assertFalse(service.on_context_exc)
        self.assertTrue(service.on_context_exit)

    def test_context_exception(self):
        class MyException(Exception):
            pass

        service = self.service

        def use_context():
            with self.conn.root.context(3):
                self.assertTrue(service.on_context_enter)
                self.assertFalse(service.on_context_exc)
                self.assertFalse(service.on_context_exit)
                raise MyException()

        self.assertRaises(MyException, use_context)

        self.assertTrue(service.on_context_exc)
        self.assertTrue(service.on_context_exit)

    def test_context_catch_remote_exception(self):
        service = self.service
        with self.conn.root.suppressing_context():
            self.conn.root.raise_value_error("Hello, World!")
        self.assertIsInstance(service.caught_exc, ValueError)
        self.assertEqual(service.caught_exc.args, ("Hello, World!",))

    def test_context_exit_receives_exception_type_and_value(self):
        service = self.service
        with self.conn.root.catching_context():
            raise ValueError("boom")
        exc_type, exc_val, exc_tb = service.last_ctx.exc_info
        self.assertTrue(issubclass(exc_type, ValueError))
        self.assertIsInstance(exc_val, ValueError)
        self.assertEqual(exc_val.args, ("boom",))
        self.assertIsNotNone(exc_tb)

    def test_context_exit_stop_iteration(self):
        service = self.service
        ctx = CatchingContext(StopIteration)
        service.exposed_catching_context = lambda: ctx
        with self.conn.root.catching_context():
            raise StopIteration()
        exc_type, exc_val, exc_tb = ctx.exc_info
        self.assertIs(exc_type, StopIteration)
        self.assertIsInstance(exc_val, StopIteration)
        self.assertIsNotNone(exc_tb)

    def test_context_exit_legacy_netref_exception_class(self):
        service = self.service
        ctx = self.conn.root.catching_context()
        ctx.__enter__()
        res = rpyc.core.netref.syncreq(ctx, rpyc.core.consts.HANDLE_CTXEXIT, ValueError)
        self.assertTrue(res)
        exc_type, exc_val, exc_tb = service.last_ctx.exc_info
        self.assertIs(exc_type, ValueError)
        self.assertIsInstance(exc_val, ValueError)
        self.assertIsNotNone(exc_tb)


if __name__ == "__main__":
    unittest.main()
