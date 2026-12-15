import unittest
from classes.vendors import driver_classes, get_driver


class VendorRegistryTests(unittest.TestCase):
    def test_auto_discovery(self):
        names = {cls.vendor_id for cls in driver_classes()}
        self.assertTrue({"b4com", "b4tech", "cisco", "huawei"}.issubset(names))
        self.assertEqual(get_driver("B4COM").display_name, "B4COM")


if __name__ == "__main__":
    unittest.main()
