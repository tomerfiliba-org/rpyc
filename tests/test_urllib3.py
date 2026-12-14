import rpyc
from rpyc.utils.server import ThreadedServer
from rpyc import SlaveService
import unittest
try:
    import urllib3
    urllib3.request
    _urllib3_import_failed = False
except Exception:
    _urllib3_import_failed = True


@unittest.skipIf(_urllib3_import_failed, "urllib3 not available")
class TestUrllib3(unittest.TestCase):
    """ #547 """

    def setUp(self):
        self.cfg = {'sync_request_timeout': 60 * 60}
        self.server = ThreadedServer(SlaveService, port=0, auto_register=False, protocol_config=self.cfg)
        self.server.logger.quiet = False
        self.server._start_in_thread()
        self.conn = rpyc.classic.connect('localhost', port=self.server.port)

    def tearDown(self):
        self.conn.close()
        self.server.close()

    def test_http_header_dict_with_local_dict(self):
        urllib3_ = self.conn.modules.urllib3
        headers = {"X-Request-Id": "test", "Content-Type": "application/json"}
        header_dict = urllib3_.HTTPHeaderDict(headers)
        self.assertEqual(header_dict["X-Request-Id"], "test")
        self.assertEqual(header_dict["Content-Type"], "application/json")

    def test_http_header_dict_with_remote_dict(self):
        remote_dict = self.conn.builtins.dict({"X-Request-Id": "test"})
        header_dict = urllib3.HTTPHeaderDict(remote_dict)
        self.assertEqual(header_dict["X-Request-Id"], "test")

    def test_http_header_dict_with_remote_http_header_dict(self):
        urllib3_ = self.conn.modules.urllib3
        remote_headers = urllib3_.HTTPHeaderDict()
        remote_headers.add("Accept", "application/json")
        remote_headers.add("Accept", "text/plain")
        local_headers = urllib3.HTTPHeaderDict(remote_headers)
        self.assertEqual(local_headers.getlist("Accept"), ["application/json", "text/plain"])


if __name__ == "__main__":
    unittest.main()
