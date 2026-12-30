# Technical Architecture, Measured Results & Enterprise Business Implications

> **Superseded (Dec 30, 2026):** This document describes the earlier 60-run / 5-seed evaluation and its `L1 / L2 / L3` tier labels, which were retired because `L2` never fired and `L1` was auto-approved in code. The current evaluation is the 400-run / 20-seed, five-strategy benchmark in [`../README.md`](../README.md), with honest governance states `AUTO_COMMIT`, `REJECT_NO_OP` and `ESCALATE_HOLD`. Where this document says "deterministic", read "seeded simulation with time-bounded OR-Tools search"; where it says "immutable ledger", read "structured JSON decision log".


**Evaluation Classification:** All quantitative results in Section 2 are **Measured (simulation/prototype)** across 60 deterministic 9-hour regional freight shift runs. Enterprise operating-model implications in Section 4 are **Conceptual / Estimated, not measured in live production**.

---

## 1. Hybrid Neuro-Symbolic Architecture

![Autonomous Freight Disruption Control Tower Architecture](assets/01_architecture_diagram.png)

Rather than asking an LLM or pure RL policy to invent multi-stop truck routes (which NeurIPS 2025 *SVRPBench* showed degrades by >20% under stochastic distributional shift and risks hard constraint violations), this architecture separates **probabilistic sensing & governance** from **deterministic combinatorial optimization**:

1. **Stochastic Freight Disruption Digital Twin (`src/simulator.py`):** Simulates a 50×50 km metropolitan network with 4 named freight corridors (NE Industrial, SE Port/Intermodal, NW Commercial, SW Suburban), time-of-day congestion waves, log-normal leg travel-time noise, 4% localized incident shocks, mid-shift rush orders, corridor blockages, and vehicle breakdowns.
2. **Monitor Agent (`src/agents.py`):** Computes an exponential moving average (EMA) of realized vs. nominal travel-time ratios per corridor and ingests live corridor outage and breakdown triggers.
3. **Risk Triage Agent (`src/agents.py`):** Converts telemetry into live corridor risk multipliers and a proactive stochastic safety buffer (1.08×–1.18×) plus a 6-minute proactive SLA cushion for express and tight-window stops.
4. **Deterministic Optimizer Agent (`src/solver.py`):** Runs Google OR-Tools Guided Local Search on a rolling-horizon Dynamic VRPTW formulation with **exact post-in-transit vehicle state locking** (`x, y, ready_time, remaining_capacity`), hard capacity/time-window constraints, and priority-weighted soft SLA penalties (~246 ms avg CPU solve latency).
5. **Governance Policy Agent (`src/agents.py`):** Evaluates every candidate re-dispatch in a **counterfactual shadow sandbox** against the incumbent route plan before execution, enforcing scoped autonomy tiers:
   - **`L3_AUTO_COMMIT`:** Autonomous commit when shadow savings ≥ $20 (or SLA breach reduction with bounded cost) and fleet churn ≤ 85%, or mandatory breakdown rescue with net savings.
   - **`L2_GUARDED_COMMIT`:** Guarded autonomous rescue when stranded orders must be recovered despite higher variable driving cost.
   - **`L1_ESCALATE`:** Escalates high-churn (>85% fleet reassignment) re-dispatches to duty dispatchers with explicit projected cost/SLA deltas.
   - **`NO_OP` (Shadow Rejection):** Retains the incumbent plan when re-dispatch does not clear economic/SLA guardrails, preventing driver thrashing.
6. **Immutable Decision Audit Ledger (`results/sample_audit_ledger.json`):** Logs timestamp, trigger, affected corridors, autonomy tier, incumbent vs. candidate projected cost and breaches, churn ratio, solve latency, and human-readable rationale for every decision.

---

## 2. Measured Simulation Benchmark Results (60 Full-Shift Runs)

Each of the 4 stress regimes was evaluated across 5 deterministic seeds (`101, 202, 303, 404, 505`) for all 3 strategies:

![Measured Simulation Benchmark](assets/02_benchmark_comparison.png)

| Stress Regime | Strategy | Mean Total Cost (USD) | Cost Reduction vs. Baseline | On-Time Rate (%) | Mean SLA Breaches | Mean Unserved Orders | Avg Solve Time (ms) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Normal Operations** (44 orders) | Baseline (Static + Greedy) | $2,480.48 | — | 90.5% | 4.20 | 0.00 | 72.7 |
| | Tier 1 (Rolling OR-Tools) | $1,894.43 | -23.6% | 97.7% | 1.00 | 0.00 | 249.8 |
| | **Tier 2 (Governed Control Tower)** | **$1,881.06** | **-24.2%** | **98.6%** | **0.60** | **0.00** | **249.8** |
| **Mid-Shift Demand Surge** (56 orders) | Baseline (Static + Greedy) | $4,415.18 | — | 84.6% | 8.60 | 0.00 | 21.9 |
| | Tier 1 (Rolling OR-Tools) | $2,438.74 | -44.8% | 95.7% | 2.40 | 0.00 | 246.4 |
| | **Tier 2 (Governed Control Tower)** | **$2,327.80** | **-47.3%** | **97.1%** | **1.60** | **0.00** | **246.4** |
| **Port/Industrial Corridor Outage** (48 orders) | Baseline (Static + Greedy) | $4,105.00 | — | 78.3% | 10.40 | 0.00 | 40.4 |
| | Tier 1 (Rolling OR-Tools) | $2,851.40 | -30.5% | 85.8% | 6.80 | 0.00 | 247.6 |
| | **Tier 2 (Governed Control Tower)** | **$2,603.94** | **-36.6%** | **95.0%** | **1.40** | **1.00** | **247.4** |
| **Compounding Crisis** (52 orders, 2 outages, 2 breakdowns) | Baseline (Static + Greedy) | $8,694.38 | — | 58.5% | 21.00 | 0.60 | 21.8 |
| | Tier 1 (Rolling OR-Tools) | $6,093.23 | -29.9% | 64.6% | 12.20 | 6.20 | 245.7 |
| | **Tier 2 (Governed Control Tower)** | **$4,573.13** | **-47.4%** | **83.8%** | **3.20** | **5.20** | **245.7** |

### Operational Trace Under Compounding Crisis (Seed 101)

![Compounding Crisis Operational Trace](assets/03_disruption_timeline_trace.png)

- At `t=30` and `t=60`, the Governance Policy Agent's shadow sandbox rejected unnecessary re-dispatches (`NO_OP`), avoiding driver route churn.
- At `t=90`, when the SE Port Corridor blockage (2.6× delay) hit, the agent escalated a 100% fleet-churn re-dispatch to `L1_ESCALATE` with documented projected savings of `+$289.86` and `7 → 0` projected SLA breaches.
- At `t=135`, when `TRK-02` suffered a mid-route mechanical breakdown stranding 6 stops, the Control Tower autonomously executed an `L3_AUTO_COMMIT` rescue in `242 ms`, saving a projected `+$1,572.18`.

---

## 3. Transparent Trade-Offs & Known Limitations

1. **Strategic Deferral vs. Late Delivery Trade-Off:** Under extreme fleet contraction (*Compounding Crisis*, losing 2 of 6 trucks mid-shift), both OR-Tools tiers selectively defer low-feasibility tail stops (`5.20` unserved orders in Tier 2 vs. `0.60` in greedy baseline) rather than triggering cascading 21-order SLA failures across the entire network. In real enterprise operations, deferred orders would trigger carrier spot-market tender or next-day customer notification workflows.
2. **Simulation-Only Assumptions:** Economic parameters ($1.85/km, $0.65/min, $45–$90 SLA breach base + $1.50/min, $350–$650 unserved penalty) and blended Euclidean-Manhattan road distances represent a realistic regional freight prototype, not a calibrated production ERP/TMS deployment.
3. **Additional Production Constraints Not Yet Modeled:** Hours-of-Service (HOS) federal driving regulations, multi-compartment temperature zones, real road-network routing engines (OSRM/Valhalla), and live carrier EDI/API webhooks.

---

## 4. Conceptual Enterprise Implications & Roadmap (Estimated, Not Measured)

- **Operating Model Shift:** Moves dispatch teams from reactive 2:00 AM manual route patching to **exception governance**—setting L1/L2/L3 authority thresholds, reviewing shadow-mode counterfactual scorecards, and intervening only on high-churn escalations.
- **Enterprise Rollout Path (90-Day Pilot Blueprint):**
  1. *Phase 1 (Shadow Mode — Weeks 1–4):* Mirror live TMS/telematics feeds into the Control Tower with authority locked at L1; benchmark shadow recommendations against human dispatcher outcomes.
  2. *Phase 2 (Scoped L2/L3 on Single Region — Weeks 5–8):* Enable autonomous L3 re-dispatch on bounded rush-order insertions and single-lane delays with instant rollback.
  3. *Phase 3 (Multi-Depot & Spot-Tender Integration — Weeks 9–12):* Connect deferred-order outputs to automated carrier spot-bidding and customer ETA notification APIs.
