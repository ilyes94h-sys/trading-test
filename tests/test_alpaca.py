"""Client Alpaca : une lecture ratée est réessayée, un ordre jamais."""
import io
import unittest
import urllib.error
from unittest import mock

from trading import alpaca


def http(code):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b"detail"))


class TestRequest(unittest.TestCase):
    def call(self, method, effects):
        self.opened = mock.Mock(side_effect=effects)
        with mock.patch.object(alpaca.urllib.request, "urlopen", self.opened), mock.patch.object(alpaca.time, "sleep"):
            return alpaca._request(method, alpaca.config.ALPACA_TRADING_URL + "/v2/account", body={} if method == "POST" else None)

    def test_read_is_retried_after_a_glitch(self):
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = b'{"a": 1}'
        self.assertEqual(self.call("GET", [http(503), TimeoutError(), ok]), {"a": 1})

    def test_read_gives_up_after_three_tries(self):
        with self.assertRaisesRegex(alpaca.AlpacaError, "HTTP 429"):
            self.call("GET", [http(429)] * 5)
        self.assertEqual(self.opened.call_count, 3)

    def test_refusal_is_not_retried(self):
        with self.assertRaisesRegex(alpaca.AlpacaError, "HTTP 401.*Clés refusées"):
            self.call("GET", [http(401)] * 3)
        self.assertEqual(self.opened.call_count, 1)

    def test_order_is_never_sent_twice(self):
        for err in (http(503), TimeoutError()):
            with self.assertRaises((alpaca.AlpacaError, OSError)):
                self.call("POST", [err] * 3)
            self.assertEqual(self.opened.call_count, 1)


if __name__ == "__main__":
    unittest.main()
