"""Governance threshold sensitivity sweep.

Varies the two governance knobs of the shadow-mode policy gate and measures the trade-off between
driver churn (stop-to-vehicle reassignments) and on-time delivery:

  * min_savings_usd : projected shadow savings a candidate needs to count as beneficial (default $20)
  * churn_guardrail : max share of already-assigned pending stops that may change vehicle autonomously
                      (default 0.70); beneficial candidates above it are held as ESCALATE_HOLD.

Configurations run from governance OFF (every re-solve committed) through Loose, Default, Strict and
Very Strict. Same 20 seeds (101-120) and 120 ms solver limit as the main benchmark.
Seeded simulation with time-bounded OR-Tools search: reruns can shift marginally with machine speed.
"""

from __future__ import annotations

import csv
import json
import os
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from src.benchmark import SEEDS, SOLVER_TIME_LIMIT_MS
from src.simulator import GOVERNED, ROLLING_TELEMETRY_NOGOV, build_standard_scenarios, run_simulation

# (label, strategy, churn_guardrail, min_savings_usd)
CONFIGS = [
    ("gov_off", ROLLING_TELEMETRY_NOGOV, None, None),
    ("loose", GOVERNED, 0.90, 5.0),
    ("default", GOVERNED, 0.70, 20.0),
    ("strict", GOVERNED, 0.45, 60.0),
    ("very_strict", GOVERNED, 0.25, 120.0),
]


def _run_one(args):
    cfg, label, strat, guard, savings, seed, tl = args
    metrics, _ = run_simulation(
        cfg=cfg,
        strategy=strat,
        seed=seed,
        solver_time_limit_ms=tl,
        governance_churn_guardrail=guard,
        governance_min_savings_usd=savings,
    )
    row = metrics.to_summary_dict()
    row["config"] = label
    row["n_vehicles"] = cfg.n_vehicles
    return row


def run_sweep(
    output_dir: str = "results",
    seeds: List[int] = SEEDS,
    solver_time_limit_ms: int = SOLVER_TIME_LIMIT_MS,
    workers: int = max(1, (os.cpu_count() or 2) - 1),
) -> List[Dict[str, Any]]:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    scenarios = build_standard_scenarios()
    jobs = [
        (cfg, label, strat, guard, savings, seed, solver_time_limit_ms)
        for cfg in scenarios
        for (label, strat, guard, savings) in CONFIGS
        for seed in seeds
    ]
    t0 = time.perf_counter()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(_run_one, jobs, chunksize=2))
    else:
        rows = [_run_one(j) for j in jobs]
    elapsed = round(time.perf_counter() - t0, 2)

    grouped: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        grouped[(r["scenario"], r["config"])].append(r)

    def m(runs: List[Dict[str, Any]], key: str) -> float:
        return float(np.mean([x[key] for x in runs]))

    summary: List[Dict[str, Any]] = []
    for cfg in scenarios:
        off = grouped[(cfg.name, "gov_off")]
        off_changes = m(off, "total_route_changes")
        for label, strat, guard, savings in CONFIGS:
            runs = grouped[(cfg.name, label)]
            changes = m(runs, "total_route_changes")
            summary.append(
                {
                    "scenario": cfg.name,
                    "scenario_label": cfg.label,
                    "config": label,
                    "governance": "OFF" if strat == ROLLING_TELEMETRY_NOGOV else "ON",
                    "churn_guardrail": "" if guard is None else guard,
                    "min_savings_usd": "" if savings is None else savings,
                    "n_seeds": len(runs),
                    "total_cost_usd_mean": round(m(runs, "total_cost_usd"), 2),
                    "on_time_rate_pct_mean": round(m(runs, "on_time_rate_pct"), 2),
                    "undelivered_orders_mean": round(m(runs, "undelivered_orders"), 2),
                    "total_route_changes_mean": round(changes, 2),
                    "route_changes_per_truck_mean": round(changes / cfg.n_vehicles, 2),
                    "churn_reduction_vs_gov_off_pct": round(
                        100.0 * (off_changes - changes) / max(1e-9, off_changes), 2
                    ),
                    "auto_commits_mean": round(m(runs, "auto_commits"), 2),
                    "replan_rejections_mean": round(m(runs, "replan_rejections"), 2),
                    "escalations_held_mean": round(m(runs, "escalations_held"), 2),
                }
            )

    with open(out_path / "governance_threshold_sweep.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        writer.writerows(summary)
    (out_path / "governance_threshold_sweep.json").write_text(
        json.dumps(
            {
                "metadata": {
                    "seeds": seeds,
                    "solver_time_limit_ms": solver_time_limit_ms,
                    "total_runs": len(rows),
                    "wall_time_sec": elapsed,
                    "configs": [
                        {"config": c, "strategy": s, "churn_guardrail": g, "min_savings_usd": v}
                        for c, s, g, v in CONFIGS
                    ],
                },
                "summary": summary,
                "runs": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Completed {len(rows)} sweep runs in {elapsed}s.")
    hdr = (
        f"{'Scenario':<22} {'Config':<12} {'Cost $':>9} {'OT%':>6} {'Undel':>6} {'Changes':>8} "
        f"{'PerTruck':>8} {'vsOFF':>7} {'Auto':>6} {'Reject':>7} {'Esc':>5}"
    )
    print(hdr)
    for r in summary:
        print(
            f"{r['scenario']:<22} {r['config']:<12} {r['total_cost_usd_mean']:>9.2f} "
            f"{r['on_time_rate_pct_mean']:>6.2f} {r['undelivered_orders_mean']:>6.2f} "
            f"{r['total_route_changes_mean']:>8.2f} {r['route_changes_per_truck_mean']:>8.2f} "
            f"{r['churn_reduction_vs_gov_off_pct']:>6.1f}% {r['auto_commits_mean']:>6.2f} "
            f"{r['replan_rejections_mean']:>7.2f} {r['escalations_held_mean']:>5.2f}"
        )
    return summary


if __name__ == "__main__":
    run_sweep()
