# Princeton Loop Local — balanced 400 m route-extension scenarios

**Status:** November 26, 2026 research prototype, not an approved bus route.
**Decision framing:** Serve as many *currently outside 400 m of a supplied transit stop* residents as practical, while showing explicit new circuit time and keeping every current Loop Local stop and Shopping Center visit.

## Main finding

The preferred balanced **extension-inclusive** option reroutes the current Loop Local through **two short new-street loops**, with suggested stops close to **Prospect Avenue** and **Guyot Avenue**, while retaining the original Loop Local alignment before/after each diversion.

| Alternative | New through-street deviations | New stops on new streets | Other added Local stops | Total new 400 m residents (estimate) | Net added route length | Modeled circuit delay |
|---|---:|---:|---:|---:|---:|---:|
| Shorter Elm Road extension | 1 | 1 | 3 | **711** | 191 m | **2.64 min** |
| Prospect Avenue extension | 1 | 1 | 4 | **989** | 743 m | **4.98 min** |
| **Prospect + Guyot extensions** | **2** | **2** | **5** | **1,157** | **1,113 m** | **7.21 min** |
| Long Prospect-area + Guyot extensions | 2 | 3 | 4 | **1,295** | 2,612 m | **12.21 min** |

The **new-street stops alone** contribute about **174 / 350 / 518 / 661 unique newly reached residents** in those four alternatives. The higher total in the table includes complementary new stops on the retained Local road alignment. This distinction is essential: do **not** attribute the entire 1,157 to the two new-street stops.

The preferred two-detour option yields 168 more residents than the one-detour case for about 2.2 additional circuit minutes; extending farther yields only 138 more for another 5 minutes. These are approximate *screened alternatives*, not an exhaustive mathematical proof of optimality.

### How to interpret the service pattern

- **ONE continuous Loop Local circuit** from Elm Court back to Elm Court, not two new terminus-to-terminus services.
- Every one of the 24 published call instances is retained, including two visits to Princeton Shopping Center.
- Street diversions reconnect to the original Loop Local before the next existing stop (no reverse-path road retracing within the proposed detour).
- Proposed stop locations are **candidate points**; names indicate nearby OSM roads, not authorized curb placements or accurate sign locations.
- Existing Local shops/downtown connectivity remains; the bus continues to the Shopping Center after proposed detours.

### Operating-time trade-off

The source [municipal schedule beginning December 1, 2025](https://www.princetonnj.gov/DocumentCenter/View/22419/UPDATED-MUNI-Schedule---Starting-12-01-2025) has a sample Elm Court departure at 07:30 and return at 08:52 (**82 minutes**) and another departure at 08:55 (**85-minute headway**), leaving only ~3 minutes nominal layover. Our +7.21-minute option would make an analogous circuit about **89.2 minutes**, exceeding the 85-minute next-departure slot by roughly **4.2 minutes**. Possible mitigations must be investigated with the municipal operator: a longer headway, additional bus/driver, retiming, traffic priority or route refinements. **The prototype does not establish how many buses currently operate or actual fleet costs.**

Time is modeled as **net additional road meters / 300 m/min (18 km/h) + 0.5 minutes per proposed stop**, *not measured operating time*. Real traffic, dwell variation, route turns, traffic signals, stop servicing and break time could change the result.

## Full reproduction

Inputs, supplied separately by user:

- `Princeton_Optimization_Inputs.gpkg`: `Census_blk_realloc`, `All_Transit_Stops`, `Princeton Loop Routes`.
- `Princeton_Roads_For_Optimizer.gpkg`: `clipped` OSM-derived road network.
- All geographic operations in **EPSG:26918**, meter units.

Use the project `requirements.txt` and run in an environment with geopandas, shapely, scipy, numpy, matplotlib and networkx:

```bash
python urban_ai/loop_local_portfolio_optimizer.py \
  --inputs upload/Princeton_Optimization_Inputs.gpkg \
  --roads upload/Princeton_Roads_For_Optimizer.gpkg \
  --output-dir urban_ai/balanced_results

python urban_ai/plot_balanced.py
python -m unittest discover -s urban_ai/tests -v
```

The optimization code is included in full. Its two helper source files `princeton_route_optimizer.py` and `loop_local_rejoin_optimizer.py` are also included; nothing is black-boxed.

## Exactly what was optimized

1. Rebuild a meter-CRS directed OSM road graph, screening road classes and one-way tags. Reject footways, cycleways, steps, private motor access and dead-end reversals in candidate through-detours.
2. Reconstruct current **Local** route shape and 24 published stop visits; preserve both Shopping Center calls.
3. Build baseline 400 m straight-line buffers from the uploaded 343 **mixed-provider** existing stops. Divide Census block population uniformly by geometric block area, and retain the *uncovered* portion. **Estimated pre-existing uncovered = ~10,920 residents** (not the slightly different `uncovered_est` from earlier QGIS layers).
4. Enumerate **75 viable no-road-retrace rejoin detours** from 544 endpoint trials. Test each independently, plus **237 pairs** made from a diversified 24-detour shortlist in different consecutive-stop gaps. The total script assesses **2,174** greedy stop/detour service options; after pruning variants whose detour contains no proposed stop, some count changes may occur.
5. Generate candidate new stops ~100 m apart on the old alignment and ~150 m apart on detours. Keep stop candidates ≥275 m from a supplied existing stop and chosen new stops ≥300 m apart. Add at most 7 new stops with greedy marginal population gains; count overlaps once by union of 400 m buffers.
6. Compare alternatives by estimated incremental minutes and resident reach. Export both a balanced portfolio and **extension-stops-only** variants to distinguish what the new streets directly add.

**Limits:** road centerlines and OSM road access are not a field feasibility study; no bus turn radius, curb placement approval, sidewalk-network shortest path, accessibility grade, rider demand, fleet schedule, traffic time-series, operation permit or funding assessment. Stop buffers are radial, not network walk distance. Census within-block population is interpolated uniformly, not located to individual households. Existing mixed-provider stop records may include service unavailable on a rider's day/time. Paired candidate screening and greedy stop choice are **heuristics**; this is neither global route optimization nor guaranteed maximum population reach.

## Deliverables and QGIS usage

Open `balanced_results/Loop_Local_Balanced_Options.gpkg` in QGIS. It contains:

1. `Revised_Complete_Loop`: complete original+detour alignment for each scenario.
2. `Proposed_Stops`: numbered new stops; field `on_new_street` distinguishes new-street stops from additions on existing Local streets.
3. `Through_Street_Detours`: new street segments only, with segment before/after existing calls.
4. `Current_Loop_Local`: current Local alignment for reference.

Filter the **first three layers** by `scenario = 'best_within_8min'` to see the selected two-detour scenario, or by `scenario = 'best_within_5min'` for a cheaper single-detour option. `extension_only_8min_variant` shows the same two deviations with **only the two new-street stops**.

Additional exports:

- `Pareto_Scenarios.csv`: approximate best coverage for each budget of extra circuit minutes.
- `GIS_Scenario_Summary.csv`: one line per named QGIS scenario.
- `Portfolio_Summary.json`: model assumptions and all scenario numbers.
- `best_within_8min_Timetable.csv`: **illustrative** ordered stop-by-stop times, including both Shopping Center visits (other scenarios also have their own CSVs).
- `balanced_four_scenarios.png`, `detour_detail.png`: full route and zoomed extension maps.

## Academic integrity and practical next steps

Use the complete AI-assisted code as an implementation partner, review all logic, document the chosen constraints, independently verify key results and do not imply the prototype predicts boardings or certifies a bus route. Before the course draft, inspect both rejoin deviations on aerial imagery and QGIS for one-way restrictions, safe turns, curb access and connection to actual road intersections. The final poster should present **estimated new residents within 400 m vs. added operating minutes** and state that municipal consultation is required.

