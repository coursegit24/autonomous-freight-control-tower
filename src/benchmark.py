"""Multi-scenario, multi-seed validation suite for the Autonomous Freight Disruption Control Tower."""

from __future__ import annotations

import csv
import json
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from src.simulator import build_standard_scenarios, run_simulation

STRATEGIES = [
    "baseline_static_greedy",
    "tier1_rolling_ortools",
    "tier2_governed_control_tower",
]
SEEDS = [101, 202, 303, 404, 505]


def run_full_benchmark(
    output_dir: str = "results",
    seeds: List[int] = SEEDS,
    solver_time_limit_ms: int = 240,
) -> Dict[str, Any]:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    scenarios = build_standard_scenarios()
    all_runs: List[Dict[str, Any]] = []
    timelines: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(dict)
    sample_audit: List[Dict[str, Any]] = []

    t_start = time.perf_counter()
    for cfg in scenarios:
        for strat in STRATEGIES:
            for seed in seeds:
                metrics, audit = run_simulation(
                    cfg=cfg,
                    strategy=strat,
                    seed=seed,
                    solver_time_limit_ms=solver_time_limit_ms,
                )
                all_runs.append(metrics.to_summary_dict())
                if seed == seeds[0]:
                    timelines[cfg.name][strat] = metrics.timeline
                if cfg.name == "compounding_crisis" and strat == "tier2_governed_control_tower" and seed == seeds[0]:
                    sample_audit = [r.to_dict() for r in audit]

    elapsed_s = round(time.perf_counter() - t_start, 2)

    # Aggregate means and stds per (scenario, strategy)
    grouped: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for r in all_runs:
        grouped[(r["scenario"], r["strategy"])].append(r)

    summary_rows: List[Dict[str, Any]] = []
    for cfg in scenarios:
        base_runs = grouped[(cfg.name, "baseline_static_greedy")]
        base_cost = float(np.mean([x["total_cost_usd"] for x in base_runs]))
        base_ot = float(np.mean([x["on_time_rate_pct"] for x in base_runs]))

        for strat in STRATEGIES:
            runs = grouped[(cfg.name, strat)]
            mean_cost = float(np.mean([x["total_cost_usd"] for x in runs]))
            std_cost = float(np.std([x["total_cost_usd"] for x in runs]))
            mean_ot = float(np.mean([x["on_time_rate_pct"] for x in runs]))
            mean_breaches = float(np.mean([x["sla_breach_count"] for x in runs]))
            mean_unserved = float(np.mean([x["unserved_orders"] for x in runs]))
            mean_late = float(np.mean([x["total_lateness_min"] for x in runs]))
            mean_dist = float(np.mean([x["total_distance_km"] for x in runs]))
            mean_op = float(np.mean([x["operating_cost_usd"] for x in runs]))
            mean_sla_pen = float(np.mean([x["sla_penalty_usd"] for x in runs]))
            mean_uns_pen = float(np.mean([x["unserved_penalty_usd"] for x in runs]))
            mean_solve = float(np.mean([x["avg_solve_time_ms"] for x in runs]))
            mean_commits = float(np.mean([x["reopt_commits"] for x in runs]))
            mean_l3 = float(np.mean([x["l3_auto_commits"] for x in runs]))
            mean_l2 = float(np.mean([x["l2_guarded_commits"] for x in runs]))
            mean_l1 = float(np.mean([x["l1_escalations"] for x in runs]))
            mean_rej = float(np.mean([x["shadow_rejections"] for x in runs]))

            cost_reduction_pct = 100.0 * (base_cost - mean_cost) / max(1e-6, base_cost)
            ot_gain_pp = mean_ot - base_ot

            summary_rows.append(
                {
                    "scenario": cfg.name,
                    "scenario_label": cfg.label,
                    "strategy": strat,
                    "n_seeds": len(runs),
                    "total_cost_usd_mean": round(mean_cost, 2),
                    "total_cost_usd_std": round(std_cost, 2),
                    "cost_reduction_vs_baseline_pct": round(cost_reduction_pct, 2),
                    "on_time_rate_pct_mean": round(mean_ot, 2),
                    "on_time_gain_vs_baseline_pp": round(ot_gain_pp, 2),
                    "sla_breaches_mean": round(mean_breaches, 2),
                    "unserved_orders_mean": round(mean_unserved, 2),
                    "total_lateness_min_mean": round(mean_late, 2),
                    "total_distance_km_mean": round(mean_dist, 2),
                    "operating_cost_usd_mean": round(mean_op, 2),
                    "sla_penalty_usd_mean": round(mean_sla_pen, 2),
                    "unserved_penalty_usd_mean": round(mean_uns_pen, 2),
                    "avg_solve_time_ms_mean": round(mean_solve, 2),
                    "reopt_commits_mean": round(mean_commits, 2),
                    "l3_auto_commits_mean": round(mean_l3, 2),
                    "l2_guarded_commits_mean": round(mean_l2, 2),
                    "l1_escalations_mean": round(mean_l1, 2),
                    "shadow_rejections_mean": round(mean_rej, 2),
                }
            )

    payload = {
        "metadata": {
            "evaluation_type": "Measured (simulation/prototype)",
            "seeds": seeds,
            "n_scenarios": len(scenarios),
            "n_strategies": len(STRATEGIES),
            "total_runs": len(all_runs),
            "wall_time_sec": elapsed_s,
            "solver_time_limit_ms": solver_time_limit_ms,
        },
        "summary": summary_rows,
        "runs": all_runs,
        "timelines_seed0": timelines,
    }

    with open(out_path / "benchmark_results.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    with open(out_path / "sample_audit_ledger.json", "w", encoding="utf-8") as f:
        json.dump(sample_audit, f, indent=2)

    if summary_rows:
        with open(out_path / "scenario_summary.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
            writer.writeheader()
            writer.writerows(summary_rows)

    print(f"Completed {len(all_runs)} simulation runs in {elapsed_s}s.")
    print(f"{'Scenario':<22} {'Strategy':<30} {'Total $':>9} {'vs Base':>8} {'On-Time%':>9} {'Breach':>7} {'Unsrv':>6} {'Solve ms':>9}")
    print("-" * 108)
    for row in summary_rows:
        print(
            f"{row['scenario']:<22} {row['strategy']:<30} "
            f"{row['total_cost_usd_mean']:>9.2f} {row['cost_reduction_vs_baseline_pct']:>+7.1f}% "
            f"{row['on_time_rate_pct_mean']:>8.1f}% {row['sla_breaches_mean']:>7.2f} "
            f"{row['unserved_orders_mean']:>6.2f} {row['avg_solve_time_ms_mean']:>9.1f}"
        )
    return payload


if __name__ == "__main__":
    run_full_benchmark()
