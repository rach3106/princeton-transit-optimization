"""Small independent checks for combined stop/through-street scenarios."""

import sys
import unittest
from pathlib import Path

from shapely import LineString, Point

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from loop_local_portfolio_optimizer import (  # noqa: E402
    PotentialStop, all_options_for_group, full_service_shape, incremental_greedy,
)
from loop_local_rejoin_optimizer import Rejoin  # noqa: E402


class DummyCoverage:
    @staticmethod
    def gain(geom):
        return float(geom.area)


class PortfolioChecks(unittest.TestCase):
    def test_overlapping_new_stop_buffers_not_counted_twice(self):
        one=Point(0,0)
        two=Point(400,0)
        st=[PotentialStop(p,'current',i*400.0,0,p.buffer(400))
            for i,p in enumerate((one,two))]
        found=incremental_greedy(st,DummyCoverage())
        self.assertEqual(len(found),2)
        self.assertLess(found[1][1],one.buffer(400).area + two.buffer(400).area)

    def test_rejoin_without_any_new_street_stop_is_rejected(self):
        c=Rejoin(start=1,end=2,terminal=3,interval=0,
                 route=LineString([(3,0),(5,-2),(7,0)]),
                 added_travel_m=7,replaced_route_m=4,net_additional_m=3,
                 new_people=20,stops=[],reverse_overlap_fraction=0,id=12)
        point=Point(1,0)
        old=[PotentialStop(point,'current',1.0,0,point.buffer(400))]
        out=all_options_for_group((c,),old,{12:[]},{1:3,2:7},DummyCoverage())
        self.assertEqual(out,[])

    def test_combined_route_retains_start_and_end(self):
        original=LineString([(0,0),(10,0),(10,10),(0,0)])
        c=Rejoin(start=1,end=2,terminal=3,interval=0,
                 route=LineString([(3,0),(5,-2),(7,0)]),
                 added_travel_m=6,replaced_route_m=4,net_additional_m=2,
                 new_people=20,stops=[],reverse_overlap_fraction=0,id=1)
        new=full_service_shape(original,(c,),{1:3,2:7})
        self.assertEqual(new.coords[0],original.coords[0])
        self.assertEqual(new.coords[-1],original.coords[-1])
        self.assertGreater(new.length,original.length)


if __name__=='__main__':
    unittest.main()
