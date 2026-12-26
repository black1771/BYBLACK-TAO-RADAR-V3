import unittest

import bittensor as bt


class TestBittensorV11Compatibility(unittest.TestCase):
    def test_installs_supported_v11_sdk(self):
        version = tuple(int(part) for part in bt.__version__.split(".")[:2])
        self.assertEqual(version[0], 11, f"Expected Bittensor v11, got {bt.__version__}")

    def test_subtensor_finney_constructor_is_offline_and_exposes_subnet_namespace(self):
        subtensor = bt.Subtensor(network="finney")
        try:
            self.assertEqual(subtensor.network, "finney")
            self.assertTrue(callable(subtensor.subnets.all))
            self.assertTrue(callable(subtensor.subnets.metagraph))
            self.assertTrue(callable(subtensor.subnets.info))
            for method in ("subnet", "subnet_identity", "subnet_hyperparameters", "subnet_state", "services"):
                with self.subTest(method=method):
                    self.assertTrue(callable(getattr(subtensor.subnets, method)))
        finally:
            subtensor.close()


if __name__ == "__main__":
    unittest.main()
