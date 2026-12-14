# Closing Princeton's Transit Access Gaps
### GIS-Based Optimization of the Municipal Loop Local Bus Route

**Author:** Rachel Chen  
**Institution:** Princeton University  
**Course:** CEE 420: Urban AI  
**Date:** December 2026

## Project Overview

This project investigates opportunities to improve geographic public transportation accessibility within the Municipality of Princeton, New Jersey, through targeted modifications to its existing Loop Local bus service.

Using QGIS, Census population data, and Python-based geospatial optimization, the study identifies underserved residential areas and evaluates potential bus stop additions and route extensions while minimizing additional travel time.

## Research Question

How can the Municipality of Princeton improve geographic transit accessibility for currently underserved residents through modifications to its existing Loop Local service while minimizing additional travel time?

## Key Findings

- Approximately 10,920 residents (35.6% of Princeton's population) live beyond the 400-meter accessibility threshold of an existing transit stop.
- 1,283 candidate service configurations were evaluated.
- The recommended configuration introduces seven additional bus stops and two street detours near Prospect and Guyot Avenues.
- Approximately 1,157 previously underserved residents could gain geographic transit access.
- The geographically underserved population could decrease by 10.6%.
- The recommended configuration adds approximately 1.11 kilometers of net road travel and 7.21 minutes per circuit while preserving all 24 existing scheduled stop calls.

## Existing Transit Network

![Existing Transit Network](CEE420%20Project/ALL%20Transit.png)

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

- Map existing Princeton Loop, TigerTransit, and NJ Transit routes and stops.
- Generate and dissolve 400-meter straight-line accessibility buffers around existing transit stops.
- Identify geographic coverage gaps within Princeton's municipal boundary.
- Estimate underserved populations using area-weighted 2020 Census block population data.

### Python-Based Route Optimization

- Construct a road-network graph using OpenStreetMap data and NetworkX.
- Generate candidate street detours using shortest-path algorithms.
- Screen candidate routes based on road connectivity, access restrictions, and preservation of existing scheduled stops.
- Select proposed bus stops using a greedy optimization heuristic that maximizes marginal population coverage.
- Estimate additional circuit time using an assumed average bus speed of 18 km/h and 30 seconds of additional time per proposed stop.
- Compare candidate service configurations under different travel-time constraints.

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

## Repository Contents

The `CEE420 Project` directory contains the geographic datasets, transit maps, and computational materials used in this study.

The `CEE420 Project/urban_ai` directory contains the Python optimization materials, including the main optimization script, supporting scripts, dependency requirements, and generated results.

The main optimization script is `loop_local_portfolio_optimizer.py`.

## Reproducing the Analysis

### 1. Download the repository

Download this repository by selecting **Code > Download ZIP**, or clone the repository using Git.

Extract the downloaded files and open the repository directory in a terminal.

Python 3.12 is recommended.

### 2. Navigate to the project directory

```bash
cd "CEE420 Project"
```

### 3. Install the required dependencies

```bash
python -m pip install -r urban_ai/requirements.txt
```

### 4. Run the reproducibility workflow

```bash
python reproduce.py
```

This workflow executes the optimization algorithm, regenerates the scenario comparisons and geographic outputs, and runs the automated tests.

### 5. View the generated results

The primary optimization outputs are located in:

`CEE420 Project/urban_ai/balanced_results/`

These outputs include revised route alignments, proposed bus stops, detour geometries, and numerical scenario comparisons.

Geographic outputs can be opened and examined in QGIS.

### Expected Results

Using the supplied datasets, the expected outcome for the recommended configuration is:

- Additional residents reached: approximately 1,157
- Proposed new stops: 7
- Street detours: 2
- Additional circuit time: 7.21 minutes

Successful reproduction verifies computational consistency rather than the real-world feasibility of the proposed transit modifications.

## Data Sources

- [U.S. Census Bureau — 2020 Census](https://www.census.gov/programs-surveys/decennial-census.html)
- [New Jersey Geographic Information Network](https://www.nj.gov/njgin/edata/dataproducts/)
- [Municipality of Princeton](https://www.princetonnj.gov/)
- [Princeton University Transportation and Parking Services](https://transportation.princeton.edu/wheres-my-bus)
- [NJ Transit Developer Portal](https://developer.njtransit.com/)
- [OpenStreetMap](https://www.openstreetmap.org/)

## Limitations

- Geographic accessibility is measured using straight-line distance rather than actual pedestrian-network distance.
- Population estimates assume a uniform distribution of residents within each Census block.
- Population data is based on the 2020 Census, while transit data reflects information assembled in 2026.
- Differences in transit service frequency, operating schedules, and passenger needs are not incorporated into the geographic coverage measure.
- Travel-time estimates rely on simplified operating assumptions.
- The heuristic optimization does not guarantee a globally optimal solution.
- Physical roadway suitability and proposed stop locations require further field-based assessments.

The findings are intended to support preliminary municipal transportation planning rather than serve as implementation-ready designs.

## Fairness and Privacy

The optimization prioritizes population coverage and does not explicitly account for differences in transportation needs, household vehicle ownership, income, age, or disability status.

Future evaluations could incorporate these indicators to better assess transportation equity.

This study uses publicly available geographic information and aggregated Census population data rather than individual travel records or personally identifiable information.

## AI Use Disclosure

OpenAI's ChatGPT was used extensively throughout this project as a programming, technical, and writing assistant. Its primary contribution was generating, debugging, and refining the Python implementation through iterative prompting.

The author defined the research question, selected and prepared the geographic datasets, established the optimization objectives and constraints, conducted GIS analysis and visualization in QGIS, reviewed the computational outputs, and directed revisions to the model.

ChatGPT additionally assisted with GIS troubleshooting, automated testing, documentation, poster development, and report writing.

The optimization uses conventional geospatial and graph-based algorithms rather than a trained machine-learning model.

## Recommendations and Future Work

- Evaluate near-term stop additions along the existing Loop Local alignment.
- Conduct engineering and operational feasibility assessments of the proposed Prospect and Guyot Avenue extensions.
- Refine accessibility estimates using pedestrian-network distances.
- Incorporate transportation equity indicators into future optimization models.
- Conduct pilot testing and collect community feedback before permanent implementation.

## Acknowledgments

This project was completed as part of CEE 420: Urban AI at Princeton University during the Fall 2026 semester.
