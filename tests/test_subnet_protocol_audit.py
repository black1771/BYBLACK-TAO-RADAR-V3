import unittest

from subnet_protocol_audit import close_subtensor


class TestSubnetProtocolAudit(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
