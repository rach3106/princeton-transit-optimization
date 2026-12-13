"""Small synthetic checks for geometry, routing and access restrictions."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import geopandas as gpd
from shapely import LineString, Point, box

from princeton_route_optimizer import PopulationCoverage, construct_road_graph


class OptimizerTests(unittest.TestCase):
    def test_identical_stop_buffers_do_not_double_count(self):
        blocks = gpd.GeoDataFrame({"TOTAL_POP": [100]}, geometry=[box(0, 0, 1000, 1000)], crs=26918)
        stops = gpd.GeoDataFrame(geometry=[Point(-5000, 0)], crs=26918)
        coverage = PopulationCoverage(blocks, stops)
        circle = Point(500, 500).buffer(400)
        gain = coverage.gain(circle)
        self.assertAlmostEqual(coverage.baseline_uncovered, 100, places=5)
        self.assertLessEqual(gain, 100)
        self.assertAlmostEqual(gain, coverage.gain(circle.union(circle)), places=5)

    def test_oneway_and_footpaths(self):
        roads = gpd.GeoDataFrame({
            "highway": ["residential", "footway"],
            "oneway": ["yes", None],
        }, geometry=[LineString([(0, 0), (100, 0)]), LineString([(100, 0), (100, 100)])], crs=26918)
        graph, coordinates, counted = construct_road_graph(roads)
        self.assertEqual(len(coordinates), 2)
        self.assertEqual(graph.number_of_edges(), 1)
        self.assertEqual(counted["residential"], 1)
        self.assertEqual(counted["footway"], 0)


if __name__ == "__main__":
    unittest.main()
