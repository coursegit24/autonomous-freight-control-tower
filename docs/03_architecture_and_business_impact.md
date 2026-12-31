# Technical Architecture, Measured Results & Enterprise Business Implications

**Evaluation Classification:** All quantitative results in Sections 2 and 3 are **Measured (simulation/prototype)** from the 400-run benchmark (4 stress regimes × 5 strategies × 20 seeds, `101`–`120`) and a separate 400-run governance threshold sweep, both recorded in [`../results/`](../results/). The simulation is seeded, and the OR-Tools search is time-bounded (120 ms per re-solve), so reruns can shift marginally with machine speed and load. Enterprise operating-model implications in Section 5 are **Conceptual / Estimated, not measured in live production**.

This document replaces the earlier 60-run / 5-seed narrative and its retired tier labels. The governance states used throughout are the three that the code actually exercises: `AUTO_COMMIT`, `REJECT_NO_OP` and `ESCALATE_HOLD`.

---

## 1. Hybrid Optimization-and-Policy Architecture

![Autonomous Freight Disruption Control Tower Architecture](assets/01_architecture_diagram.png)

Rather than asking an LLM or pure RL policy to invent multi-stop truck routes (NeurIPS 2025 *SVRPBench* reports that two leading learned routing solvers lose more than 20% under distributional shift), this architecture separates **telemetry sensing and policy governance** from **constraint-based combinatorial optimization**:

1. **Stochastic Freight Disruption Simulation (`src/simulator.py`):** A 50×50 km metropolitan network with 4 named freight corridors (NE Industrial, SE Port/Intermodal, NW Commercial, SW Suburban), time-of-day congestion, log-normal leg travel-time noise, mid-shift rush orders, corridor blockages and vehicle breakdowns. Instances are generated from a seeded RNG, so each seed is reproducible.
2. **Monitor Agent (`src/agents.py`):** Computes an exponential moving average of realized vs. nominal travel-time ratios per corridor and ingests corridor outage and breakdown triggers.
3. **Risk Triage Agent (`src/agents.py`):** Converts telemetry into corridor risk multipliers and a proactive safety buffer (1.08×–1.18×) for express and tight-window stops.
4. **Optimizer Agent (`src/solver.py`):** Runs Google OR-Tools Guided Local Search on a rolling-horizon Dynamic VRPTW with post-in-transit vehicle state locking (`x, y, ready_time, remaining_capacity`), hard capacity and time-window constraints, and priority-weighted soft SLA penalties. In the benchmark the mean recorded solve time is about 123–129 ms for the rolling strategies, against a 120 ms solver time limit per re-solve.
5. **Governance Policy Agent (`src/agents.py`):** Compares every candidate re-dispatch with the incumbent route plan in a shadow check that uses the optimizer's own planning assumptions, then applies one of three states:
   - **`AUTO_COMMIT`:** the candidate is beneficial (it serves more orders, saves at least $20 in projected cost, or reduces projected SLA breaches at a projected cost increase of no more than $30) **and** moves at most 70% of already-assigned pending stops to a different vehicle.
   - **`REJECT_NO_OP`:** the candidate does not clear the benefit guardrail; the incumbent plan is kept.
   - **`ESCALATE_HOLD`:** the candidate is beneficial but exceeds the 70% churn guardrail. The incumbent plan is kept and a pending human-approval packet is logged. No human approval is simulated, so held plans stay held.
6. **Structured JSON Decision Log (`results/sample_audit_ledger.json`):** Records timestamp, trigger, affected corridors, decision state, incumbent vs. candidate projected cost and breaches, churn ratio, solve latency and rationale for every governance decision. It is a plain, unsigned JSON file.

The two comparison baselines are **static + append** (new or stranded orders are appended to the end of a route; a weak reference) and **static + cheapest insertion** (new or stranded orders are inserted at the cheapest feasible position; the strong operational baseline). The ablations **rolling OR-Tools, no telemetry** and **rolling OR-Tools + telemetry, governance OFF** separate the effects of re-optimization, telemetry and governance.

---

## 2. Measured Simulation Benchmark (400 Full-Shift Runs)

Means across 20 seeds. "Undelivered" = orders never delivered by the end of the shift. "Changes" = stop-to-vehicle reassignments of already-assigned pending stops caused by committed re-plans. "Per truck" = Changes ÷ 6 (the fleet size at shift start; in the compounding crisis 2 of the 6 trucks break down mid-shift).

![Measured Simulation Benchmark](assets/02_benchmark_comparison.png)

| Stress Regime | Strategy | Mean Cost (USD) | Cost vs. Cheapest Insertion | On-Time (%) | SLA Breaches | Undelivered | Changes | Per truck |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Normal Operations** (44 orders) | Static + append | $2,261.33 | -17.5% | 93.2% | 3.00 | 0.00 | 0.00 | 0.00 |
| | Static + cheapest insertion | $1,925.13 | — | 96.7% | 1.45 | 0.00 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $1,978.30 | -2.8% | 96.9% | 1.35 | 0.00 | 93.55 | 15.59 |
| | Rolling OR-Tools + telemetry, governance OFF | $1,903.92 | +1.1% | 99.2% | 0.30 | 0.05 | 81.90 | 13.65 |
| | **Control tower: telemetry + governance ON** | **$1,853.86** | **+3.7%** | **99.7%** | 0.15 | 0.00 | **35.25** | **5.88** |
| **Mid-Shift Demand Surge** (56 orders) | Static + append | $4,143.45 | -52.2% | 85.5% | 8.10 | 0.00 | 0.00 | 0.00 |
| | Static + cheapest insertion | $2,723.27 | — | 92.3% | 4.30 | 0.00 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $2,444.65 | +10.2% | 95.9% | 2.30 | 0.00 | 155.00 | 25.83 |
| | Rolling OR-Tools + telemetry, governance OFF | $2,442.77 | +10.3% | 98.5% | 0.65 | 0.20 | 170.70 | 28.45 |
| | **Control tower: telemetry + governance ON** | **$2,348.36** | **+13.8%** | **98.9%** | 0.60 | 0.00 | **110.90** | **18.48** |
| **Port/Industrial Corridor Outage** (48 orders) | Static + append | $3,879.95 | -20.0% | 80.0% | 9.60 | 0.00 | 0.00 | 0.00 |
| | Static + cheapest insertion | $3,232.38 | — | 81.9% | 8.70 | 0.00 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $3,082.97 | +4.6% | 84.1% | 7.55 | 0.10 | 130.60 | 21.77 |
| | Rolling OR-Tools + telemetry, governance OFF | $2,553.99 | +21.0% | 95.2% | 1.85 | 0.45 | 109.30 | 18.22 |
| | **Control tower: telemetry + governance ON** | **$2,563.60** | **+20.7%** | **95.6%** | 1.60 | 0.50 | **62.20** | **10.37** |
| **Compounding Crisis** (52 orders, 2 outages, 2 breakdowns) | Static + append | $8,092.64 | -41.0% | 60.9% | 20.10 | 0.25 | 0.00 | 0.00 |
| | Static + cheapest insertion | $5,737.99 | — | 65.8% | 17.70 | 0.10 | 0.00 | 0.00 |
| | Rolling OR-Tools, no telemetry | $5,478.33 | +4.5% | 65.9% | 13.00 | 4.75 | 173.95 | 28.99 |
| | Rolling OR-Tools + telemetry, governance OFF | $5,009.94 | +12.7% | 82.2% | 2.70 | 6.55 | 152.75 | 25.46 |
| | **Control tower: telemetry + governance ON** | **$4,586.50** | **+20.1%** | **82.3%** | 4.05 | 5.15 | **98.85** | **16.47** |

"Cost vs. Cheapest Insertion" is the cost reduction relative to the strong baseline (positive = cheaper).

### Governance On/Off Ablation (same telemetry and safety buffer)

| Stress Regime | Changes OFF → ON | Per truck OFF → ON | Churn Reduction | On-Time OFF → ON | Cost OFF → ON |
|---|---:|---:|---:|---:|---:|
| Normal Operations | 81.90 → 35.25 | 13.65 → 5.88 | **57.0%** | 99.2% → 99.7% | $1,903.92 → $1,853.86 |
| Mid-Shift Demand Surge | 170.70 → 110.90 | 28.45 → 18.48 | **35.0%** | 98.5% → 98.9% | $2,442.77 → $2,348.36 |
| Port/Industrial Corridor Outage | 109.30 → 62.20 | 18.22 → 10.37 | **43.1%** | 95.2% → 95.6% | $2,553.99 → $2,563.60 |
| Compounding Crisis | 152.75 → 98.85 | 25.46 → 16.47 | **35.3%** | 82.2% → 82.3% | $5,009.94 → $4,586.50 |

Across the 80 governed runs the decision log records 1,050 `AUTO_COMMIT`, 774 `REJECT_NO_OP` and 77 `ESCALATE_HOLD` decisions.

### Reading the results

- Against the strong cheapest-insertion baseline, the governed control tower lowers mean shift cost by 3.7% (normal), 13.8% (surge), 20.7% (corridor outage) and 20.1% (compounding crisis). The weak append-only reference overstates the advantage (for example 43.3% in the surge).
- Live corridor telemetry drives most of the on-time gain in the disruption regimes: in the corridor outage, rolling OR-Tools without telemetry reaches 84.1% on-time, and with telemetry 95.2%.
- Governance mainly buys stability: 35–57% fewer stop reassignments than the same solver and telemetry with governance OFF, with on-time delivery within 0.5 percentage points.
- Even with governance, drivers still see change: the governed control tower averages 5.9 (normal), 18.5 (surge), 10.4 (outage) and 16.5 (crisis) stop reassignments per truck per shift.

### Compounding Crisis: 20-Seed Mean Trace

![Compounding Crisis 20-Seed Mean Trace](assets/03_disruption_timeline_trace.png)

The upper panel plots mean cumulative SLA breaches across all 20 compounding-crisis seeds with ±1 SD shading; the lower panel shows the governed control tower's mean governance decisions per 30-minute bin over the same seeds (mean 16.30 `AUTO_COMMIT`, 14.40 `REJECT_NO_OP` and 0.80 `ESCALATE_HOLD` per shift).

---

## 3. Governance Threshold Sensitivity (400-Run Sweep)

`src/threshold_sweep.py` runs governance OFF and four governed settings across all 4 regimes and the same 20 seeds. Stricter settings raise the minimum projected savings and lower the autonomous churn cap. Because held escalations are never approved in the simulation, stricter settings leave more plans on the incumbent routes.

![Governance Threshold Sweep](assets/04_governance_threshold_sweep.png)

| Stress Regime | Configuration | Mean Cost (USD) | On-Time (%) | Undelivered | Changes | Per truck | Auto | Reject | Held |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Normal Operations** | Governance OFF | $1,886.63 | 99.4% | 0.05 | 78.30 | 13.05 | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $1,865.11 | 99.8% | 0.00 | 43.25 | 7.21 | 8.40 | 6.00 | 0.65 |
| | Default ($20 / 70%) | $1,857.04 | 99.6% | 0.00 | 34.95 | 5.83 | 7.05 | 7.15 | 0.65 |
| | Strict ($60 / 45%) | $1,893.72 | 99.4% | 0.05 | 18.40 | 3.07 | 4.55 | 8.40 | 2.45 |
| | Very strict ($120 / 25%) | $2,133.78 | 97.3% | 0.55 | 3.65 | 0.61 | 3.20 | 8.75 | 4.85 |
| **Mid-Shift Demand Surge** | Governance OFF | $2,421.68 | 98.7% | 0.15 | 169.25 | 28.21 | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $2,376.58 | 98.8% | 0.05 | 129.35 | 21.56 | 18.85 | 7.50 | 0.80 |
| | Default ($20 / 70%) | $2,348.21 | 98.9% | 0.00 | 112.70 | 18.78 | 17.60 | 7.45 | 1.75 |
| | Strict ($60 / 45%) | $2,463.11 | 98.1% | 0.15 | 58.05 | 9.67 | 13.10 | 8.15 | 6.20 |
| | Very strict ($120 / 25%) | $3,254.09 | 95.2% | 1.65 | 15.60 | 2.60 | 7.40 | 7.40 | 14.25 |
| **Port/Industrial Corridor Outage** | Governance OFF | $2,632.18 | 94.0% | 0.60 | 109.55 | 18.26 | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $2,532.29 | 95.6% | 0.45 | 70.20 | 11.70 | 12.35 | 9.10 | 0.10 |
| | Default ($20 / 70%) | $2,558.68 | 95.6% | 0.50 | 64.25 | 10.71 | 11.50 | 9.70 | 0.70 |
| | Strict ($60 / 45%) | $2,998.29 | 92.8% | 1.40 | 31.00 | 5.17 | 8.20 | 11.05 | 4.95 |
| | Very strict ($120 / 25%) | $4,351.60 | 84.0% | 3.85 | 5.60 | 0.93 | 3.15 | 9.55 | 12.80 |
| **Compounding Crisis** | Governance OFF | $5,000.54 | 82.3% | 6.55 | 153.00 | 25.50 | 0.00 | 0.00 | 0.00 |
| | Loose ($5 / 90%) | $4,703.25 | 82.2% | 5.35 | 106.00 | 17.67 | 16.90 | 14.55 | 0.05 |
| | Default ($20 / 70%) | $4,537.84 | 83.1% | 4.95 | 95.05 | 15.84 | 16.20 | 14.75 | 0.55 |
| | Strict ($60 / 45%) | $5,478.50 | 78.4% | 6.85 | 47.65 | 7.94 | 11.40 | 13.75 | 6.35 |
| | Very strict ($120 / 25%) | $6,430.55 | 76.4% | 8.20 | 12.25 | 2.04 | 6.45 | 11.00 | 14.05 |

**Takeaway:** Default sits near the knee of the churn vs. on-time trade-off. Loose does not improve on-time delivery meaningfully over Default but adds churn. Strict roughly halves per-truck reassignments again, but costs 2.8 percentage points of on-time delivery in the corridor outage (95.6% → 92.8%) and 4.7 points in the compounding crisis (83.1% → 78.4%), while held escalations rise to roughly 5–6 per shift. Very strict removes most churn and gives back much of the on-time gain. These stricter rows measure the cost of holding plans without a human decision; a staffed escalation desk that approves good held plans could recover part of that loss, which this prototype does not simulate. The sweep is a separate run from the benchmark in Section 2, so its Default and OFF rows differ slightly from Section 2 because of time-bounded search.

---

## 4. Transparent Trade-Offs & Known Limitations

1. **Undelivered orders vs. late delivery:** In the compounding crisis, the governed control tower leaves **5.15 of 52 orders undelivered** on average, compared with 0.10 for cheapest insertion and 0.25 for append-only, which deliver almost everything but late (17.70 and 20.10 SLA breaches). The rolling solvers drop tail stops that would otherwise cascade lateness. In real operations, undelivered orders would need spot-carrier tendering or next-day handling, and the cost comparison includes the $350/$650 undelivered penalties.
2. **Model-based shadow check:** The governance check evaluates plans under the optimizer's own assumptions; it is not an independent measure of real-world outcomes.
3. **Rerun variability:** Time-bounded OR-Tools search can return different plans on machines with different speed or load. Repeated 400-run reruns on the development machine moved some mean costs by up to a few percent.
4. **Simulation-only assumptions:** Economic parameters ($1.85/km, $0.65/min, $45 SLA breach base + $1.50/min, $350–$650 undelivered penalty) and blended Euclidean-Manhattan road distances represent a regional freight prototype, not a calibrated production TMS deployment.
5. **Not yet modeled:** Hours-of-Service regulations, multi-compartment temperature zones, real road-network routing engines (OSRM/Valhalla), human dispatcher responses to held escalations, and live carrier EDI/API webhooks.

---

## 5. Conceptual Enterprise Implications & Roadmap (Estimated, Not Measured)

- **Operating Model Shift:** Moves dispatch teams from reactive manual route patching toward **exception governance**: setting the benefit and churn thresholds, reviewing shadow-check comparisons, and deciding held escalations.
- **Enterprise Rollout Path (90-Day Pilot Blueprint):**
  1. *Phase 1 (Shadow Mode, Weeks 1–4):* Mirror live TMS/telematics feeds into the control tower without committing any re-dispatch; compare shadow recommendations with dispatcher outcomes.
  2. *Phase 2 (Scoped Auto-Commit on One Region, Weeks 5–8):* Allow `AUTO_COMMIT` for bounded rush-order insertions and single-lane delays, keep high-churn candidates as `ESCALATE_HOLD` for dispatcher decision, and keep rollback available.
  3. *Phase 3 (Multi-Depot & Spot-Tender Integration, Weeks 9–12):* Connect undelivered-order outputs to carrier spot-bidding and customer ETA notification APIs.
