#!/usr/bin/env python3
"""Illustrative Loop Local *rejoining* detours, preserving current stop calls.

This is an exploratory GIS route screen, NOT a bus-service engineering approval.
It restricts each proposed detour's two attachments to the same gap between
consecutive, published Loop Local stop calls. Thus the full revised path retains
every current stop, including both Princeton Shopping Center visits.

Travel times, bus clearance, curb eligibility and intersections require field
validation. The example timetable uses a published Dec-2025 municipal schedule,
an assumed driving speed and added-stop dwell, not actual transit running times.

Example:
python loop_local_rejoin_optimizer.py --inputs ../upload/Princeton_Optimization_Inputs.gpkg \
   --roads ../upload/Princeton_Roads_For_Optimizer.gpkg --output-dir rejoin_results
"""

import argparse
import bisect
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
from scipy.spatial import cKDTree
from shapely import LineString, Point, distance, points
from shapely.ops import substring

from princeton_route_optimizer import (
    WALK_RADIUS_M, MAX_NEW_STOPS, PROJECT_CRS, construct_road_graph,
    eligible_stop_options, best_stops_on_path, PopulationCoverage, require_crs,
    terminal_nodes,
)


# Official municipal schedule starting Dec 1 2025, sample circuit 7:30–8:52.
# https://www.princetonnj.gov/DocumentCenter/View/22419/UPDATED-MUNI-Schedule---Starting-12-01-2025
# These are scheduled stop calls, not a list of unique physical stop features.
# Both Princeton Shopping Center calls and both municipal-building calls matter.
PUBLISHED_CALLS = [
    ("Elm Court", "Elm Court", "07:30"),
    ("Harriet Bryan House", "Harriet Bryan House", "07:32"),
    ("Princeton Senior Resource Center", "Princeton Senior Resource Ctr.", "07:37"),
    ("Nassau St at Palmer Square", "Nassau St at Palmer Square (EB)", "07:40"),
    ("Firestone Library", "Firestone Library on Nassau St.", "07:41"),
    ("US Post Office", "US Post Office", "07:43"),
    ("N Harrison St at Spruce Circle", "North Harrison St at Spruce Circle", "07:45"),
    ("Witherspoon St at Green St", "Witherspoon St at Green St.", "07:49"),
    ("Avalon Princeton", "Avalon Princeton", "07:50"),
    ("Princeton Municipal Building", "Princeton Municipal Bldg", "07:51"),
    ("Princeton Shopping Center", "Princeton Shopping Center", "08:04"),
    ("Thanet Circle", "Thanet Circle", "08:08"),
    ("Thanet Senior Living", "Thanet Senior Living", "08:09"),
    ("Princeton Community Village", "Princeton Community Village", "08:14"),
    ("Center for Modern Aging", "Center for Modern Aging Princeton", "08:17"),
    ("Grigg's Farm", "Grigg's Farm", "08:23"),
    ("Residences at Herrontown", "Residences at Herrontown Rd.", "08:26"),
    ("Redding Circle", "Redding Circle", "08:33"),
    ("Princeton Shopping Center", "Princeton Shopping Center", "08:39"),
    ("Princeton Municipal Building", "Princeton Municipal Bldg", "08:44"),
    ("Pannell Learning Center", "Pannell Learning Center (Clay St)", "08:45"),
    ("Witherspoon and Green St (West)", "Witherspoon and Green St (West)", "08:46"),
    ("YMCA Princeton", "YMCA Princeton", "08:48"),
    ("Elm Court", "Elm Court", "08:52"),
]

# Illustrative values only. Delays are not guaranteed by bus operations data.
ASSUMED_DRIVE_M_PER_MIN = 300.0  # 18 km/h
ASSUMED_STOP_DWELL_MIN = 0.5
MAX_DETOUR_TRAVEL_M = 6000.0
MIN_ATTACH_ROUTE_SEPARATION_M = 130.0
MIN_OFF_ROUTE_M = 170.0
MIN_NEW_STOP_SPACING_M = 300.0
# Any repeated undirected road link implies the vehicle must reverse its
# travel direction on that link, potentially a mid-street turnaround.
# This second model tests *through* loops, so reject all such overlaps.
MAX_RETURN_TRACE_RATIO = 0.0


@dataclass
class ScheduledCall:
    name: str
    minute: float
    along: float


@dataclass
class Rejoin:
    start: int
    end: int
    terminal: int
    interval: int
    route: LineString
    added_travel_m: float
    replaced_route_m: float
    net_additional_m: float
    new_people: float
    stops: list[Point]
    reverse_overlap_fraction: float
    id: int = 0


def minutes(value: str) -> int:
    h, m = map(int, value.split(":"))
    return h * 60 + m


def time_label(value: float) -> str:
    minute = int(round(value))
    return f"{minute // 60 % 24:02d}:{minute % 60:02d}"


def locate_ordered_calls(local: LineString, stops: gpd.GeoDataFrame) -> list[ScheduledCall]:
    """Find successive occurrences on ordered route shape, including duplicates.

    A repeated stop may have multiple close approaches; choose the nearest
    feasible occurrence *after* the previous stop, not shapely.project(first).
    """
    lookup = {r.stop_name: r.geometry for r in stops.itertuples(index=False)}
    coords = list(local.coords)
    pieces = []
    acc = 0.0
    for a, b in zip(coords[:-1], coords[1:]):
        edge = LineString([a, b])
        pieces.append((acc, edge))
        acc += edge.length
    results = []
    previous = -1.0
    for label, lookup_name, original in PUBLISHED_CALLS:
        if lookup_name not in lookup:
            raise ValueError(f"Cannot match official stop {label!r} to GTFS {lookup_name!r}")
        p = lookup[lookup_name]
        candidates = []
        for origin, edge in pieces:
            if origin + edge.length < previous + 10:
                continue
            d = edge.distance(p)
            if d < 45:
                along = origin + edge.project(p)
                if along > previous + 10:
                    candidates.append((along, d))
        # Prefer the first distinct pass near the stop, then best aligned.
        if not candidates:
            raise ValueError(f"Could not locate official stop {label!r} along ordered Local shape")
        earliest_along = min(v for v, _ in candidates)
        close_pass = [(a, d) for a, d in candidates if a - earliest_along < 120]
        along, error = min(close_pass, key=lambda x: x[1])
        if error > 30:
            raise ValueError(f"Stop {label} shape-offset too large: {error:.1f} m")
        results.append(ScheduledCall(label, minutes(original), along))
        previous = along
    if len(results) != len(PUBLISHED_CALLS):
        raise ValueError("Schedule stop mapping incomplete")
    return results


def overlap_fraction(path_to: list[int], path_back: list[int], coords) -> float:
    """Reject a purported A->B connection that actually retraces the A->tip branch."""
    outward = {tuple(sorted((a, b))) for a, b in zip(path_to[:-1], path_to[1:])}
    back = list(zip(path_back[:-1], path_back[1:]))
    if not back:
        return 1.0
    total = sum(math.dist(coords[a], coords[b]) for a, b in back)
    traced = sum(math.dist(coords[a], coords[b]) for a, b in back
                 if tuple(sorted((a, b))) in outward)
    return traced / max(total, 0.1)


def scan_rejoins(graph, coords, local, existing_stops, population,
                 schedule, max_terminals: int):
    stop_tree = cKDTree(np.array([(p.x, p.y) for p in existing_stops.geometry]))
    local_seeds, terminals, out_d, out_p, _, _ = terminal_nodes(
        graph, coords, local, stop_tree, MAX_DETOUR_TRAVEL_M
    )
    local_seeds = [s for s in local_seeds if distance(Point(coords[s]), local) < 25]
    measures = {s: local.project(Point(coords[s])) for s in local_seeds}
    positions = [s.along for s in schedule]
    segment = {}
    for node, v in measures.items():
        i = bisect.bisect_right(positions, v) - 1
        if i < 0 or i >= len(schedule) - 1:
            continue
        if (v - positions[i]) >= 20 and (positions[i + 1] - v) >= 20:
            segment[node] = i

    seeded = set(segment)
    # A multi-source route may choose a seed that overlaps a scheduled stop.
    # Those are rejected rather than bypassing an existing stop call.
    ranked = []
    for terminal in terminals:
        if terminal not in out_p:
            continue
        a = out_p[terminal][0]
        if a not in seeded or out_d[terminal] > MAX_DETOUR_TRAVEL_M * 0.8:
            continue
        source_i = segment[a]
        if len(graph[a]) < 1 or (graph.in_degree(terminal) < 1 or graph.out_degree(terminal) < 1):
            continue
        rough = population.gain(Point(coords[terminal]).buffer(WALK_RADIUS_M))
        if rough < 3:
            continue
        ranked.append((rough, terminal))
    ranked.sort(reverse=True)
    if max_terminals:
        ranked = ranked[:max_terminals]
    print(f"Rejoin trial: {len(local_seeds)} Local alignment nodes; "
          f"{len(ranked)} endpoint candidates with valid start segments")

    viable = []
    for index, (_, terminal) in enumerate(ranked):
        a = out_p[terminal][0]
        start_i = segment[a]
        starting_measure = measures[a]
        # Rejoining must occur before the very next official stop, so we
        # never cut a named legacy stop out of its published order.
        exits = [b for b in local_seeds if segment.get(b) == start_i
                 and measures[b] - starting_measure >= MIN_ATTACH_ROUTE_SEPARATION_M
                 and measures[b] - starting_measure < 1800]
        if not exits:
            continue
        reachable_d, reachable_p = nx.single_source_dijkstra(
            graph, terminal, cutoff=MAX_DETOUR_TRAVEL_M - out_d[terminal], weight="weight")
        plausible = sorted((out_d[terminal] + reachable_d[b], b)
                           for b in exits if b in reachable_d)
        options_here = []
        for travel, b in plausible[:55]:
            if travel > MAX_DETOUR_TRAVEL_M:
                continue
            to = out_p[terminal]
            back = reachable_p[b]
            frac = overlap_fraction(to, back, coords)
            if frac > MAX_RETURN_TRACE_RATIO:
                continue
            via = to + back[1:]
            route = LineString(coords[via])
            stops = eligible_stop_options(route, stop_tree, local)
            selected, gain = best_stops_on_path(stops, population)
            if not selected or gain < 1:
                continue
            replaced = measures[b] - starting_measure
            net = route.length - replaced
            if net < -150:
                continue
            options_here.append(Rejoin(
                a, b, terminal, start_i, route, travel, replaced, net, gain,
                selected, frac
            ))
        # Retain a small set of alternatives from each terminal, not the
        # first point merely because its return path is shortest.
        viable.extend(sorted(options_here, key=lambda s: -s.new_people)[:3])
        if (index + 1) % 100 == 0:
            print(f"  inspected {index + 1}/{len(ranked)} terminals, "
                  f"{len(viable)} viable two-attachment routes")
    viable.sort(key=lambda s: (-s.new_people, s.net_additional_m))
    for i, v in enumerate(viable, 1):
        v.id = i
    return viable, measures


def full_modified_shape(local: LineString, c: Rejoin, measures) -> LineString:
    """Join original shape prefix -> drivable connector -> original suffix.

    A short (<25m) snapping spur connects OSM road centerline to imported GTFS
    shape. Its traffic feasibility must still be checked in QGIS.
    """
    before = substring(local, 0, measures[c.start])
    after = substring(local, measures[c.end], local.length)
    a = list(before.coords)
    b = list(c.route.coords)
    d = list(after.coords)
    return LineString(a + b + d)


def nearest_road_label(p: Point, roads: gpd.GeoDataFrame) -> str:
    named = roads[roads.name.notna() & (roads.name.astype(str).str.strip() != "")]
    if named.empty:
        return "location pending field verification"
    distances = named.geometry.distance(p)
    idx = distances.idxmin()
    return str(named.at[idx, "name"])


def timetable(c: Rejoin, schedule, measures, roads):
    stops = sorted(c.stops, key=lambda p: c.route.project(p))
    delta = c.net_additional_m / ASSUMED_DRIVE_M_PER_MIN + len(stops) * ASSUMED_STOP_DWELL_MIN
    interval = c.interval
    prior = schedule[interval]
    next_stop = schedule[interval + 1]
    current_old_segment_speed = max(1e-9, (next_stop.along - prior.along) /
                                    (next_stop.minute - prior.minute))
    departure_attach = prior.minute + ((measures[c.start] - prior.along) /
                                       current_old_segment_speed)
    rows = []
    for i, old in enumerate(schedule):
        rows.append({
            "position": old.along,
            "stop_name": old.name,
            "status": "Existing",
            "published_time": time_label(old.minute),
            "illustrative_time": time_label(old.minute + (delta if i > interval else 0)),
            "minutes_after_published": round(delta if i > interval else 0, 1),
            "basis": "Published Dec-2025 Loop Local sample circuit, shifted after detour",
        })
    for k, new in enumerate(stops):
        at = c.route.project(new)
        arrival = departure_attach + at / ASSUMED_DRIVE_M_PER_MIN + k * ASSUMED_STOP_DWELL_MIN
        rows.append({
            "position": prior.along + 0.00001 + (k + 1) * 0.00001,
            "stop_name": f"Proposed Stop {k+1} — {nearest_road_label(new, roads)}",
            "status": "NEW (unverified curb site)",
            "published_time": "—",
            "illustrative_time": time_label(arrival),
            "minutes_after_published": None,
            "basis": "Assumed 18 km/h travel and 30s per added-stop dwell",
        })
    rows.sort(key=lambda r: r["position"])
    for row in rows:
        row.pop("position")
    return rows, delta


def save_result(output_dir, original, viable, measures, schedule, roads, population):
    output_dir.mkdir(parents=True, exist_ok=True)
    rows, stops, connection_rows, full_rows, ranked = [], [], [], [], []
    best = {}
    for budget in (2000, 4000, 6000):
        subset = [v for v in viable if v.added_travel_m <= budget]
        for rank, v in enumerate(subset[:5], 1):
            label = f"{budget//1000}km_rejoin_{rank}"
            full = full_modified_shape(original, v, measures)
            info = {
                "scenario": label, "rank": rank, "budget_m": budget,
                "new_residents_est": round(v.new_people, 1),
                "total_connector_m": round(v.added_travel_m, 1),
                "replaced_old_m": round(v.replaced_route_m, 1),
                "net_extra_m": round(full.length - original.length, 1),
                "new_stop_count": len(v.stops),
                "section_after": schedule[v.interval].name,
                "section_before": schedule[v.interval+1].name,
                "reverse_overlap_fraction": round(v.reverse_overlap_fraction, 3),
            }
            ranked.append(info)
            rows.append({**info, "geometry": v.route})
            full_rows.append({**info, "geometry": full})
            for k, pt in enumerate(sorted(v.stops, key=lambda pt: v.route.project(pt)), 1):
                stops.append({"scenario": label, "stop_index": k,
                              "road_name": nearest_road_label(pt, roads), "geometry": pt})
            connection_rows.extend([
                {"scenario": label, "connection": "leave_Local_A", "geometry": Point(v.route.coords[0])},
                {"scenario": label, "connection": "rejoin_Local_B", "geometry": Point(v.route.coords[-1])},
            ])
        if subset:
            best[budget] = subset[0]
    if not rows:
        raise RuntimeError("No feasible non-backtracking Local rejoin detours found under budgets")
    path = output_dir / "Loop_Local_Rejoin_Options.gpkg"
    for name, features in [
        ("Proposed_Rejoin_Detours", rows),
        ("Full_Revised_Loop_Local", full_rows),
        ("New_Proposed_Stops", stops),
        ("Leave_and_Rejoin_Points", connection_rows),
    ]:
        gpd.GeoDataFrame(features, crs=PROJECT_CRS).to_file(path, layer=name, driver="GPKG")
    gpd.GeoDataFrame([{"route_name": "Current Loop Local", "geometry": original}],
                     crs=PROJECT_CRS).to_file(path, layer="Current_Loop_Local", driver="GPKG")
    with (output_dir / "Rejoin_Alternatives.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=ranked[0].keys())
        writer.writeheader()
        writer.writerows(ranked)

    # 4km is the primary intermediate option; it is not necessarily fleet-feasible.
    chosen = best.get(4000) or best.get(2000) or best[6000]
    sample, delta = timetable(chosen, schedule, measures, roads)
    with (output_dir / "Illustrative_Stop_by_Stop_Timetable.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=sample[0].keys())
        writer.writeheader()
        writer.writerows(sample)
    with (output_dir / "Illustrative_Stop_by_Stop_Timetable.md").open("w", encoding="utf8") as f:
        f.write("# Proposed Loop Local: one illustrative 7:30 a.m. circuit\n\n")
        f.write("**NOT an official service timetable.** Base: Princeton's Dec 1, 2025 published "
                "Loop Local schedule. New-stop times and shifted existing times are estimates, "
                "using 18 km/h and 30 seconds dwell per additional stop. These estimates "
                "exclude realistic traffic reliability, signals, curb review, rider behavior, "
                "driver breaks and vehicle requirements.\n\n")
        f.write(f"Selected scenario: up to 4 km connector; {chosen.new_people:.0f} "
                f"newly served residents estimated. Between **{schedule[chosen.interval].name}** "
                f"and **{schedule[chosen.interval+1].name}**. Added circuit time ~{delta:.1f} min.\n\n")
        f.write("| Stop | Status | Existing scheduled | Illustrative proposed |\n")
        f.write("|---|---|---:|---:|\n")
        for row in sample:
            f.write(f"| {row['stop_name']} | {row['status']} | {row['published_time']} "
                    f"| {row['illustrative_time']} |\n")

    summary = {
        "note": "Preliminary optimization; route feasibility and schedule not validated",
        "original_route_length_m": round(original.length, 1),
        "original_sample_circuit_start": "07:30", "original_sample_circuit_end": "08:52",
        "published_schedule_date": "2025-12-01",
        "source_url": "https://www.princetonnj.gov/DocumentCenter/View/22419/UPDATED-MUNI-Schedule---Starting-12-01-2025",
        "baseline_400m_uncovered_population_est": round(population.baseline_uncovered, 1),
        "two_distinct_connections": True,
        "preserve_all_24_published_stop_calls": True,
        "includes_shopping_center_twice": True,
        "timing_speed_assumption_kmh": 18,
        "new_stop_dwell_seconds": 30,
        "viable_routes_screened": len(viable),
        "best_by_budget": {str(b): next((r for r in ranked if r["scenario"] == f"{b//1000}km_rejoin_1"), None)
                           for b in (2000, 4000, 6000)},
        "chosen_4km_candidate_incremental_minutes_est": round(delta, 1),
    }
    (output_dir / "Service_Plan_Summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--roads", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-terminals", type=int, default=800)
    args = parser.parse_args()
    roads = require_crs(gpd.read_file(args.roads, layer="clipped"), "OSM roads")
    data = args.inputs
    blocks = require_crs(gpd.read_file(data, layer="Census_blk_realloc"), "blocks")
    stops = require_crs(gpd.read_file(data, layer="All_Transit_Stops"), "stops")
    loop = require_crs(gpd.read_file(data, layer="Princeton Loop Routes"), "Loop")
    service = loop[loop.route_name.str.contains("LOCAL", case=False) &
                   ~loop.route_name.str.contains("EXPRESS", case=False)]
    if len(service) != 1:
        raise ValueError("Expected exactly one Loop Local route shape")
    local = service.geometry.iloc[0].geoms[0]
    schedule = locate_ordered_calls(local, stops)
    print(f"Published call count {len(schedule)}; Shopping Center calls: "
          f"{[int(s.along) for s in schedule if s.name == 'Princeton Shopping Center']}")
    graph, coords, _ = construct_road_graph(roads)
    population = PopulationCoverage(blocks, stops)
    viable, measures = scan_rejoins(graph, coords, local, stops, population, schedule,
                                   max_terminals=args.max_terminals)
    summary = save_result(args.output_dir, local, viable, measures, schedule, roads, population)
    print(json.dumps(summary["best_by_budget"], indent=2))
    print(f"Output: {args.output_dir}")


if __name__ == "__main__":
    main()
