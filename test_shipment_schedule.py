import unittest
from shipment_schedule import dispatch_date


class DispatchDateTests(unittest.TestCase):
    def test_weekend_is_next_monday(self):
        self.assertEqual(dispatch_date('2026-11-28'),'2026-11-30')
        self.assertEqual(dispatch_date('2026-11-29'),'2026-11-30')

    def test_weekdays_are_calendar_day_plus_one(self):
        self.assertEqual(dispatch_date('2026-04-10'),'2026-04-11')
        self.assertEqual(dispatch_date('2026-04-15'),'2026-04-16')

    def test_year_boundary(self):
        self.assertEqual(dispatch_date('2026-12-31'),'2027-01-01')


if __name__=='__main__':
    unittest.main()
