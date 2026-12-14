# Closing Princeton's Transit Access Gaps
### GIS-Based Optimization of the Municipal Loop Local Bus Route

**Author:** Rachel Chen  
**Institution:** Princeton University  
**Course:** CEE 420: Urban AI  
**Date:** December 2026

## Project Overview

This project investigates opportunities to improve geographic public transportation accessibility within the Municipality of Princeton, New Jersey, through targeted modifications to its existing Loop Local bus service.

The study integrates Geographic Information Systems (GIS), Census population data, and Python-based geospatial optimization to identify underserved residential areas and evaluate potential bus stop additions and route extensions.

## Research Question

How can the Municipality of Princeton improve geographic transit accessibility for currently underserved residents through modifications to its existing Loop Local service while minimizing additional travel time?

## Key Findings

- Approximately 10,920 residents (35.6% of Princeton's population) live beyond the 400-meter accessibility threshold of an existing transit stop.
- 1,283 candidate service configurations were evaluated.
- The recommended configuration introduces seven additional bus stops and two street detours near Prospect and Guyot Avenues.
- Approximately 1,157 previously underserved residents could gain geographic transit access, representing a 10.6% reduction in the geographically underserved population.
- The proposed modifications add approximately 1.11 kilometers of net road travel and 7.21 minutes per circuit while preserving all 24 existing scheduled stop calls.

## Existing Transit Network

![Existing Transit Network](CEE420%20Project/ALL%20Transit.png)

The existing transportation network includes Princeton Loop Local, Princeton Loop Express, Princeton University's TigerTransit, and NJ Transit routes 605 and 606.

## Existing Transit Coverage

![Existing Transit Coverage](CEE420%20Project/Existing%20Transit%20Coverage.png)

A 400-meter straight-line accessibility threshold was used to identify geographic transit coverage gaps. Population estimates were calculated using area-weighted 2020 Census block data.

## Proposed Transit Coverage

![Proposed Transit Coverage](CEE420%20Project/Proposed%20Transit%20Coverage.png)

The recommended configuration combines additional stops along the existing Loop Local alignment with targeted street detours near Prospect and Guyot Avenues.

## Scenario Comparison

| Scenario | New Stops | Detours | Additional Residents Reached | Added Circuit Time |
|---|---:|---:|---:|---:|
| Existing alignment with added stops | 4 | 0 | 638 | 2.00 min |
| Single street detour | 5 | 1 | 988 | 4.98 min |
| **Recommended configuration** | **7** | **2** | **1,157** | **7.21 min** |
| Longer two-detour configuration | 7 | 2 | 1,295 | 12.21 min |

Population estimates are rounded to the nearest resident.

## Methodology

### GIS Accessibility Analysis

- Map existing public transportation routes and stops using QGIS.
- Generate and dissolve 400-meter straight-line buffers around existing transit stops.
- Identify geographic coverage gaps within Princeton's municipal boundary.
- Estimate underserved populations using area-weighted Census block population data.

### Python-Based Route Optimization

- Construct a road-network graph using OpenStreetMap data and NetworkX.
- Generate candidate street detours using shortest-path algorithms.
- Screen candidate routes based on road connectivity, access restrictions, and preservation of existing scheduled stops.
- Select proposed bus stops using a greedy optimization heuristic that maximizes marginal population coverage.
- Estimate additional circuit time using an assumed average bus speed of 18 km/h and 30 seconds of additional time per proposed stop.
- Compare alternative service configurations under different travel-time constraints.

## Repository Structure

The repository contains the GIS datasets, QGIS projects, Python scripts, computational results, maps, and research presentation developed throughout this study.

    princeton-transit-optimization/
    ├── README.md
    └── CEE420 Project/
        ├── Princeton_Optimization_Inputs.gpkg
        ├── Princeton_Roads_For_Optimizer.gpkg
        ├── Princeton Transit.qgz
        ├── Princeton Transit Proposed.qgz
        ├── ALL Transit.png
        ├── Existing Transit Coverage.png
        ├── Proposed Transit Coverage.png
        ├── Princeton_Transit_Poster_Updated_Maps.pdf
        ├── Princeton_Transit_Poster_Updated_Maps.pptx
        ├── Other GIS datasets and supporting materials
        └── urban_ai/
            ├── loop_local_portfolio_optimizer.py
            ├── loop_local_rejoin_optimizer.py
            ├── princeton_route_optimizer.py
            ├── plot_balanced.py
            ├── requirements.txt
            ├── README_Balanced_Extensions.md
            ├── tests/
            └── balanced_results/

The structure above highlights the primary project files and is not an exhaustive inventory.

## Tools and Technologies

- QGIS
- Python 3.12
- GeoPandas
- Shapely
- NetworkX
- SciPy
- NumPy
- Matplotlib
- Pyogrio
- ChatGPT (AI-assisted programming)

## Reproducing the Optimization

### 1. Download the repository

Select **Code > Download ZIP** on GitHub, or clone the repository using Git.

Extract the downloaded files and open a terminal in the repository's root directory.

### 2. Navigate to the project directory

```bash
cd "CEE420 Project"
```

### 3. Install Python dependencies

Python 3.12 was used to develop the analysis.

```bash
python -m pip install -r urban_ai/requirements.txt
```

### 4. Run the optimization model

```bash
python urban_ai/loop_local_portfolio_optimizer.py --inputs Princeton_Optimization_Inputs.gpkg --roads Princeton_Roads_For_Optimizer.gpkg --output-dir urban_ai/balanced_results
```

The optimization uses the two supplied GeoPackages to evaluate potential modifications to the Loop Local bus service.

### 5. Automated tests

The `urban_ai/tests/` directory contains automated tests developed to evaluate aspects of the optimization calculations and route construction.

```bash
python -m unittest discover -s urban_ai/tests -v
```

### 6. Examine the results

The saved optimization outputs are available in:

[Optimization Results](CEE420%20Project/urban_ai/balanced_results/)

These include geographic outputs, scenario comparisons, numerical summaries, and generated visualizations.

The supporting visualization script, `plot_balanced.py`, is also included. Some supporting scripts may require local file-path adjustments to match the downloaded directory structure.

The execution instructions have been prepared for the repository's current file organization but have not been independently verified through a fresh installation.

Successful computational reproduction does not establish the real-world operational feasibility of the proposed transit modifications.

## Research Poster

- [View the Research Poster (PDF)](CEE420%20Project/Princeton_Transit_Poster_Updated_Maps.pdf)
- [PowerPoint Presentation](CEE420%20Project/Princeton_Transit_Poster_Updated_Maps.pptx)

## Data Sources

- [U.S. Census Bureau — 2020 Census](https://www.census.gov/programs-surveys/decennial-census.html)
- [New Jersey Geographic Information Network](https://www.nj.gov/njgin/edata/dataproducts/)
- [Municipality of Princeton](https://www.princetonnj.gov/)
- [Princeton University Transportation and Parking Services](https://transportation.princeton.edu/wheres-my-bus)
- [NJ Transit Developer Portal](https://developer.njtransit.com/)
- [OpenStreetMap](https://www.openstreetmap.org/)

Road-network and map data © OpenStreetMap contributors.

## Limitations

- Geographic accessibility is measured using straight-line distance rather than actual pedestrian-network distance.
- Population estimates assume a uniform distribution of residents within each Census block.
- Population data is based on the 2020 Census, while transit information was assembled in 2026.
- Differences in transit service frequency and operating schedules are not incorporated into the geographic coverage measure.
- Travel-time estimates rely on simplified operating assumptions.
- The heuristic optimization does not guarantee a globally optimal solution.
- Roadway suitability and proposed stop locations require further field-based assessments.

The findings are intended to support preliminary municipal transportation planning rather than serve as implementation-ready designs.

## Fairness and Privacy

The optimization prioritizes population coverage without explicitly accounting for differences in transportation needs, household vehicle ownership, income, age, or disability status. Future evaluations could incorporate these indicators to better assess transportation equity.

The study uses publicly available geographic information and aggregated Census population data rather than individual travel records or personally identifiable information.

## AI Use Disclosure

OpenAI's ChatGPT was used extensively throughout this project as a programming, technical, and writing assistant. Its primary contribution was generating, debugging, and refining the Python implementation through iterative prompting.

The author defined the research question, selected and prepared the geographic datasets, established the optimization objectives and constraints, conducted GIS analysis and visualization in QGIS, reviewed computational outputs, and directed revisions to the model.

ChatGPT additionally assisted with GIS troubleshooting, automated testing, documentation, poster development, and report writing.

The optimization uses conventional geospatial and graph-based algorithms rather than a trained machine-learning model.

## Recommendations and Future Work

- Evaluate near-term stop additions along the existing Loop Local alignment.
- Conduct engineering and operational feasibility assessments of the proposed Prospect and Guyot Avenue extensions.
- Refine accessibility estimates using pedestrian-network distances.
- Incorporate transportation equity indicators into future optimization models.
- Conduct pilot testing and collect community feedback before permanent implementation.

---

This project was completed as part of CEE 420: Urban AI at Princeton University during the Fall 2026 semester.
