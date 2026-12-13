#!/usr/bin/env python3
"""Compare Loop Local stop-only, one-detour, and two-detour service options.

Research screen, NOT proof of a globally optimal route or an operational plan.
All coverage calculations count unique previously unserved estimated residents
inside Euclidean 400 m catchments of candidate stops, not Census block ranks.
The baseline includes every record in the supplied All_Transit_Stops layer.

Run (from workspace root):

    urban_ai/.venv/bin/python -u urban_ai/loop_local_portfolio_optimizer.py \
      --inputs upload/Princeton_Optimization_Inputs.gpkg \
      --roads upload/Princeton_Roads_For_Optimizer.gpkg \
      --output-dir urban_ai/balanced_results
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
from scipy.spatial import cKDTree
from shapely import LineString, Point, union_all
from shapely.ops import substring

from princeton_route_optimizer import (
    PROJECT_CRS, WALK_RADIUS_M, construct_road_graph, PopulationCoverage,
    require_crs,
)
from loop_local_rejoin_optimizer import (
    ASSUMED_DRIVE_M_PER_MIN, ASSUMED_STOP_DWELL_MIN, PUBLISHED_CALLS,
    Rejoin, locate_ordered_calls, nearest_road_label, scan_rejoins, time_label,
)


LOCAL_SAMPLE_M = 100
DETOUR_SAMPLE_M = 150
MIN_DISTANCE_OLD_STOP_M = 275
MIN_NEW_STOP_SPACING_M = 300
MAX_STOP_COUNT = 7
TIME_BUDGETS_MIN = (1, 2, 3, 5, 8, 10, 15, 20)


@dataclass(frozen=True)
class PotentialStop:
    location: Point
    origin: str  # 'current' or the index of a road detour, stringified
    old_measure: float  # old-route measure, or attached exit point measure
    detour_progress: float  # 0 for current-route, along detour for new street
    cover: object


@dataclass
class ServiceOption:
    detours: tuple[Rejoin, ...]
    stops: list[PotentialStop]
    gain: float
    minutes: float
    drive_minutes: float
    added_distance_m: float
    name: str = ""


def covered_stops(current_route, existing_tree):
    """Available new stop sites already on the Local route (no added driving)."""
    result = []
    for d in np.arange(0, current_route.length, LOCAL_SAMPLE_M, dtype=float):
        point = current_route.interpolate(float(d))
        if existing_tree.query([point.x, point.y])[0] < MIN_DISTANCE_OLD_STOP_M:
            continue
        result.append(PotentialStop(point, "current", float(d), 0.0,
                                    point.buffer(WALK_RADIUS_M, quad_segs=12)))
    return result


def detour_stop_choices(c: Rejoin, measures, existing_tree, original_route):
    result = []
    for at in np.arange(0, c.route.length + DETOUR_SAMPLE_M / 2, DETOUR_SAMPLE_M):
        at = min(float(at), c.route.length)
        point = c.route.interpolate(at)
        if existing_tree.query([point.x, point.y])[0] < MIN_DISTANCE_OLD_STOP_M:
            continue
        # Don't add a redundant stop immediately alongside the old alignment.
        if point.distance(original_route) < 135:
            continue
        result.append(PotentialStop(point, str(c.id), measures[c.start], at,
                                    point.buffer(WALK_RADIUS_M, quad_segs=12)))
    return result


def options_for_detours(detours, original_choices, detour_choices, measures):
    """Exclude proposed original-road sites erased by replacing that segment."""
    choices = [s for s in original_choices if all(
        not (measures[c.start] < s.old_measure < measures[c.end]) for c in detours
    )]
    for c in detours:
        choices.extend(detour_choices[c.id])
    return choices


def incremental_greedy(choices, coverage, max_stops=MAX_STOP_COUNT):
    """Return (stop list, coverage) after each improvement; no double counts."""
    selected = []
    merged = None
    previous = 0.0
    snapshots = []
    for _ in range(max_stops):
        winner, best, best_union = None, previous, None
        for opt in choices:
            if opt in selected:  # dataclass equality with Shapely geometries is safe here
                continue
            if any(opt.location.distance(old.location) < MIN_NEW_STOP_SPACING_M for old in selected):
                continue
            proposed = opt.cover if merged is None else merged.union(opt.cover)
            gain = coverage.gain(proposed)
            if gain > best + 1.0:
                winner, best, best_union = opt, gain, proposed
        if winner is None:
            break
        selected.append(winner)
        merged = best_union
        previous = best
        snapshots.append((list(selected), best))
    return snapshots


def make_option(detours, selected, gain):
    extra_distance = sum(c.net_additional_m for c in detours)
    drive = extra_distance / ASSUMED_DRIVE_M_PER_MIN
    return ServiceOption(tuple(detours), selected, gain,
                         drive + len(selected) * ASSUMED_STOP_DWELL_MIN,
                         drive, extra_distance)


def all_options_for_group(detours, original_choices, detour_choices, measures, coverage):
    choices = options_for_detours(detours, original_choices, detour_choices, measures)
    return [make_option(detours, selected, gain)
            for selected, gain in incremental_greedy(choices, coverage)
            # A service extension is never worthwhile if it has no proposed
            # stop on the newly served street: discard redundant detours.
            if all(any(st.origin == str(c.id) for st in selected) for c in detours)]


def is_better(new: ServiceOption, old: ServiceOption | None):
    return old is None or (new.gain > old.gain + 0.1 or (
        abs(new.gain-old.gain) <= 0.1 and new.minutes < old.minutes))


def best_per_budget(options):
    return {
        budget: max((s for s in options if s.minutes <= budget + 1e-7),
                    key=lambda s: (s.gain, -s.minutes), default=None)
        for budget in TIME_BUDGETS_MIN
    }


def best_single_detours(viable):
    """Keep diverse, non-dominated detours for bounded paired search.

    We try *all* viable candidates individually. For pairs, sample up to three
    leading residents and two leading gain-per-km per stop-to-stop interval.
    Pair search is therefore heuristic and NOT an exhaustive graph solution.
    """
    by_interval = {}
    for c in viable:
        by_interval.setdefault(c.interval, []).append(c)
    shortlist = []
    for _, candidates in by_interval.items():
        by_coverage = sorted(candidates, key=lambda v: (-v.new_people, v.net_additional_m))[:3]
        by_efficiency = sorted(candidates, key=lambda v: -v.new_people / max(v.net_additional_m, 100))[:2]
        for c in by_coverage + by_efficiency:
            if c.id not in {x.id for x in shortlist}:
                shortlist.append(c)
    return shortlist


def evaluate_portfolio(viable, current, existing_stops, coverage, measures, verbose=True):
    tree = cKDTree(np.array([[p.x, p.y] for p in existing_stops.geometry]))
    old_candidates = covered_stops(current, tree)
    detour_candidates = {c.id: detour_stop_choices(c, measures, tree, current)
                         for c in viable}
    options = all_options_for_group((), old_candidates, detour_candidates, measures, coverage)
    if verbose:
        print(f"Original route: {len(old_candidates)} eligible sites; "
              f"{len(viable)} safe-no-retrace screened detours", flush=True)
        for op in options:
            print(f"  stop-only {len(op.stops)} stops = {op.gain:.1f} unique people "
                  f"in +{op.minutes:.1f} min", flush=True)

    for index, c in enumerate(viable, 1):
        options.extend(all_options_for_group((c,), old_candidates, detour_candidates,
                                             measures, coverage))
        if verbose and index % 50 == 0:
            print(f"  screened single-detour {index}/{len(viable)}", flush=True)

    shortlist = best_single_detours(viable)
    pairs = [(a, b) for a, b in itertools.combinations(shortlist, 2)
             if a.interval != b.interval]
    if verbose:
        print(f"Pair portfolio: {len(shortlist)} representative detours, "
              f"{len(pairs)} valid nonoverlapping pairs", flush=True)
    for index, pair in enumerate(pairs, 1):
        pair = tuple(sorted(pair, key=lambda c: measures[c.start]))
        options.extend(all_options_for_group(pair, old_candidates, detour_candidates,
                                             measures, coverage))
        if verbose and index % 25 == 0:
            print(f"  screened two-detour option {index}/{len(pairs)}", flush=True)
    return options, old_candidates, shortlist


def full_service_shape(original, detours, measures):
    """Splice nonoverlapping detours into one original Elm Court loop."""
    detours = sorted(detours, key=lambda c: measures[c.start])
    coords = []
    previous = 0.0
    for c in detours:
        if measures[c.start] < previous:
            raise ValueError("Overlapping replaced segments")
        coords.extend(substring(original, previous, measures[c.start]).coords)
        coords.extend(c.route.coords)
        previous = measures[c.end]
    coords.extend(substring(original, previous, original.length).coords)
    return LineString(coords)


def merged_stop_positions(option, measures):
    """Place new stops monotonically along the modified loop for a timetable."""
    result = []
    for st in option.stops:
        before = sum(c.net_additional_m for c in option.detours
                     if measures[c.end] <= st.old_measure)
        if st.origin == "current":
            pos = st.old_measure + before
        else:
            pos = st.old_measure + before + st.detour_progress
        result.append((pos, st))
    return sorted(result, key=lambda x: x[0])


def joined_stop_schedule(option, original, official, measures, roads):
    """Illustrative schedule accounting for added travel and dwell.

    Original calls remain in official order; this is an engineering estimate,
    *not* a transit-agency operating schedule.
    """
    positioned = merged_stop_positions(option, measures)
    rows = []
    for i, call in enumerate(official):
        earlier_detour_mins = sum(c.net_additional_m / ASSUMED_DRIVE_M_PER_MIN
                                  for c in option.detours if c.interval < i)
        earlier_stop_mins = sum(ASSUMED_STOP_DWELL_MIN for _, st in positioned
                                if st.old_measure < call.along)
        rows.append({
            'order_measure': call.along + sum(c.net_additional_m for c in option.detours
                                              if measures[c.end] <= call.along),
            'stop': call.name, 'status': 'EXISTING',
            'current_schedule': time_label(call.minute),
            'illustrative_schedule': time_label(call.minute + earlier_detour_mins + earlier_stop_mins),
        })
    for k, (distance, st) in enumerate(positioned, 1):
        i = max((i for i, call in enumerate(official) if call.along <= st.old_measure),
                default=0)
        i = min(i, len(official)-2)
        before = official[i]
        after = official[i+1]
        previous_detour_mins = sum(c.net_additional_m / ASSUMED_DRIVE_M_PER_MIN
                                   for c in option.detours if c.interval < i)
        prev_stop_dwell = sum(ASSUMED_STOP_DWELL_MIN for p, _ in positioned if p < distance)
        if st.origin == 'current':
            frac = (st.old_measure-before.along)/max(after.along-before.along, 1)
            base_minute = before.minute + frac*(after.minute-before.minute)
        else:
            c = next(c for c in option.detours if str(c.id) == st.origin)
            assumed_baseline_speed = (after.along-before.along)/max(after.minute-before.minute,1)
            lead = (measures[c.start]-before.along)/max(assumed_baseline_speed, 1)
            base_minute = before.minute + lead + st.detour_progress/ASSUMED_DRIVE_M_PER_MIN
        rows.append({
            'order_measure': distance, 'stop': f'NEW #{k} — {nearest_road_label(st.location,roads)}',
            'status': 'PROPOSED', 'current_schedule': '—',
            'illustrative_schedule': time_label(base_minute + previous_detour_mins + prev_stop_dwell),
        })
    rows.sort(key=lambda r: r['order_measure'])
    for row in rows:
        del row['order_measure']
    return rows


def save_outputs(output_dir, original, official, measures, coverage, roads, options,
                 shortlisted, all_viable):
    output_dir.mkdir(parents=True, exist_ok=True)
    best = best_per_budget(options)
    # Include all well-defined budget winners plus stand-alone comparisons.
    baseline_options = [o for o in options if not o.detours]
    stop_four = next(o for o in baseline_options if len(o.stops) == 4)
    stop_three = next(o for o in baseline_options if len(o.stops) == 3)
    selected = [('3_stop_no_detour', stop_three), ('4_stop_no_detour', stop_four)]
    for budget, o in best.items():
        if o is not None:
            selected.append((f'best_within_{budget}min', o))
    # Explicit extension-only variants let the user distinguish new reach
    # achieved on NEW STREETS from extra stops placed on existing Loop streets.
    for budget in (3, 5, 8, 15):
        chosen = best[budget]
        if chosen is None or not chosen.detours:
            continue
        remote_stops = [s for s in chosen.stops if s.origin != 'current']
        remote_gain = coverage.gain(union_all([s.cover for s in remote_stops]))
        selected.append((f'extension_only_{budget}min_variant',
                         make_option(chosen.detours, remote_stops, remote_gain)))
    unique = {}
    for name, option in selected:
        key = (tuple(c.id for c in option.detours), tuple((s.origin, round(s.old_measure,1),
                                                         round(s.detour_progress,1)) for s in option.stops))
        if key not in unique:
            unique[key] = (name, option)
    shapes = []
    stop_features = []
    detour_features = []
    reports = []
    for name, option in unique.values():
        option.name = name
        full = full_service_shape(original, option.detours, measures)
        # Strong geometric assertions before recommending a modified route.
        assert full.is_valid
        assert Point(full.coords[0]).distance(Point(full.coords[-1])) < 1
        # Named stop order verified by comparing all existing scheduled stops
        # against the new full route (caller does this with source stops).
        attrs = {
            'scenario': name, 'new_residents_est': round(option.gain,1),
            'new_stops': len(option.stops), 'new_detours': len(option.detours),
            'added_road_m': round(option.added_distance_m,1),
            'added_minutes_est': round(option.minutes,2),
            'pct_baseline_uncovered_reached': round(100*option.gain/coverage.baseline_uncovered,2),
        }
        shapes.append({**attrs, 'geometry': full})
        for k, (_, st) in enumerate(merged_stop_positions(option, measures), 1):
            stop_features.append({**attrs, 'stop_no': k,
                                  'closest_road': nearest_road_label(st.location, roads),
                                  'on_new_street': st.origin != 'current',
                                  'detour_id': st.origin,
                                  'geometry': st.location})
        for c in option.detours:
            detour_features.append({**attrs, 'segment_after': official[c.interval].name,
                                    'segment_before': official[c.interval+1].name,
                                    'detour_id': c.id, 'geometry': c.route})
        reports.append(attrs)
    geo = output_dir / 'Loop_Local_Balanced_Options.gpkg'
    for layer_name, rows in (
        ('Revised_Complete_Loop', shapes), ('Proposed_Stops', stop_features),
        ('Through_Street_Detours', detour_features),
        ('Current_Loop_Local', [{'scenario':'current_loop','geometry': original}]),
    ):
        if rows:
            gpd.GeoDataFrame(rows, geometry='geometry', crs=PROJECT_CRS).to_file(
                geo, layer=layer_name, driver='GPKG')
    with (output_dir / 'Pareto_Scenarios.csv').open('w', newline='', encoding='utf8') as f:
        keys = ['time_budget_min','scenario','extra_min_est','new_residents_est',
                'new_stops','new_detours','extra_road_m','newly_reached_pct_uncovered']
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for budget, op in best.items():
            if op is None: continue
            w.writerow(dict(zip(keys,[budget, next((name for name, o in selected if o is op), ''),
                                      round(op.minutes,2), round(op.gain,1), len(op.stops),
                                      len(op.detours),round(op.added_distance_m),
                                      round(100*op.gain/coverage.baseline_uncovered,2)])))
    with (output_dir / 'GIS_Scenario_Summary.csv').open('w', newline='', encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(reports[0]));writer.writeheader();writer.writerows(reports)
    # A balanced recommendation will be selected after reviewing Pareto results.
    summary = {
        'baseline_residents_outside_400m_est': round(coverage.baseline_uncovered,1),
        'population_est_total': round(coverage.total_population),
        'existing_local_length_m': round(original.length,1),
        'existing_circuit_minutes_published_sample': 82,
        'existing_next_departure_interval_minutes_published_sample': 85,
        'max_existing_layover_minutes_illustrative': 3,
        'baseline_stop_only_3': {'people':round(stop_three.gain,1),'extra_min':round(stop_three.minutes,1)},
        'baseline_stop_only_4': {'people':round(stop_four.gain,1),'extra_min':round(stop_four.minutes,1)},
        'candidate_single_detours_tested':len(all_viable),
        'candidate_pair_detours_shortlisted':len(shortlisted),
        'candidate_service_options_evaluated':len(options),
        'extension_only_variants_from_best_full_options': {
            str(b): None if best[b] is None or not best[b].detours else {
                'new_street_stops': sum(st.origin!='current' for st in best[b].stops),
                'new_people_from_new_street_stops_alone': round(coverage.gain(union_all(
                    [st.cover for st in best[b].stops if st.origin!='current'])),1),
                'extra_minutes_without_original_street_added_stops': round(
                    best[b].drive_minutes + ASSUMED_STOP_DWELL_MIN *
                    sum(st.origin!='current' for st in best[b].stops),2),
            } for b in (3,5,8,15)},
        'assumed_speed_kmh':18,'assumed_extra_stop_dwell_seconds':30,
        'all_original_stops_and_shopping_visits_preserved_in_route_shape':True,
        'outcomes': {str(b):None if o is None else {
            'new_people':round(o.gain,1),'extra_min':round(o.minutes,2),
            'new_stops':len(o.stops),'detours':len(o.detours),
            'extra_road_m':round(o.added_distance_m,1),
            'detour_ids':[c.id for c in o.detours]} for b,o in best.items()},
        'caveats':[
            'Candidate road routing heuristic; not exhaustive network-global optimization.',
            '400m Euclidean distances, not 400m walking-network service areas.',
            'Uniform Census block density; result is estimated residents, not predicted ridership.',
            'All_Transit_Stops mixed transit inventory assumed active for existing coverage.',
            '30s/stop and 18kmh are assumptions; traffic, stops, signals, driver break and reliability excluded.',
            'OSM road tags do not verify actual bus clearance or stop curb legality.',
            'Published sample route calls from Dec 2025; verify current operational schedule.',
            'Pair detours are filtered shortlist, not full combinatorial search.',
            'Options estimated on single circuit; extra vehicle/frequency implications require transit agency input.',
        ]}
    (output_dir/'Portfolio_Summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    # Timetable for every representative final route to allow human selection.
    for name, option in unique.values():
        rows = joined_stop_schedule(option, original, official, measures, roads)
        file = output_dir / f'{name}_Timetable.csv'
        with file.open('w',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,fieldnames=['stop','status','current_schedule','illustrative_schedule'])
            w.writeheader();w.writerows(rows)
    print('Pareto outcome:')
    for budget, o in best.items():
        if o:
            print(f'  <= {budget:>2}min: {o.gain:>6.1f} residents, +{o.minutes:>5.2f}min, '
                  f'{len(o.stops)} stops, {len(o.detours)} detours, {o.added_distance_m:.0f}m',
                  flush=True)
    return summary, unique


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--inputs',type=Path,required=True)
    ap.add_argument('--roads',type=Path,required=True)
    ap.add_argument('--output-dir',type=Path,required=True)
    ap.add_argument('--max-terminals',type=int,default=800)
    args=ap.parse_args()
    roads=require_crs(gpd.read_file(args.roads,layer='clipped'),'road network')
    blocks=require_crs(gpd.read_file(args.inputs,layer='Census_blk_realloc'),'census blocks')
    stops=require_crs(gpd.read_file(args.inputs,layer='All_Transit_Stops'),'transit stops')
    loops=require_crs(gpd.read_file(args.inputs,layer='Princeton Loop Routes'),'Loop routes')
    local=loops[loops.route_name.str.contains('LOCAL',case=False) &
                ~loops.route_name.str.contains('EXPRESS',case=False)].geometry.iloc[0].geoms[0]
    official=locate_ordered_calls(local,stops)
    coverage=PopulationCoverage(blocks,stops)
    graph,coords,_=construct_road_graph(roads)
    print(f'Loaded {len(blocks)} blocks, {len(stops)} mixed-provider stops, '
          f'{graph.number_of_nodes()} road nodes',flush=True)
    viable,measures=scan_rejoins(graph,coords,local,stops,coverage,official,args.max_terminals)
    print(f'Viable through-neighborhood non-retracing detours: {len(viable)}',flush=True)
    options,_,shortlisted=evaluate_portfolio(viable,local,stops,coverage,measures)
    summary, selected=save_outputs(args.output_dir,local,official,measures,coverage,roads,
                                   options,shortlisted,viable)
    # Validate all existing stops (including duplicate Shopping Center calls)
    # on every representative modified full route in increasing order.
    for name, option in selected.values():
        route=full_service_shape(local,option.detours,measures)
        actual=locate_ordered_calls(route,stops)
        assert len(actual)==len(PUBLISHED_CALLS)==24
        assert [x.name for x in actual].count('Princeton Shopping Center')==2
        for _,st in merged_stop_positions(option,measures):
            assert route.distance(st.location)<30
        print('QA',name,'OK (24 published calls; 2 shopping center visits)',flush=True)
    return summary


if __name__=='__main__':
    main()
