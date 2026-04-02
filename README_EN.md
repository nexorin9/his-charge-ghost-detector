# HIS Charge Ghost Detector

Uses graph anomaly detection algorithms to identify cross-department charge offsetting patterns, detect "charged to Department A but actually for Department B" ghost charging traces, and output fund flow anomaly reports to help hospital finance departments and disciplinary supervisors discover charging loopholes.

## Project Overview

This project addresses the "ghost offsetting" phenomenon in hospital charge systems—where the same charge circulates between multiple departments forming a closed loop without actually being settled—by applying graph anomaly detection algorithms. By constructing a department-charge item bipartite graph and detecting circular circulation patterns within it, potential charging loopholes and abnormal fund flows are identified.

## Core Features

- **Graph Anomaly Detection**: Build department-charge item bipartite graphs based on networkx
- **Cycle Detection Algorithm**: DFS traversal to identify cross-department charge cycles
- **Anomaly Classification**: Three-level classification—complete offset, partial offset, suspected offset
- **LLM Attribution Report**: Generate highly readable difference attribution explanations
- **Multi-format Output**: Supports HTML report, JSON structured output, CSV export
- **CLI Interactive Interface**: TypeScript/Node.js CLI with verbose mode support

## Tech Stack

- **Python 3.10+**: Core algorithms, data processing
  - networkx: Graph construction and cycle detection
  - pandas: Data processing
  - jinja2: HTML report templates
- **Node.js/TypeScript**: CLI interactive interface
- **LLM API**: Attribution report generation (supports OpenAI / Claude format)

## Directory Structure

```
his-charge-ghost-detector/
├── src/his_charge_ghost/     # Python core modules
│   ├── __init__.py
│   ├── data_loader.py        # Data loading (CSV/JSON)
│   ├── data_generator.py     # Simulated data generator
│   ├── graph_builder.py      # Department-charge item bipartite graph construction
│   ├── cycle_detector.py     # DFS cycle detection algorithm
│   ├── anomaly_classifier.py # Anomaly classification (complete/partial/suspected offset)
│   ├── llm_reporter.py       # LLM attribution report generation
│   └── html_reporter.py      # HTML visualization report
├── cli/                      # TypeScript CLI
│   ├── index.ts              # CLI main entry (his-ghost command)
│   └── main.ts               # CLI modules
├── tests/                    # Unit tests + end-to-end tests
│   ├── test_data_loader.py
│   ├── test_graph_builder.py
│   ├── test_cycle_detector.py
│   └── test_e2e.py
├── data/sample/              # Sample data (CSV/JSON)
├── output/                   # Report output directory
├── run.py                    # Python CLI entry script
├── requirements.txt          # Python dependencies
└── package.json              # Node.js dependencies
```

## Installation

### Python Environment

```bash
pip install -r requirements.txt
```

### Node.js Environment

```bash
npm install
```

### LLM API Configuration

```bash
cp .env.example .env
# Edit .env, fill in OPENAI_API_KEY or ANTHROPIC_API_KEY
```

## Usage

### Generate Sample Data

```bash
python -m his_charge_ghost.data_generator --output data/sample
```

### Run Detection (Python Entry)

```bash
# Default HTML report
python run.py --input data/sample/charges.csv

# Verbose mode
python run.py --input data/sample/charges.csv --verbose

# JSON output
python run.py --input data/sample/charges.csv --format json --output results.json

# CSV export
python run.py --input data/sample/charges.csv --format csv --output anomalies.csv

# Generate HTML + JSON + CSV simultaneously
python run.py --input data/sample/charges.csv --format all

# With LLM attribution report (requires API key configuration)
python run.py --input data/sample/charges.csv --format all --no-llm
```

### Run Detection (Node.js CLI Entry)

```bash
# Compile TypeScript CLI (if not yet compiled)
npx tsc

# Use his-ghost command
npx ts-node cli/index.ts --input data/sample/charges.csv --verbose
# or after compilation
./cli/index.js --input data/sample/charges.csv --verbose
```

### CLI Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `--input`, `-i` | Input charge data file (CSV/JSON) | Required |
| `--output`, `-o` | Output report path | `./output/report.html` |
| `--format`, `-f` | Output format: `html`, `json`, `csv`, `all` | `html` |
| `--threshold`, `-t` | Offset amount threshold | `1000` |
| `--min-amount` | Minimum offset amount | `500` |
| `--min-cycle-length` | Minimum cycle length | `3` |
| `--min-score` | Minimum offset score | `30` |
| `--min-ratio` | Minimum offset ratio | `0.3` |
| `--max-length` | Maximum cycle length | `8` |
| `--hospital` | Hospital name (for report title) | `某医院` |
| `--no-llm` | Disable LLM attribution report | `false` |
| `-v, --verbose` | Verbose output mode | `false` |

## Output Example

After detection completes, an HTML report is generated at `output/report.html` containing:

- **Cover and Statistics Summary**: Detection time, hospital name, total charge records, amounts involved
- **Anomaly Summary Table**: Ghost offset pattern list with type, risk level, total amount, net amount, offset ratio
- **Fund Flow Diagram**: Circular circulation paths visualized in ASCII/HTML
- **Department Association Graph**: Relationship network of departments involved in abnormal circulation
- **Attribution Analysis** (requires LLM API key configuration): LLM-generated possible cause explanations

When using `--format all`, the following are generated simultaneously:

- `report.html` — HTML visualization report
- `report.json` — Structured JSON data (containing all cycles and anomaly records)
- `report.csv` — Anomaly records CSV export (easy to import into Excel for further analysis)
- `report.md` — LLM attribution analysis report (if not disabled)

## Applicable Scenarios

- Daily audit for hospital finance department
- Disciplinary department异常收费调查
- Hospital IT department self-inspection of charge systems
- Charge compliance check before grade assessment

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
