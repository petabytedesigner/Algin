import unittest
from analytics.forexfactory_page_structure_probe import allowed, inspect

class ProbeTests(unittest.TestCase):
    def test_robot_stop(self):
        self.assertFalse(allowed({"http_status":403}, None))
        self.assertFalse(allowed({"http_status":200,"content_type":"text/html"},b"User-agent: *"))
        self.assertFalse(allowed({"http_status":200,"content_type":"text/plain"},b"User-agent: *\nDisallow: /calendar"))
    def test_robot_allow(self):
        self.assertTrue(allowed({"http_status":200,"content_type":"text/plain"},b"User-agent: *\nDisallow: /private"))
    def test_structure_only(self):
        r=inspect(b'<table><tr class="calendar__row" data-event-id="123"><td class="calendar__time">13:30</td></tr></table>')
        self.assertEqual(r["calendar_row_count"],1)
        self.assertEqual(r["calendar_attribute_names"],{"data-event-id":1})
        self.assertNotIn("13:30",str(r))
        self.assertNotIn("123",str(r))

if __name__ == "__main__":
    unittest.main()
