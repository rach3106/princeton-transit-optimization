## Reproducing the Analysis

### 1. Download the repository

Download or clone this repository to your local machine.

Python 3.12 is recommended.

### 2. Navigate to the project directory

From the repository's root directory, run:

```bash
cd "CEE420 Project"
```

### 3. Install dependencies

```bash
python -m pip install -r urban_ai/requirements.txt
```

### 4. Run the analysis

```bash
python reproduce.py
```

This command executes the optimization algorithm, regenerates the scenario comparisons and geographic outputs, and runs the automated tests.

### 5. View the results

The primary outputs are located in:

`CEE420 Project/urban_ai/balanced_results/`

Generated geographic outputs can be opened and visualized in QGIS.
