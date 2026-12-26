import unittest

from miner_probe import (
    close_subtensor,
    get_endpoint,
    parse_netuids,
    validate_probe_options,
)


class TestMinerProbeValidation(unittest.TestCase):
    def test_close_subtensor_calls_sdk_close(self):
        class Client:
            closed = False

            def close(self):
                self.closed = True

        client = Client()
        close_subtensor(client)
        self.assertTrue(client.closed)

    def test_close_subtensor_tolerates_missing_close(self):
        close_subtensor(object())

    def test_valid_defaults_and_limits(self):
        self.assertEqual(parse_netuids("79,32,5,13,18"), [79, 32, 5, 13, 18])
        self.assertEqual(validate_probe_options("0,65535", 150, 30), [0, 65535])
        self.assertEqual(validate_probe_options("5", 1, 0.1), [5])

    def test_rejects_invalid_netuids(self):
        for value in ("", "x", "-1", "65536", "5,5", ",".join(map(str, range(33)))):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_netuids(value)

    def test_rejects_unsafe_top_and_timeout(self):
        for top in (0, -1, 151):
            with self.subTest(top=top), self.assertRaises(ValueError):
                validate_probe_options("5", top, 3)
        for timeout in (0, -1, 30.1):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                validate_probe_options("5", 30, timeout)

    def test_endpoint_port_validation_and_ipv6(self):
        self.assertEqual(get_endpoint("1.2.3.4:8091"), ("1.2.3.4", 8091))
        self.assertEqual(get_endpoint("[2001:db8::1]:8091"), ("2001:db8::1", 8091))
        self.assertIsNone(get_endpoint("1.2.3.4:0"))
        self.assertIsNone(get_endpoint("1.2.3.4:65536"))
        self.assertIsNone(get_endpoint("1.2.3.4:notaport"))
        self.assertIsNone(get_endpoint(""))
        self.assertIsNone(get_endpoint({"ip": "1.2.3.4", "port": "bad"}))

if __name__ == "__main__":
    unittest.main()
