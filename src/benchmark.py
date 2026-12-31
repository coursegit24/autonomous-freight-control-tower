"""Multi-scenario, multi-seed validation suite (4 regimes x 5 strategies x 20 seeds = 400 runs).

Seeded simulation with time-bounded OR-Tools search: results can shift slightly with machine speed.
"""

from __future__ import annotations

import csv
import json
import os
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from src.simulator import (
    GOVERNED,
    ROLLING_TELEMETRY_NOGOV,
    SMART_INSERTION,
    STATIC_APPEND,
    STRATEGIES,
    build_standard_scenarios,
    run_simulation,
)

SEEDS = list(range(101, 121))
SOLVER_TIME_LIMIT_MS = 120


def _run_one(args):
    cfg, strat, seed, tl = args
    metrics, audit = run_simulation(cfg=cfg, strategy=strat, seed=seed, solver_time_limit_ms=tl)
    return metrics.to_summary_dict(), metrics.timeline, [r.to_dict() for r in audit]


def run_full_benchmark(
    output_dir: str = "results",
    seeds: List[int] = SEEDS,
    solver_time_limit_ms: int = SOLVER_TIME_LIMIT_MS,
    workers: int = max(1, (os.cpu_count() or 2) - 1),
) -> Dict[str, Any]:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    scenarios = build_standard_scenarios()
    jobs = [(cfg, strat, seed, solver_time_limit_ms) for cfg in scenarios for strat in STRATEGIES for seed in seeds]

    t_start = time.perf_counter()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(_run_one, jobs, chunksize=2))
    else:
        results = [_run_one(j) for j in jobs]
    elapsed_s = round(time.perf_counter() - t_start, 2)

    all_runs: List[Dict[str, Any]] = []
    timelines: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(dict)
    crisis_timelines: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(dict)
    crisis_governed_decisions: Dict[str, List[Dict[str, Any]]] = {}
    sample_audit: List[Dict[str, Any]] = []
    for (cfg, strat, seed, _), (row, timeline, audit) in zip(jobs, results):
        all_runs.append(row)
        if seed == seeds[0]:
            timelines[cfg.name][strat] = timeline
        if cfg.name == "compounding_crisis":
            crisis_timelines[strat][str(seed)] = timeline
            if strat == GOVERNED:
                crisis_governed_decisions[str(seed)] = [
                    {k: rec[k] for k in ("sim_time", "trigger_type", "autonomy_tier", "projected_savings")}
                    for rec in audit
                ]
        if cfg.name == "compounding_crisis" and strat == GOVERNED and seed == seeds[0]:
            sample_audit = audit

    grouped: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for r in all_runs:
        grouped[(r["scenario"], r["strategy"])].append(r)

    def m(runs, key):
        return float(np.mean([x[key] for x in runs]))

    summary_rows: List[Dict[str, Any]] = []
    for cfg in scenarios:
        append_cost = m(grouped[(cfg.name, STATIC_APPEND)], "total_cost_usd")
        smart_runs = grouped[(cfg.name, SMART_INSERTION)]
        smart_cost = m(smart_runs, "total_cost_usd")
        smart_ot = m(smart_runs, "on_time_rate_pct")
        nogov_changes = m(grouped[(cfg.name, ROLLING_TELEMETRY_NOGOV)], "total_route_changes")
        gov_changes = m(grouped[(cfg.name, GOVERNED)], "total_route_changes")
        churn_reduction = 100.0 * (nogov_changes - gov_changes) / max(1e-9, nogov_changes)

        for strat in STRATEGIES:
            runs = grouped[(cfg.name, strat)]
            mean_cost = m(runs, "total_cost_usd")
            summary_rows.append(
                {
                    "scenario": cfg.name,
                    "scenario_label": cfg.label,
                    "strategy": strat,
                    "n_seeds": len(runs),
                    "total_orders_mean": round(m(runs, "total_orders"), 2),
                    "total_cost_usd_mean": round(mean_cost, 2),
                    "total_cost_usd_std": round(float(np.std([x["total_cost_usd"] for x in runs])), 2),
                    "cost_reduction_vs_static_append_pct": round(100.0 * (append_cost - mean_cost) / max(1e-6, append_cost), 2),
                    "cost_reduction_vs_smart_insertion_pct": round(100.0 * (smart_cost - mean_cost) / max(1e-6, smart_cost), 2),
                    "on_time_rate_pct_mean": round(m(runs, "on_time_rate_pct"), 2),
                    "on_time_gain_vs_smart_insertion_pp": round(m(runs, "on_time_rate_pct") - smart_ot, 2),
                    "sla_breaches_mean": round(m(runs, "sla_breach_count"), 2),
                    "undelivered_orders_mean": round(m(runs, "undelivered_orders"), 2),
                    "total_lateness_min_mean": round(m(runs, "total_lateness_min"), 2),
                    "total_distance_km_mean": round(m(runs, "total_distance_km"), 2),
                    "operating_cost_usd_mean": round(m(runs, "operating_cost_usd"), 2),
                    "sla_penalty_usd_mean": round(m(runs, "sla_penalty_usd"), 2),
                    "undelivered_penalty_usd_mean": round(m(runs, "unserved_penalty_usd"), 2),
                    "avg_solve_time_ms_mean": round(m(runs, "avg_solve_time_ms"), 2),
                    "replan_commits_mean": round(m(runs, "replan_commits"), 2),
                    "replan_rejections_mean": round(m(runs, "replan_rejections"), 2),
                    "escalations_held_mean": round(m(runs, "escalations_held"), 2),
                    "auto_commits_mean": round(m(runs, "auto_commits"), 2),
                    "total_route_changes_mean": round(m(runs, "total_route_changes"), 2),
                    "n_vehicles": cfg.n_vehicles,
                    "route_changes_per_truck_mean": round(m(runs, "total_route_changes") / cfg.n_vehicles, 2),
                    "gov_on_vs_off_churn_reduction_pct": round(churn_reduction, 2),
                }
            )

    payload = {
        "metadata": {
            "evaluation_type": "Measured (simulation/prototype); seeded simulation with time-bounded OR-Tools search",
            "seeds": seeds,
            "n_scenarios": len(scenarios),
            "n_strategies": len(STRATEGIES),
            "strategies": STRATEGIES,
            "total_runs": len(all_runs),
            "wall_time_sec": elapsed_s,
            "solver_time_limit_ms": solver_time_limit_ms,
            "route_changes_definition": "count of already-assigned pending stops moved to a different vehicle (or dropped) by a committed re-plan",
        },
        "summary": summary_rows,
        "runs": all_runs,
        "timelines_seed0": timelines,
        "compounding_crisis_timelines_all_seeds": crisis_timelines,
        "compounding_crisis_governed_decisions_all_seeds": crisis_governed_decisions,
    }
    payload["metadata"]["route_changes_per_truck_definition"] = (
        "total_route_changes divided by the fleet size at shift start (n_vehicles = 6 in every regime; "
        "in compounding_crisis 2 of the 6 trucks break down mid-shift)"
    )
    (out_path / "benchmark_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (out_path / "sample_audit_ledger.json").write_text(json.dumps(sample_audit, indent=2), encoding="utf-8")
    with open(out_path / "scenario_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"Completed {len(all_runs)} simulation runs in {elapsed_s}s.")
    hdr = f"{'Scenario':<22} {'Strategy':<32} {'Cost $':>9} {'vsSmart':>8} {'OT%':>6} {'Undel':>6} {'Breach':>7} {'Commit':>7} {'Reject':>7} {'Esc':>5} {'Churn':>7}"
    print(hdr)
    print("-" * len(hdr))
    for r in summary_rows:
        print(
            f"{r['scenario']:<22} {r['strategy']:<32} {r['total_cost_usd_mean']:>9.2f} "
            f"{r['cost_reduction_vs_smart_insertion_pct']:>+7.1f}% {r['on_time_rate_pct_mean']:>6.1f} "
            f"{r['undelivered_orders_mean']:>6.2f} {r['sla_breaches_mean']:>7.2f} {r['replan_commits_mean']:>7.2f} "
            f"{r['replan_rejections_mean']:>7.2f} {r['escalations_held_mean']:>5.2f} {r['total_route_changes_mean']:>7.2f}"
            + (f"   gov churn reduction {r['gov_on_vs_off_churn_reduction_pct']:+.1f}%" if r["strategy"] == GOVERNED else "")
        )
    return payload


if __name__ == "__main__":
    run_full_benchmark()
