"""Regression checks for full Loop Local service-preserving detours."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from loop_local_rejoin_optimizer import (
    PUBLISHED_CALLS, locate_ordered_calls, overlap_fraction, timetable,
)


class RejoinChecks(unittest.TestCase):
    def test_no_backtracking_on_distinct_paths(self):
        coords = [(0, 0), (1, 0), (1, 1), (2, 1), (2, 0)]
        self.assertEqual(overlap_fraction([0, 1, 2], [2, 3, 4], coords), 0)
        self.assertGreater(overlap_fraction([0, 1, 2], [2, 1, 4], coords), 0)

    def test_published_schedule_has_two_shopping_center_calls(self):
        self.assertEqual(len(PUBLISHED_CALLS), 24)
        self.assertEqual(sum(x[0] == 'Princeton Shopping Center' for x in PUBLISHED_CALLS), 2)
        self.assertEqual(PUBLISHED_CALLS[0][2], '07:30')
        self.assertEqual(PUBLISHED_CALLS[-1][2], '08:52')


if __name__ == '__main__':
    unittest.main()
