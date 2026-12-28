"""Automated verification tests for the Autonomous Freight Disruption Control Tower."""

from src.simulator import build_standard_scenarios, run_simulation


def test_deterministic_reproducibility():
    cfg = build_standard_scenarios()[0]
    m1, a1 = run_simulation(cfg, "tier2_governed_control_tower", seed=101, solver_time_limit_ms=150)
    m2, a2 = run_simulation(cfg, "tier2_governed_control_tower", seed=101, solver_time_limit_ms=150)
    assert m1.total_orders == m2.total_orders
    assert m1.delivered_orders == m2.delivered_orders
    assert len(a1) == len(a2)


def test_breakdown_rescue_and_audit_ledger():
    cfg = build_standard_scenarios()[3]  # compounding_crisis
    metrics, audit = run_simulation(cfg, "tier2_governed_control_tower", seed=101, solver_time_limit_ms=200)
    assert metrics.delivered_orders + metrics.unserved_orders == metrics.total_orders
    assert metrics.delivered_orders >= int(0.85 * metrics.total_orders)
    assert len(audit) > 0
    assert any(rec.trigger_type == "VEHICLE_BREAKDOWN" for rec in audit)
    for rec in audit:
        assert rec.autonomy_tier in ("L1_ESCALATE", "L2_GUARDED_COMMIT", "L3_AUTO_COMMIT", "NO_OP")


def test_control_tower_beats_baseline_in_crisis():
    cfg = build_standard_scenarios()[3]  # compounding_crisis
    base, _ = run_simulation(cfg, "baseline_static_greedy", seed=101, solver_time_limit_ms=200)
    ct, _ = run_simulation(cfg, "tier2_governed_control_tower", seed=101, solver_time_limit_ms=200)
    assert ct.total_cost_usd < base.total_cost_usd
    assert ct.on_time_rate_pct >= base.on_time_rate_pct
