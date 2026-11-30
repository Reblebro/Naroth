import unittest
from unittest.mock import patch
import native_reason81 as r
import native_chat_adapter as adapter
class Route(unittest.TestCase):
    def test_parser(self):
        self.assertEqual(r.parse("Start 5. Add -2. Multiply by 4. Trace:"),(5,[("op",0,-2),("op",2,4)]))
        self.assertEqual(r.parse("Start 2. If value > 4, add 1; else subtract 7."),(2,[("if",4,1,7)]))
        self.assertIsNone(r.parse("What is Python?"))
        with self.assertRaises(ValueError):r.parse("Start 1. Divide by 0.")
        with self.assertRaises(ValueError):r.parse("Start 1. "+"Add 1. "*33)
    def test_unconfigured(self):
        with patch.object(r,"config",return_value=None):
            self.assertEqual(adapter.reply("Start 1. Add 2.")["status"],"unavailable")
    def test_no_fallback(self):
        with patch.object(r,"config",return_value=("fake","0"*64)),patch.object(r,"load_verified",side_effect=ValueError):
            x=adapter.reply("Start 1. Add 2.")
            self.assertEqual(x["status"],"abstained");self.assertFalse(x["verified"])
    def test_code_route(self):
        self.assertEqual(adapter.reply("count odd values in numbers")["method"],"symbolic65")


    def test_corrupt_serialization_abstains(self):
        import pickle
        with patch.object(r,"config",return_value=("fake","0"*64)),patch.object(r,"load_verified",side_effect=pickle.UnpicklingError("invalid checkpoint")):
            self.assertEqual(adapter.reply("Start 1. Add 2.")["status"],"abstained")

    def test_invalid_unicode(self):
        self.assertEqual(adapter.reply("\ud800")["status"],"invalid")
if __name__=="__main__":unittest.main()
