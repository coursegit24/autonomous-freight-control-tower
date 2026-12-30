# Autonomous Freight Disruption Control Tower

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)

A **governed multi-agent + rolling-horizon Google OR-Tools dynamic dispatch prototype**, evaluated inside a stochastic regional freight disruption simulation.

> **Evaluation scope:** All quantitative results are **Measured (simulation/prototype)** from a seeded simulation with time-bounded OR-Tools search (120 ms per re-solve). Time-bounded search can return slightly different plans on machines with different speeds, so reruns may shift marginally. No live enterprise production savings are claimed.

---

## Why This Exists

Across 2025–2026, TMS and visibility vendors announced "agentic AI", while much of the commercial activity automates paperwork, alert summarization and ticketing rather than **governed re-dispatch under compounding disruptions**. Peer-reviewed research (*SVRPBench*, NeurIPS 2025) reports that two leading learned routing solvers degrade by more than 20% under distributional shift.

This repository pairs:
- **Constraint-based combinatorial optimization**: Google OR-Tools rolling-horizon Dynamic VRPTW with post-in-transit vehicle state locking, hard capacity constraints, time windows and priority-weighted SLA penalties.
- **Shadow-mode governance** with three decision states that are actually exercised in the benchmark:
  - `AUTO_COMMIT`: the shadow comparison (using the optimizer's own planning assumptions) shows a net improvement **and** driver churn is within the autonomous guardrail (at most 70% of already-assigned pending stops change vehicle).
  - `REJECT_NO_OP`: the candidate does not clear the net-improvement guardrail, so the incumbent plan is kept (prevents driver thrashing).
  - `ESCALATE_HOLD`: the candidate looks beneficial but exceeds the churn guardrail. The incumbent is held and a **pending human-approval packet** is logged. No human approval is simulated.

Every governance decision is written to a **structured JSON decision log** (`results/sample_audit_ledger.json`). It is a plain, unsigned JSON file, not a tamper-proof ledger.

### Grounded in 2025–2026 Logistics Themes

- **Gartner (March 2026):** predicts 60% of supply chain disruptions will be resolved without human intervention by 2031, with machines acting within clear outcomes, risk tolerance and human judgment.
- **NeurIPS 2025 SVRPBench:** reports that state-of-the-art RL solvers (POMO, Attention Model) degrade by >20% under distributional shift, while classical and metaheuristic methods remain robust.
- Other summit references (CSCMP EDGE 2026, MODEX 2026, TPM26) are listed in [`docs/02_industry_and_research_intelligence.md`](docs/02_industry_and_research_intelligence.md); secondary quotes there are flagged where not independently re-verified.

---

## System Architecture

![Architecture Diagram](docs/assets/01_architecture_diagram.png)

---

## Measured Simulation Results (400 Full-Shift Runs)

**4 stress regimes × 5 dispatch strategies × 20 seeds** (`101`–`120`). Means across 20 seeds. "Undel." = mean undelivered orders per shift (orders never delivered by end of shift; each carries a $350 standard / $650 express penalty inside total cost). "Changes" = mean stop-to-vehicle reassignments of already-assigned pending stops caused by committed re-plans (driver churn).

| Stress Regime | Strategy | Cost (USD) | On-Time % | Undel. | SLA Breaches | Changes |
|---|---|---:|---:|---:|---:|---:|
| **Normal Operations** (44 orders) | Static + append (weak reference) | $2,352.50 | 92.8% | 0.00 | 3.15 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $1,929.88 | 96.4% | 0.00 | 1.60 | 0.00 |
| | Rolling OR-Tools, no telemetry | $1,978.06 | 97.0% | 0.00 | 1.30 | 94.65 |
| | Rolling OR-Tools + telemetry, governance OFF | $1,901.80 | 99.2% | 0.05 | 0.30 | 79.70 |
| | **Control tower: telemetry + governance ON** | **$1,868.47** | **99.3%** | **0.00** | 0.30 | **36.45** |
| **Mid-Shift Demand Surge** (56 orders) | Static + append (weak reference) | $4,143.45 | 85.5% | 0.00 | 8.10 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $2,723.27 | 92.3% | 0.00 | 4.30 | 0.00 |
| | Rolling OR-Tools, no telemetry | $2,442.65 | 96.3% | 0.00 | 2.05 | 161.45 |
| | Rolling OR-Tools + telemetry, governance OFF | $2,433.84 | 98.6% | 0.20 | 0.60 | 173.35 |
| | **Control tower: telemetry + governance ON** | **$2,363.66** | **98.8%** | **0.00** | 0.65 | **107.00** |
| **Port/Industrial Corridor Outage** (48 orders) | Static + append (weak reference) | $3,840.69 | 79.8% | 0.00 | 9.70 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $3,172.17 | 82.3% | 0.00 | 8.50 | 0.00 |
| | Rolling OR-Tools, no telemetry | $3,085.46 | 84.2% | 0.10 | 7.50 | 134.85 |
| | Rolling OR-Tools + telemetry, governance OFF | $2,553.99 | 95.2% | 0.45 | 1.85 | 109.40 |
| | **Control tower: telemetry + governance ON** | **$2,574.17** | **95.4%** | **0.50** | 1.70 | **63.20** |
| **Compounding Crisis** (52 orders) | Static + append (weak reference) | $8,068.29 | 60.8% | 0.25 | 20.15 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $5,806.66 | 65.9% | 0.35 | 17.40 | 0.00 |
| | Rolling OR-Tools, no telemetry | $5,458.92 | 65.5% | 4.65 | 13.30 | 176.50 |
| | Rolling OR-Tools + telemetry, governance OFF | $5,012.88 | 81.9% | 6.55 | 2.85 | 153.90 |
| | **Control tower: telemetry + governance ON** | **$4,838.86** | **81.8%** | **5.55** | 3.90 | **94.80** |

![Benchmark Comparison](docs/assets/02_benchmark_comparison.png)

### What the 20-seed results actually show

- **Against the strong cheapest-insertion baseline**, the governed control tower reduces mean shift cost by **3.2%** (normal), **13.2%** (surge), **18.9%** (corridor outage) and **16.7%** (compounding crisis). Against the weak append-only reference the gaps are much larger (e.g. 43.0% in the surge), which is why the strong baseline is the fair comparison.
- **Telemetry matters most for on-time delivery.** In the corridor outage, rolling OR-Tools without telemetry reaches 84.2% on-time; the same solver with live corridor telemetry and the safety buffer reaches 95.2% (governance OFF).
- **Governance's clearest benefit is stability.** With identical telemetry, turning governance ON cuts stop-to-vehicle reassignments by **54.3%** (normal), **38.3%** (surge), **42.2%** (corridor outage) and **38.4%** (crisis), while on-time delivery stays within 0.2 percentage points of governance OFF in every regime.
- **Undelivered orders are a real trade-off.** In the compounding crisis (2 of 6 trucks break down), the governed control tower leaves **5.55 of 52 orders undelivered** on average, versus 0.35 for cheapest insertion and 0.25 for append-only. The rolling solvers drop tail stops that would otherwise cascade lateness; their cost advantage includes the $350/$650 undelivered penalties, but the service gap is real and would need spot-carrier or next-day handling.
- **Governance decisions across the 80 governed runs:** 1,036 `AUTO_COMMIT`, 789 `REJECT_NO_OP`, 78 `ESCALATE_HOLD`. The shadow check uses the optimizer's own assumptions, so it is a model-based consistency check, not independent proof that a plan is better in reality.

### Governance On/Off Ablation (same telemetry and safety buffer)

| Stress Regime | Changes, Gov OFF | Changes, Gov ON | Churn Reduction | On-Time OFF → ON | Cost OFF → ON |
|---|---:|---:|---:|---:|---:|
| Normal Operations | 79.70 | 36.45 | **54.3%** | 99.2% → 99.3% | $1,901.80 → $1,868.47 |
| Mid-Shift Demand Surge | 173.35 | 107.00 | **38.3%** | 98.6% → 98.8% | $2,433.84 → $2,363.66 |
| Port/Industrial Corridor Outage | 109.40 | 63.20 | **42.2%** | 95.2% → 95.4% | $2,553.99 → $2,574.17 |
| Compounding Crisis | 153.90 | 94.80 | **38.4%** | 81.9% → 81.8% | $5,012.88 → $4,838.86 |

### Compounding Crisis Operational Trace & Decision Log

![Disruption Timeline Trace](docs/assets/03_disruption_timeline_trace.png)

---

## Repository Structure

```text
autonomous-freight-control-tower/
├── docs/
│   ├── 01_discovery_and_selection.md
│   ├── 02_industry_and_research_intelligence.md
│   ├── 03_architecture_and_business_impact.md   # earlier 60-run / 5-seed narrative; superseded by this README's 400-run tables
│   └── assets/
├── src/
│   ├── models.py        # Orders, vehicles, disruptions, decision records & economics
│   ├── solver.py        # OR-Tools Dynamic VRPTW, append-only patcher, cheapest-insertion patcher
│   ├── agents.py        # Monitor, RiskTriage, Optimizer & shadow governance (AUTO_COMMIT / REJECT_NO_OP / ESCALATE_HOLD)
│   ├── simulator.py     # Stochastic freight disruption simulation, 5 strategies
│   ├── benchmark.py     # 400-run suite (4 regimes x 5 strategies x 20 seeds)
│   └── visualize.py     # Generates docs/assets/*.png from measured outputs
├── results/
│   ├── benchmark_results.json
│   ├── scenario_summary.csv
│   └── sample_audit_ledger.json   # Structured JSON decision log (Compounding Crisis, seed 101)
├── tests/test_control_tower.py
├── .github/workflows/ci.yml
├── LICENSE
├── requirements.txt
└── run_demo.sh
```

---

## Quickstart & Reproduction

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash run_demo.sh
```

`run_demo.sh` runs `pytest`, the 400-run benchmark (parallel across CPU cores, about 2 minutes on 8 cores) and regenerates the three visuals.

---

## License

MIT. See [`LICENSE`](LICENSE).
