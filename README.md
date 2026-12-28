# Autonomous Freight Disruption Control Tower

A **governed multi-agent + rolling-horizon Google OR-Tools dynamic dispatch system** evaluated inside a stochastic regional freight disruption digital twin.

> **Evaluation Scope:** All quantitative results in this repository are **Measured (simulation/prototype)** across 60 deterministic 9-hour regional freight shift simulations. No live enterprise production savings are claimed.

---

## Why This Exists

Throughout 2025–2026, major TMS and supply chain visibility vendors announced "agentic AI." Yet independent 2026 market reviews show most commercial agents automate surrounding paperwork and ticketing workflows rather than **governed, mathematically optimal dispatch decisions under compounding disruptions**. Meanwhile, peer-reviewed research (*SVRPBench*, NeurIPS 2025) demonstrated that pure end-to-end RL routing models degrade by >20% under realistic stochastic shift (time-dependent congestion, log-normal delays, probabilistic incidents), whereas classical/metaheuristic solvers remain robust.

This repository implements a **Hybrid Neuro-Symbolic Control Tower** that pairs:
- **Deterministic Combinatorial Optimization** (Google OR-Tools rolling-horizon Dynamic VRPTW with exact post-in-transit vehicle state locking, hard capacity/time-window constraints, and priority-weighted SLA penalties), with
- **Scoped Multi-Agent Governance** (Monitor Agent → Risk Triage Agent → Optimizer Agent → Counterfactual Shadow-Sandbox Governance Agent enforcing explicit `L1 / L2 / L3 / NO_OP` autonomy tiers and writing an immutable decision audit ledger).

---

### Grounded in 2025–2026 Logistics Summit Themes

This prototype directly addresses the top execution gaps raised across major 2025–2026 supply chain conferences (verified sources in [`docs/02_industry_and_research_intelligence.md`](docs/02_industry_and_research_intelligence.md)):
- **Gartner Supply Chain Symposium/Xpo 2026:** Predicts 60% of supply chain disruptions will be resolved without human intervention by 2031, requiring operating models where intelligent machines act within **clear outcomes, risk tolerance, and human judgment**.
- **CSCMP EDGE 2026 (Nashville):** Highlighted that **"the clock speed of disruption has changed"**—AI only delivers value when **decision rights and planning cadence** match disruption velocity.
- **MODEX 2026 & Year-End 2026 Reviews (Logistics Viewpoints / TPM26):** Point automation and alert-summarization AI are mature, but the **real-time coordination and governed execution layer** connecting intelligence to measurable P&L outcomes under port/corridor shocks remains missing.

---

## System Architecture

![Architecture Diagram](docs/assets/01_architecture_diagram.png)

---

## Measured Simulation Results (60 Full-Shift Runs)

Evaluated across **4 operational stress regimes × 3 dispatch strategies × 5 deterministic seeds** (`101, 202, 303, 404, 505`):

![Benchmark Comparison](docs/assets/02_benchmark_comparison.png)

| Stress Regime | Baseline (Static + Greedy) | Tier 1 (Rolling OR-Tools) | Tier 2 (Governed Control Tower) | Tier 2 vs. Baseline |
|---|---:|---:|---:|---:|
| **Normal Operations** | $2,480.48 (90.5% OT) | $1,894.43 (97.7% OT) | **$1,881.06 (98.6% OT)** | **-24.2% cost / +8.1 pp OT** |
| **Mid-Shift Demand Surge** | $4,415.18 (84.6% OT) | $2,438.74 (95.7% OT) | **$2,327.80 (97.1% OT)** | **-47.3% cost / +12.5 pp OT** |
| **Port/Industrial Corridor Outage** | $4,105.00 (78.3% OT) | $2,851.40 (85.8% OT) | **$2,603.94 (95.0% OT)** | **-36.6% cost / +16.7 pp OT** |
| **Compounding Crisis** (2 outages + 2 breakdowns + surge) | $8,694.38 (58.5% OT) | $6,093.23 (64.6% OT) | **$4,573.13 (83.8% OT)** | **-47.4% cost / +25.3 pp OT** |

*Average CPU re-optimization latency: **~246 ms** per decision epoch/event (8-vCPU Linux box, no GPU required).*

### Compounding Crisis Operational Trace & Governance Ledger

![Disruption Timeline Trace](docs/assets/03_disruption_timeline_trace.png)

---

## Repository Structure

```text
autonomous-freight-control-tower/
├── docs/
│   ├── 01_discovery_and_selection.md          # 10 verified opportunities + 13-criteria weighted scoring
│   ├── 02_industry_and_research_intelligence.md # Verified 2026 TMS vendor & NeurIPS/EURO research analysis
│   ├── 03_architecture_and_business_impact.md # Full architecture, measured tables, trade-offs & roadmap
│   └── assets/                                # Generated engineering PNG visuals
├── src/
│   ├── models.py                              # Orders, vehicles, disruptions, audit records & economics
│   ├── solver.py                              # Google OR-Tools Dynamic VRPTW + baseline greedy patcher
│   ├── agents.py                              # Monitor, RiskTriage, Optimizer & L1/L2/L3 Governance agents
│   ├── simulator.py                           # Stochastic freight disruption digital twin
│   ├── benchmark.py                           # 60-run deterministic multi-scenario validation suite
│   └── visualize.py                           # Generates docs/assets/*.png directly from measured outputs
├── results/
│   ├── benchmark_results.json                 # Full 60-run measured metrics & timelines
│   ├── scenario_summary.csv                   # Aggregated mean/std metrics by scenario & strategy
│   └── sample_audit_ledger.json               # Full decision audit ledger (Compounding Crisis, Seed 101)
├── tests/
│   └── test_control_tower.py                  # Automated pytest verification suite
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

`run_demo.sh` executes the `pytest` verification suite, runs the 60-shift benchmark, and regenerates all three visuals in `docs/assets/`.

---

## Documentation

- [Opportunity Discovery & 13-Criteria Selection](docs/01_discovery_and_selection.md)
- [Industry, Competitive & Research Intelligence](docs/02_industry_and_research_intelligence.md)
- [Architecture, Measured Results & Enterprise Roadmap](docs/03_architecture_and_business_impact.md)
