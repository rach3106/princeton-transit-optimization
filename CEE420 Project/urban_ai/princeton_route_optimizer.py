#!/usr/bin/env python3
"""Reproducible, exploratory road-based Princeton bus-extension optimizer.

Purpose
-------
Find candidate Princeton Loop detours/branches on mapped roads that give the
largest increase in *previously uncovered* residents within 400 meters of a
proposed stop, subject to a new bus travel-distance budget.

Important scope limits
----------------------
- Coverage is a 400 m Euclidean radius, not walking-network distance.
- 2020 Census population is assumed uniformly distributed inside each block.
- OSM road attributes screen candidate links; this does not establish bus
  clearance, bus stops, turnarounds, timetables, or operator permission.
- Each scenario is one loop detour / out-and-back attached to an existing
  Princeton Loop alignment. This is NOT a vehicle routing solution for a
  fleet and does not claim globally optimal alignment.
- Existing service baseline includes the uploaded All_Transit_Stops records.

Usage
-----
python princeton_route_optimizer.py \
    --inputs Princeton_Optimization_Inputs.gpkg \
    --roads Princeton_Roads_For_Optimizer.gpkg \
    --output-dir results
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
from scipy.spatial import cKDTree
from shapely import LineString, Point, STRtree, distance, points, union_all


PROJECT_CRS = "EPSG:26918"  # UTM zone 18N (meters)
WALK_RADIUS_M = 400.0
MIN_EXISTING_STOP_M = 275.0
MIN_NEW_STOP_SPACING_M = 300.0
MAX_NEW_STOPS = 3
SEED_DISTANCE_TO_LOOP_M = 35.0
MIN_TERMINAL_DISTANCE_TO_LOOP_M = 175.0
GRID_SPACING_M = 150.0
SAMPLE_STOPS_EVERY_M = 225.0
MAX_SEARCH_DISTANCE_M = 6_000.0
SCENARIO_BUDGETS_M = (2_000.0, 4_000.0, 6_000.0)

ALLOWED_HIGHWAYS = {
    "residential", "tertiary", "secondary", "primary", "unclassified",
    "living_street", "tertiary_link", "secondary_link", "primary_link",
}
DISALLOWED_ACCESS = {"private", "no", "restricted"}


@dataclass
class ExtensionCandidate:
    endpoint_node: int
    added_bus_travel_m: float
    new_residents: float
    stops: list[Point]
    route: LineString
    connection_start: tuple[float, float]
    connection_end: tuple[float, float]
    endpoint: tuple[float, float]
    candidate_id: int = 0


def require_crs(gdf: gpd.GeoDataFrame, name: str) -> gpd.GeoDataFrame:
    if gdf.crs is None:
        raise ValueError(f"{name}: missing coordinate reference system")
    return gdf.to_crs(PROJECT_CRS)


def road_allowed(row) -> bool:
    if row.highway not in ALLOWED_HIGHWAYS:
        return False
    for attr in ("access", "vehicle", "motor_vehicle", "bus"):
        value = getattr(row, attr, None)
        if value is not None and str(value).lower() in DISALLOWED_ACCESS:
            return False
    return True


def is_oneway(row) -> int:
    """+1 follows digitized direction, -1 reverses, 0 allows both."""
    value = str(getattr(row, "oneway", "") or "").strip().lower()
    if value in ("yes", "true", "1"):
        return 1
    if value in ("-1", "reverse"):
        return -1
    if str(getattr(row, "junction", "") or "").lower() == "roundabout":
        return 1
    return 0


def construct_road_graph(roads: gpd.GeoDataFrame):
    """Connect OSM shared vertices; do NOT node arbitrary overpass crossings."""
    graph = nx.DiGraph()
    node_ids: dict[tuple[float, float], int] = {}
    coordinates: list[tuple[float, float]] = []
    road_counts = Counter()

    def get_id(xy) -> int:
        # Round sub-decimeter coordinate noise, retaining ordinary intersections.
        key = (round(float(xy[0]), 2), round(float(xy[1]), 2))
        if key not in node_ids:
            node_ids[key] = len(coordinates)
            coordinates.append(key)
        return node_ids[key]

    for row in roads.itertuples(index=False):
        if not road_allowed(row) or row.geometry is None or row.geometry.is_empty:
            continue
        road_counts[str(row.highway)] += 1
        direction = is_oneway(row)
        parts = list(row.geometry.geoms) if row.geometry.geom_type == "MultiLineString" else [row.geometry]
        for part in parts:
            coords = list(part.coords)
            for a, b in zip(coords[:-1], coords[1:]):
                u, v = get_id(a), get_id(b)
                if u == v:
                    continue
                length = math.dist(coordinates[u], coordinates[v])
                if length < 0.03:
                    continue
                if direction >= 0:
                    if not graph.has_edge(u, v) or length < graph[u][v]["weight"]:
                        graph.add_edge(u, v, weight=length)
                if direction <= 0:
                    if not graph.has_edge(v, u) or length < graph[v][u]["weight"]:
                        graph.add_edge(v, u, weight=length)

    return graph, np.asarray(coordinates), road_counts


class PopulationCoverage:
    """Fractional uncovered Census-block population, evaluated geometrically."""

    def __init__(self, blocks: gpd.GeoDataFrame, stops: gpd.GeoDataFrame):
        if len(blocks) == 0 or len(stops) == 0:
            raise ValueError("Census blocks and existing stops must both be nonempty")
        self.total_population = float(blocks["TOTAL_POP"].sum())
        self.existing_stop_points = list(stops.geometry)
        existing_buffer = union_all([Point(p).buffer(WALK_RADIUS_M, quad_segs=12) for p in stops.geometry])
        self.existing_coverage_polygon = existing_buffer
        self.uncovered_geometries = []
        density_weights = []
        for row in blocks.itertuples(index=False):
            pop = float(getattr(row, "TOTAL_POP", 0) or 0)
            geom = row.geometry
            # Use geometry-derived area: Census ALAND20 is meters squared but
            # may differ from the selected, clipped block geometry area.
            if pop <= 0 or geom is None or geom.is_empty or geom.area < 0.01:
                continue
            outside = geom.difference(existing_buffer)
            if outside.is_empty or outside.area < 0.01:
                continue
            self.uncovered_geometries.append(outside)
            density_weights.append(pop / geom.area)

        self.uncovered_density_weights = np.array(density_weights)
        self.tree = STRtree(self.uncovered_geometries)
        self.baseline_uncovered = float(sum(
            piece.area * density
            for piece, density in zip(self.uncovered_geometries, density_weights)
        ))

    def gain(self, proposed_stop_union) -> float:
        if proposed_stop_union is None or proposed_stop_union.is_empty:
            return 0.0
        idx = self.tree.query(proposed_stop_union)
        return float(sum(
            self.uncovered_density_weights[i] * self.uncovered_geometries[i].intersection(proposed_stop_union).area
            for i in idx
        ))


def terminal_nodes(graph, coords: np.ndarray, loop_line, stop_tree, max_distance):
    """Sample accessible road vertices without privileging census block sizes."""
    near_route = np.asarray(distance(points(coords), loop_line), dtype=float)
    seeds = [int(i) for i in np.flatnonzero(near_route <= SEED_DISTANCE_TO_LOOP_M)
             if graph.in_degree(int(i)) and graph.out_degree(int(i))]
    if not seeds:
        raise RuntimeError("No road vertices were close to Princeton Loop routes; check CRSs / road data")

    # A directed shortest path out and back; the two connections may be at
    # different points along the existing Loop. This is a route detour screen.
    out_length, out_path = nx.multi_source_dijkstra(graph, seeds, cutoff=max_distance, weight="weight")
    in_length, in_path = nx.multi_source_dijkstra(graph.reverse(copy=False), seeds,
                                                 cutoff=max_distance, weight="weight")
    cells: dict[tuple[int, int], tuple[int, float]] = {}
    for node, outward in out_length.items():
        inward = in_length.get(node)
        if inward is None or outward + inward > max_distance:
            continue
        if near_route[node] < MIN_TERMINAL_DISTANCE_TO_LOOP_M:
            continue
        if stop_tree.query(coords[node])[0] < MIN_EXISTING_STOP_M:
            continue
        grid_cell = (int(coords[node, 0] // GRID_SPACING_M),
                     int(coords[node, 1] // GRID_SPACING_M))
        # Best representative within each coarse cell by cheapest road detour.
        cost = outward + inward
        if grid_cell not in cells or cost < cells[grid_cell][1]:
            cells[grid_cell] = (node, cost)

    candidates = sorted((node for node, _ in cells.values()), key=lambda i: out_length[i] + in_length[i])
    return seeds, candidates, out_length, out_path, in_length, in_path


def route_for_terminal(node: int, coords, outbound_paths, inbound_reversed_paths):
    path_to = outbound_paths[node]
    path_home = list(reversed(inbound_reversed_paths[node]))
    combined = path_to + path_home[1:]
    if len(combined) < 2:
        return None
    return LineString(coords[combined]), tuple(coords[path_to[0]]), tuple(coords[path_home[-1]])


def eligible_stop_options(route: LineString, existing_tree, loop_line):
    # Sampling path length may revisit the same road on a return leg;
    # deduplicate these locations before evaluating 400m population gains.
    samples = np.arange(0, route.length, SAMPLE_STOPS_EVERY_M, dtype=float)
    samples = np.append(samples, route.length)
    seen = set()
    options: list[Point] = []
    for location in samples:
        p = route.interpolate(float(location))
        if existing_tree.query([p.x, p.y])[0] < MIN_EXISTING_STOP_M:
            continue
        if p.distance(loop_line) < MIN_TERMINAL_DISTANCE_TO_LOOP_M * 0.75:
            continue
        cell = (round(p.x / 75), round(p.y / 75))
        if cell in seen:
            continue
        seen.add(cell)
        options.append(p)
    return options


def best_stops_on_path(options: list[Point], coverage: PopulationCoverage):
    """Greedy marginal gain with a union of coverage buffers (no double count)."""
    if not options:
        return [], 0.0
    chosen: list[Point] = []
    buffers = [p.buffer(WALK_RADIUS_M, quad_segs=12) for p in options]
    existing_union = None
    last_gain = 0.0
    for _ in range(MAX_NEW_STOPS):
        best_index, best_gain = -1, last_gain
        for idx, point in enumerate(options):
            if point in chosen or any(point.distance(old) < MIN_NEW_STOP_SPACING_M for old in chosen):
                continue
            cover = buffers[idx] if existing_union is None else existing_union.union(buffers[idx])
            gain = coverage.gain(cover)
            if gain > best_gain + 0.01:
                best_gain, best_index = gain, idx
        if best_index == -1:
            break
        chosen.append(options[best_index])
        existing_union = buffers[best_index] if existing_union is None else existing_union.union(buffers[best_index])
        last_gain = best_gain
    return chosen, last_gain


def build_scenarios(roads, stops, blocks, loop, max_terminals: int = 400):
    graph, coord, road_counts = construct_road_graph(roads)
    if graph.number_of_edges() == 0:
        raise RuntimeError("Road filtering left no usable segments")
    loop_line = union_all(loop.geometry)
    coverage = PopulationCoverage(blocks, stops)
    tree = cKDTree(np.array([(p.x, p.y) for p in stops.geometry]))

    seeds, terminal_candidates, out_dist, out_paths, in_dist, in_paths = terminal_nodes(
        graph, coord, loop_line, tree, MAX_SEARCH_DISTANCE_M
    )
    print(f"Road graph: {graph.number_of_nodes()} nodes, {graph.number_of_edges()} directed links")
    print(f"Road-class counts: {dict(road_counts)}")
    print(f"Loop-connection vertices: {len(seeds)}, reachable terminal grid cells: {len(terminal_candidates)}")
    print(f"Baseline outside 400m: ~{coverage.baseline_uncovered:,.0f} residents")

    # Endpoint population is a screen only. Final route scoring includes all
    # stops chosen anywhere along the route, evaluated by unioned buffers.
    coarse = []
    for node in terminal_candidates:
        near_terminal = Point(coord[node]).buffer(WALK_RADIUS_M, quad_segs=12)
        potential = coverage.gain(near_terminal)
        if potential > 2.0:
            coarse.append((node, potential))
    coarse.sort(key=lambda pair: pair[1], reverse=True)

    # Diversify the initial screen: high endpoint gains are important, but a
    # lower endpoint may lie along a route crossing another populated area.
    best_endpoint_ids = [node for node, _ in coarse[:max_terminals]]
    cheapest_ids = [node for node, _ in sorted(coarse, key=lambda pair: out_dist[pair[0]] + in_dist[pair[0]])[:150]]
    tested = list(dict.fromkeys(best_endpoint_ids + cheapest_ids))
    print(f"Testing {len(tested)} plausible terminal nodes")

    scored: list[ExtensionCandidate] = []
    for index, node in enumerate(tested, start=1):
        full = route_for_terminal(node, coord, out_paths, in_paths)
        if full is None:
            continue
        route, start, end = full
        options = eligible_stop_options(route, tree, loop_line)
        stops_added, gain = best_stops_on_path(options, coverage)
        if gain < 1.0 or not stops_added:
            continue
        scored.append(ExtensionCandidate(
            endpoint_node=node,
            added_bus_travel_m=out_dist[node] + in_dist[node],
            new_residents=gain,
            stops=stops_added,
            route=route,
            connection_start=start,
            connection_end=end,
            endpoint=tuple(coord[node]),
            candidate_id=len(scored) + 1,
        ))
        if index % 100 == 0:
            print(f"Evaluated {index}/{len(tested)} terminal nodes")

    scored.sort(key=lambda c: (-c.new_residents, c.added_bus_travel_m))
    picks = {}
    for budget in SCENARIO_BUDGETS_M:
        options = [s for s in scored if s.added_bus_travel_m <= budget]
        picks[int(budget)] = options[:5]
    return coverage, graph, coord, road_counts, scored, picks


def write_outputs(output_dir, coverage, graph, coord, roads, road_counts, candidates, picks):
    output_dir.mkdir(parents=True, exist_ok=True)
    main_rows, stop_rows, candidate_rows = [], [], []
    for budget, selected in picks.items():
        for rank, candidate in enumerate(selected, 1):
            name = f"{budget // 1000}km_option_{rank}"
            main_rows.append({
                "scenario": name,
                "budget_m": budget,
                "rank": rank,
                "candidate_id": candidate.candidate_id,
                "added_travel_m": round(candidate.added_bus_travel_m, 1),
                "n_new_stops": len(candidate.stops),
                "new_residents": round(candidate.new_residents, 1),
                "uncovered_after": round(coverage.baseline_uncovered - candidate.new_residents, 1),
                "pct_princeton_new": round(100 * candidate.new_residents / coverage.total_population, 2),
                "connection_x": candidate.connection_start[0],
                "connection_y": candidate.connection_start[1],
                "endpoint_x": candidate.endpoint[0],
                "endpoint_y": candidate.endpoint[1],
                "geometry": candidate.route,
            })
            for stop_number, stop in enumerate(candidate.stops, 1):
                stop_rows.append({
                    "scenario": name,
                    "budget_m": budget,
                    "option_rank": rank,
                    "stop_number": stop_number,
                    "new_residents_on_route": round(candidate.new_residents, 1),
                    "geometry": stop,
                })

    for cand in candidates:
        candidate_rows.append({
            "candidate_id": cand.candidate_id,
            "added_travel_m": round(cand.added_bus_travel_m, 1),
            "new_residents": round(cand.new_residents, 1),
            "n_new_stops": len(cand.stops),
            "gain_per_added_km": round(1000 * cand.new_residents / cand.added_bus_travel_m, 2),
            "endpoint_e": round(cand.endpoint[0], 1),
            "endpoint_n": round(cand.endpoint[1], 1),
        })

    if not main_rows:
        raise RuntimeError("No valid route-extension scenarios found; investigate road graph connectivity")
    gpkg = output_dir / "Princeton_Route_Extension_Options.gpkg"
    gpd.GeoDataFrame(main_rows, geometry="geometry", crs=PROJECT_CRS).to_file(
        gpkg, layer="Proposed_Route_Detours", driver="GPKG"
    )
    gpd.GeoDataFrame(stop_rows, geometry="geometry", crs=PROJECT_CRS).to_file(
        gpkg, layer="Proposed_New_Stops", driver="GPKG", mode="a"
    )

    with (output_dir / "ranked_road_candidates.csv").open("w", newline="", encoding="utf8") as stream:
        w = csv.DictWriter(stream, fieldnames=list(candidate_rows[0]))
        w.writeheader()
        w.writerows(candidate_rows)

    summary = {
        "purpose": "Illustrative single road-following Princeton Loop detours/branches",
        "inputs": {"princeton_population_2020": coverage.total_population,
                   "road_rows": len(roads), "road_types_used": dict(road_counts)},
        "baseline": {"estimated_unserved_residents_400m": round(coverage.baseline_uncovered, 2),
                     "estimated_unserved_percent_400m": round(100 * coverage.baseline_uncovered / coverage.total_population, 2)},
        "model": {"crs": PROJECT_CRS, "coverage_radius_m": WALK_RADIUS_M,
                  "candidate_road_graph_nodes": graph.number_of_nodes(),
                  "candidate_route_shortlisted": len(candidates),
                  "max_new_stops_per_route": MAX_NEW_STOPS,
                  "budgets_m": SCENARIO_BUDGETS_M,
                  "route_cost": "outbound plus shortest return road path; not added timetable minutes",
                  "population_method": "2020 block population allocated uniformly across its mapped polygon area"},
        "best_by_budget": {
            str(b): ({"estimated_new_residents": round(c[0].new_residents, 2),
                      "added_bus_travel_m": round(c[0].added_bus_travel_m, 2),
                      "new_stops": len(c[0].stops),
                      "scenario_layer_name": f"{b // 1000}km_option_1"} if c else None)
            for b, c in picks.items()
        },
        "limitations": [
            "Preliminary candidate screening, not guaranteed optimal or implementation-ready.",
            "OSM road access/width/turning may be incomplete; streets require bus feasibility review.",
            "The clipped road network omits boundary-crossing roads, possibly distorting paths.",
            "Existing routes and stops may include duplicates or services with limited hours.",
            "400 m is straight-line proximity, not walkable distance.",
            "Census population is approximated uniformly in each 2020 block.",
            "Each result is a separate single detour candidate, not a combined 3-detour solution.",
        ],
    }
    (output_dir / "optimization_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--roads", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    parser.add_argument("--max-terminals", type=int, default=400)
    args = parser.parse_args()

    roads = require_crs(gpd.read_file(args.roads, layer="clipped"), "road network")
    blocks = require_crs(gpd.read_file(args.inputs, layer="Census_blk_realloc"), "Census blocks")
    stops = require_crs(gpd.read_file(args.inputs, layer="All_Transit_Stops"), "existing stops")
    loop = require_crs(gpd.read_file(args.inputs, layer="Princeton Loop Routes"), "Princeton Loop")

    coverage, graph, coord, counts, candidates, picks = build_scenarios(
        roads, stops, blocks, loop, max_terminals=args.max_terminals
    )
    summary = write_outputs(args.output_dir, coverage, graph, coord, roads, counts, candidates, picks)
    print("Best route candidates by detour-distance budget:")
    for budget, best in summary["best_by_budget"].items():
        print(f"  {int(budget) / 1000:.0f} km: {best}")
    print(f"Results written to {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
