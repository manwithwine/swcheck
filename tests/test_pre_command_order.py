import unittest
from classes.vendors.huawei import HuaweiDriver
from classes.vendors.cisco import CiscoDriver
from classes.vendors.b4com import B4COMDriver
from classes.vendors.b4tech import B4TECHDriver

class FakeDevice:
    ip='1.1.1.1'
    def __init__(self): self.calls=[]
    def send_command(self, cmd):
        self.calls.append(cmd)
        outputs = {
            'display sysname':'huawei01', 'display lldp neighbor brief':'', 'display interface transceiver brief':'',
            'show hostname':'cisco01', 'show lldp neighbors':'', 'sh int transceiver det | exclude present':'',
            'show lldp neighbors detail':'', 'sh int transceiver':'', 'sh int brief | i xe|ce':'',
            'show run | i hostname':'hostname b4tech01', 'show lldp neigh br':'', 'sh transceiver detail':'', 'show int status':'',
        }
        return outputs.get(cmd,'')

class PreCommandOrderTests(unittest.TestCase):
    def test_pre_commands_are_first_collection_command(self):
        cases = [
            (HuaweiDriver(), 'screen-length 0 temporary'),
            (CiscoDriver(), 'terminal length 0'),
            (B4COMDriver(), 'terminal length 0'),
            (B4TECHDriver(), 'terminal length 0'),
        ]
        for driver, expected in cases:
            with self.subTest(driver=driver.vendor_id):
                d=FakeDevice()
                driver.collect(d)
                self.assertEqual(d.calls[0], expected)

if __name__ == '__main__': unittest.main()
