import unittest
from classes.interface_matcher import InterfaceMatcher
class T(unittest.TestCase):
 def test_rules(self):
  [self.assertTrue(InterfaceMatcher.match("port20",x)) for x in ("xe20","ce20","ge20","et20","eth20")]; self.assertFalse(InterfaceMatcher.match("port20","xe21")); self.assertTrue(InterfaceMatcher.match("GE","eth0")); self.assertTrue(InterfaceMatcher.match("GE","mgmt0")); self.assertFalse(InterfaceMatcher.match("port20","GigabitEthernet1/0/20"))
