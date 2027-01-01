"""Regression tests for router ubus capability handling."""
import unittest

from router_app import _classify_ubus_method_error


class UbusCapabilityRegressionTests(unittest.TestCase):
    def test_missing_firmware_object_is_cached_as_unsupported(self):
        self.assertEqual(_classify_ubus_method_error(
            {"code": -32000, "message": "Object not found"}), "unsupported")

    def test_missing_method_is_cached_as_unsupported(self):
        self.assertEqual(_classify_ubus_method_error(
            {"code": -32601, "message": "Method not found"}), "unsupported")

    def test_access_denied_is_cached_as_unavailable_not_retried(self):
        self.assertEqual(_classify_ubus_method_error(
            {"code": -32002, "message": "Access denied"}), "denied")

    def test_unrelated_router_error_remains_an_error(self):
        self.assertIsNone(_classify_ubus_method_error(
            {"code": -32099, "message": "Internal error"}))

    def test_non_object_error_is_ignored(self):
        self.assertIsNone(_classify_ubus_method_error("unexpected"))


if __name__ == "__main__":
    unittest.main()
