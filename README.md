# Autonomous Freight Disruption Control Tower

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)

A **governed multi-agent + rolling-horizon Google OR-Tools dynamic dispatch prototype**, evaluated inside a stochastic regional freight disruption simulation.

> **Evaluation scope:** All quantitative results are **Measured (simulation/prototype)** from a seeded simulation with time-bounded OR-Tools search (120 ms per re-solve). Time-bounded search can return slightly different plans depending on machine speed and load, so reruns shift marginally (in repeated 400-run reruns on this machine, mean shift cost moved by up to a few percent for some strategy/regime pairs). No live enterprise production savings are claimed.

---

## Why This Exists

Across 2025–2026, TMS and visibility vendors announced "agentic AI", while much of the commercial activity automates paperwork, alert summarization and ticketing rather than **governed re-dispatch under compounding disruptions**. Peer-reviewed research (*SVRPBench*, NeurIPS 2025) reports that two leading learned routing solvers degrade by more than 20% under distributional shift.

This repository pairs:
- **Constraint-based combinatorial optimization**: Google OR-Tools rolling-horizon Dynamic VRPTW with post-in-transit vehicle state locking, hard capacity constraints, time windows and priority-weighted SLA penalties.
- **Shadow-mode governance** with three decision states that are actually exercised in the benchmark:
  - `AUTO_COMMIT`: the shadow comparison (using the optimizer's own planning assumptions) shows a net improvement **and** driver churn is within the autonomous guardrail (at most 70% of already-assigned pending stops change vehicle).
  - `REJECT_NO_OP`: the candidate does not clear the net-improvement guardrail, so the incumbent plan is kept (prevents driver thrashing).
  - `ESCALATE_HOLD`: the candidate looks beneficial but exceeds the churn guardrail. The incumbent is held and a **pending human-approval packet** is logged. No human approval is simulated, so a held plan stays held.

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

**4 stress regimes × 5 dispatch strategies × 20 seeds** (`101`–`120`). Means across 20 seeds. "Undel." = mean undelivered orders per shift (orders never delivered by end of shift; each carries a $350 standard / $650 express penalty inside total cost). "Changes" = mean stop-to-vehicle reassignments of already-assigned pending stops caused by committed re-plans (driver churn). "Per truck" = Changes divided by the 6 trucks the fleet starts the shift with (in the compounding crisis, 2 of those 6 break down mid-shift).

| Stress Regime | Strategy | Cost (USD) | On-Time % | Undel. | SLA Breaches | Changes | Per truck |
|---|---|---:|---:|---:|---:|---:|---:|
| **Normal Operations** (44 orders) | Static + append (weak reference) | $2,261.33 | 93.2% | 0.00 | 3.00 | 0.00 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $1,925.13 | 96.7% | 0.00 | 1.45 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $1,978.30 | 96.9% | 0.00 | 1.35 | 93.55 | 15.59 |
| | Rolling OR-Tools + telemetry, governance OFF | $1,903.92 | 99.2% | 0.05 | 0.30 | 81.90 | 13.65 |
| | **Control tower: telemetry + governance ON** | **$1,853.86** | **99.7%** | **0.00** | 0.15 | **35.25** | **5.88** |
| **Mid-Shift Demand Surge** (56 orders) | Static + append (weak reference) | $4,143.45 | 85.5% | 0.00 | 8.10 | 0.00 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $2,723.27 | 92.3% | 0.00 | 4.30 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $2,444.65 | 95.9% | 0.00 | 2.30 | 155.00 | 25.83 |
| | Rolling OR-Tools + telemetry, governance OFF | $2,442.77 | 98.5% | 0.20 | 0.65 | 170.70 | 28.45 |
| | **Control tower: telemetry + governance ON** | **$2,348.36** | **98.9%** | **0.00** | 0.60 | **110.90** | **18.48** |
| **Port/Industrial Corridor Outage** (48 orders) | Static + append (weak reference) | $3,879.95 | 80.0% | 0.00 | 9.60 | 0.00 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $3,232.38 | 81.9% | 0.00 | 8.70 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $3,082.97 | 84.1% | 0.10 | 7.55 | 130.60 | 21.77 |
| | Rolling OR-Tools + telemetry, governance OFF | $2,553.99 | 95.2% | 0.45 | 1.85 | 109.30 | 18.22 |
| | **Control tower: telemetry + governance ON** | **$2,563.60** | **95.6%** | **0.50** | 1.60 | **62.20** | **10.37** |
| **Compounding Crisis** (52 orders) | Static + append (weak reference) | $8,092.64 | 60.9% | 0.25 | 20.10 | 0.00 | 0.00 |
| | Static + cheapest insertion (strong baseline) | $5,737.99 | 65.8% | 0.10 | 17.70 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $5,478.33 | 65.9% | 4.75 | 13.00 | 173.95 | 28.99 |
| | Rolling OR-Tools + telemetry, governance OFF | $5,009.94 | 82.2% | 6.55 | 2.70 | 152.75 | 25.46 |
| | **Control tower: telemetry + governance ON** | **$4,586.50** | **82.3%** | **5.15** | 4.05 | **98.85** | **16.47** |

The static strategies only patch new or stranded orders into existing routes, so they never move an already-assigned stop to another truck; their change counts are 0 by construction.

![Benchmark Comparison](docs/assets/02_benchmark_comparison.png)

### What the 20-seed results actually show

- **Against the strong cheapest-insertion baseline**, the governed control tower reduces mean shift cost by **3.7%** (normal), **13.8%** (surge), **20.7%** (corridor outage) and **20.1%** (compounding crisis), and raises on-time delivery by **3.0**, **6.6**, **13.8** and **16.5** percentage points. Against the weak append-only reference the gaps are much larger (e.g. 43.3% cost reduction in the surge), which is why the strong baseline is the fair comparison.
- **Telemetry matters most for on-time delivery.** In the corridor outage, rolling OR-Tools without telemetry reaches 84.1% on-time; the same solver with live corridor telemetry and the safety buffer reaches 95.2% (governance OFF).
- **Governance's clearest benefit is stability.** With identical telemetry, turning governance ON cuts stop-to-vehicle reassignments by **57.0%** (normal, 13.65 → 5.88 per truck), **35.0%** (surge, 28.45 → 18.48), **43.1%** (corridor outage, 18.22 → 10.37) and **35.3%** (crisis, 25.46 → 16.47), while on-time delivery stays within 0.5 percentage points of governance OFF in every regime.
- **Undelivered orders are a real trade-off.** In the compounding crisis (2 of 6 trucks break down), the governed control tower leaves **5.15 of 52 orders undelivered** on average, versus 0.10 for cheapest insertion and 0.25 for append-only. The rolling solvers drop tail stops that would otherwise cascade lateness; their cost advantage includes the $350/$650 undelivered penalties, but the service gap is real and would need spot-carrier or next-day handling.
- **Governance decisions across the 80 governed runs:** 1,050 `AUTO_COMMIT`, 774 `REJECT_NO_OP`, 77 `ESCALATE_HOLD`. The shadow check uses the optimizer's own assumptions, so it is a model-based consistency check, not independent proof that a plan is better in reality.

### Governance On/Off Ablation (same telemetry and safety buffer)

| Stress Regime | Changes, Gov OFF | Changes, Gov ON | Per truck, OFF → ON | Churn Reduction | On-Time OFF → ON | Cost OFF → ON |
|---|---:|---:|---:|---:|---:|---:|
| Normal Operations | 81.90 | 35.25 | 13.65 → 5.88 | **57.0%** | 99.2% → 99.7% | $1,903.92 → $1,853.86 |
| Mid-Shift Demand Surge | 170.70 | 110.90 | 28.45 → 18.48 | **35.0%** | 98.5% → 98.9% | $2,442.77 → $2,348.36 |
| Port/Industrial Corridor Outage | 109.30 | 62.20 | 18.22 → 10.37 | **43.1%** | 95.2% → 95.6% | $2,553.99 → $2,563.60 |
| Compounding Crisis | 152.75 | 98.85 | 25.46 → 16.47 | **35.3%** | 82.2% → 82.3% | $5,009.94 → $4,586.50 |

### Governance Threshold Sensitivity (separate 400-run sweep, 20 seeds per point)

`src/threshold_sweep.py` varies the two governance knobs: the minimum projected shadow savings for a candidate to count as beneficial (default $20) and the autonomous churn guardrail (default 70% of already-assigned pending stops). Held escalations are never approved in this simulation, so stricter settings mean more plans stay on the incumbent routes. Full output: [`results/governance_threshold_sweep.csv`](results/governance_threshold_sweep.csv).

| Stress Regime | Configuration | Cost (USD) | On-Time % | Undel. | Changes | Per truck | Churn cut vs OFF | Auto | Reject | Held |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Normal Operations** | Governance OFF | $1,886.63 | 99.4% | 0.05 | 78.30 | 13.05 | — | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $1,865.11 | 99.8% | 0.00 | 43.25 | 7.21 | 44.8% | 8.40 | 6.00 | 0.65 |
| | Default ($20 / 70%) | $1,857.04 | 99.6% | 0.00 | 34.95 | 5.83 | 55.4% | 7.05 | 7.15 | 0.65 |
| | Strict ($60 / 45%) | $1,893.72 | 99.4% | 0.05 | 18.40 | 3.07 | 76.5% | 4.55 | 8.40 | 2.45 |
| | Very strict ($120 / 25%) | $2,133.78 | 97.3% | 0.55 | 3.65 | 0.61 | 95.3% | 3.20 | 8.75 | 4.85 |
| **Mid-Shift Demand Surge** | Governance OFF | $2,421.68 | 98.7% | 0.15 | 169.25 | 28.21 | — | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $2,376.58 | 98.8% | 0.05 | 129.35 | 21.56 | 23.6% | 18.85 | 7.50 | 0.80 |
| | Default ($20 / 70%) | $2,348.21 | 98.9% | 0.00 | 112.70 | 18.78 | 33.4% | 17.60 | 7.45 | 1.75 |
| | Strict ($60 / 45%) | $2,463.11 | 98.1% | 0.15 | 58.05 | 9.67 | 65.7% | 13.10 | 8.15 | 6.20 |
| | Very strict ($120 / 25%) | $3,254.09 | 95.2% | 1.65 | 15.60 | 2.60 | 90.8% | 7.40 | 7.40 | 14.25 |
| **Port/Industrial Corridor Outage** | Governance OFF | $2,632.18 | 94.0% | 0.60 | 109.55 | 18.26 | — | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $2,532.29 | 95.6% | 0.45 | 70.20 | 11.70 | 35.9% | 12.35 | 9.10 | 0.10 |
| | Default ($20 / 70%) | $2,558.68 | 95.6% | 0.50 | 64.25 | 10.71 | 41.4% | 11.50 | 9.70 | 0.70 |
| | Strict ($60 / 45%) | $2,998.29 | 92.8% | 1.40 | 31.00 | 5.17 | 71.7% | 8.20 | 11.05 | 4.95 |
| | Very strict ($120 / 25%) | $4,351.60 | 84.0% | 3.85 | 5.60 | 0.93 | 94.9% | 3.15 | 9.55 | 12.80 |
| **Compounding Crisis** | Governance OFF | $5,000.54 | 82.3% | 6.55 | 153.00 | 25.50 | — | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $4,703.25 | 82.2% | 5.35 | 106.00 | 17.67 | 30.7% | 16.90 | 14.55 | 0.05 |
| | Default ($20 / 70%) | $4,537.84 | 83.1% | 4.95 | 95.05 | 15.84 | 37.9% | 16.20 | 14.75 | 0.55 |
| | Strict ($60 / 45%) | $5,478.50 | 78.4% | 6.85 | 47.65 | 7.94 | 68.9% | 11.40 | 13.75 | 6.35 |
| | Very strict ($120 / 25%) | $6,430.55 | 76.4% | 8.20 | 12.25 | 2.04 | 92.0% | 6.45 | 11.00 | 14.05 |

![Governance Threshold Sweep](docs/assets/04_governance_threshold_sweep.png)

**Takeaway:** the default thresholds sit near the knee of the trade-off. Loose buys little or nothing on on-time delivery (within about 0.3 pp of default) while adding churn. Tightening to Strict cuts per-truck reassignments roughly in half again, but in the disruption regimes it costs on-time delivery: 95.6% → 92.8% in the corridor outage and 83.1% → 78.4% in the compounding crisis, with held escalations rising from under 1 to about 5–6 per shift. Very strict removes most churn but gives back much of the on-time gain over the cheapest-insertion baseline. Because held escalations are not approved by a simulated human, these stricter rows understate what a staffed escalation desk could recover; they show the cost of holding plans, not of human review. The sweep is a separate run from the main benchmark, so its Default and OFF rows differ slightly from the main table because of time-bounded search.

### Compounding Crisis: 20-Seed Mean Trace & Governance Decisions

![Disruption Timeline Trace](docs/assets/03_disruption_timeline_trace.png)

The top panel shows mean cumulative SLA breaches across all 20 compounding-crisis seeds, with ±1 SD shading. The lower panel shows the governed control tower's mean governance decisions per 30-minute bin across the same 20 seeds.

---

## Repository Structure

```text
autonomous-freight-control-tower/
├── docs/
│   ├── 01_discovery_and_selection.md
│   ├── 02_industry_and_research_intelligence.md
│   ├── 03_architecture_and_business_impact.md   # architecture, 400-run results, threshold sweep, limitations
│   └── assets/
├── src/
│   ├── models.py           # Orders, vehicles, disruptions, decision records & economics
│   ├── solver.py           # OR-Tools Dynamic VRPTW, append-only patcher, cheapest-insertion patcher
│   ├── agents.py           # Monitor, RiskTriage, Optimizer & shadow governance (AUTO_COMMIT / REJECT_NO_OP / ESCALATE_HOLD)
│   ├── simulator.py        # Stochastic freight disruption simulation, 5 strategies
│   ├── benchmark.py        # 400-run suite (4 regimes x 5 strategies x 20 seeds)
│   ├── threshold_sweep.py  # Governance threshold sweep (OFF, loose, default, strict, very strict)
│   └── visualize.py        # Generates docs/assets/*.png from measured outputs
├── results/
│   ├── benchmark_results.json
│   ├── scenario_summary.csv
│   ├── governance_threshold_sweep.csv
│   ├── governance_threshold_sweep.json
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

`run_demo.sh` runs `pytest`, the 400-run benchmark (parallel across CPU cores, about 2 minutes on 8 cores), the governance threshold sweep and regenerates the visuals.

---

## License

MIT. See [`LICENSE`](LICENSE).
