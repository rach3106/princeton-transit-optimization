#!/usr/bin/env python3
"""Render concise comparatives from the full-circuit QGIS route outputs."""

from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parent
OUTPUTS = PROJECT / 'balanced_results'
GPKG = OUTPUTS / 'Loop_Local_Balanced_Options.gpkg'


def main():
    original = gpd.read_file(GPKG, layer='Current_Loop_Local')
    routes = gpd.read_file(GPKG, layer='Revised_Complete_Loop')
    proposed = gpd.read_file(GPKG, layer='Proposed_Stops')
    detours = gpd.read_file(GPKG, layer='Through_Street_Detours')
    roads = gpd.read_file(ROOT / 'upload/Princeton_Roads_For_Optimizer.gpkg', layer='clipped')
    allowed = {'residential','unclassified','tertiary','secondary','primary',
               'tertiary_link','secondary_link','primary_link','living_street'}
    roads = roads[roads.highway.isin(allowed)]
    stops = gpd.read_file(ROOT / 'upload/Princeton_Optimization_Inputs.gpkg', layer='All_Transit_Stops')
    if stops.crs != original.crs:
        stops = stops.to_crs(original.crs)

    keys = ['4_stop_no_detour','best_within_5min','best_within_8min','best_within_15min']
    titles = ['Four added stops · existing streets', 'One new-street detour · +5 min',
              'Two new-street detours · +7.2 min', 'Two longer detours · +12.2 min']
    fig, axes = plt.subplots(2, 2, figsize=(15, 14.5), facecolor='#fbfbf9')
    bb = original.total_bounds
    offset = 450
    for ax, name, title in zip(axes.flat, keys, titles):
        ax.set_facecolor('#f7f7f2')
        roads.plot(ax=ax, color='#b7bec1', linewidth=0.37, alpha=0.65)
        original.plot(ax=ax, color='#6d7681', linewidth=2.2, alpha=0.8)
        route = routes[routes.scenario == name]
        route.plot(ax=ax, color='#1b8b91', linewidth=1.35, alpha=0.93)
        part = detours[detours.scenario == name]
        if not part.empty:
            part.plot(ax=ax, color='#e34c26', linewidth=3.0, alpha=1)
        stops.plot(ax=ax, color='#274768', markersize=2, alpha=0.18)
        new = proposed[proposed.scenario == name]
        new.plot(ax=ax, color='#fac85b', edgecolor='#682c05', markersize=46, linewidth=0.85, zorder=8)
        for point in new.itertuples(index=False):
            ax.annotate(str(int(point.stop_no)),
                        (point.geometry.x, point.geometry.y),
                        xytext=(7, 5), textcoords='offset points', fontsize=8,
                        color='#352620', fontweight='bold', zorder=10)
        summary = route.iloc[0]
        ax.set_title(f"{title}\n~{summary.new_residents_est:,.0f} newly reached estimated residents",
                     fontsize=12, weight='bold', color='#143744', pad=10)
        ax.set_xlim(bb[0]-offset, bb[2]+offset)
        ax.set_ylim(bb[1]-offset, bb[3]+offset)
        ax.set_aspect('equal')
        ax.set_axis_off()
    fig.text(0.5, 0.026, 'Grey: existing Loop Local  |  Teal: complete modified Loop Local  |  Orange: new road sections  |  Gold: proposed stops',
             ha='center', fontsize=11, color='#344454')
    fig.suptitle('Princeton Loop Local: 400 m access versus travel time',
                 fontsize=16, weight='bold', color='#143744', y=0.995)
    plt.subplots_adjust(hspace=.23, wspace=.04, top=.87, bottom=.055)
    output = OUTPUTS / 'balanced_four_scenarios.png'
    fig.savefig(output, dpi=145, bbox_inches='tight')
    plt.close(fig)
    print(f'Wrote {output}')

    # Highlight the geographically small deviations; useful for bus feasibility.
    fig, axes = plt.subplots(1, 2, figsize=(16, 7), facecolor='#fbfbf9')
    for ax, name, title in zip(axes, ['best_within_5min','best_within_8min'],
                               ['One detour / five new stops','Two detours / seven new stops']):
        selected_detour = detours[detours.scenario == name]
        b = selected_detour.total_bounds
        margin = 500
        ax.set_facecolor('#f7f7f2')
        roads.plot(ax=ax, color='#b7bec1', linewidth=0.75, alpha=.65)
        original.plot(ax=ax, color='#697481', linewidth=2.7, alpha=.85)
        selected_detour.plot(ax=ax, color='#e34c26', linewidth=4.0, alpha=.95)
        new = proposed[proposed.scenario == name]
        new.plot(ax=ax, color='#f5b945', edgecolor='#4a2914', linewidth=1.1, markersize=110, zorder=8)
        for p in new.itertuples(index=False):
            ax.annotate(str(p.stop_no), (p.geometry.x,p.geometry.y), xytext=(6,6),
                        textcoords='offset points', fontsize=9, weight='bold', color='#333')
        ax.set_xlim(b[0]-margin,b[2]+margin)
        ax.set_ylim(b[1]-margin,b[3]+margin)
        ax.set_aspect('equal'); ax.axis('off'); ax.set_title(title, fontsize=13, weight='bold')
    fig.suptitle('New-street Loop Local deviations (not construction-ready)', fontsize=16,weight='bold')
    fig.savefig(OUTPUTS / 'detour_detail.png',dpi=145,bbox_inches='tight')
    plt.close(fig)


if __name__ == '__main__':
    main()
