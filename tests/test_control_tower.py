"""Automated verification tests for the Autonomous Freight Disruption Control Tower."""

from src.agents import GovernancePolicyAgent, MonitorAgent
from src.models import Order, Vehicle
from src.simulator import (
    GOVERNED,
    ROLLING_TELEMETRY_NOGOV,
    SMART_INSERTION,
    STATIC_APPEND,
    build_standard_scenarios,
    run_simulation,
)
from src.solver import cheapest_insertion_orders, greedy_patch_orders, solve_dynamic_vrptw

HONEST_STATES = ("AUTO_COMMIT", "REJECT_NO_OP", "ESCALATE_HOLD")


def _order(oid, x, y, demand=10, tw_start=0.0, tw_end=500.0):
    return Order(order_id=oid, x=x, y=y, demand=demand, tw_start=tw_start, tw_end=tw_end,
                 service_time=5.0, release_time=0.0, status="assigned")


def _line_setup():
    # Vehicle at (0, 0) with route A(10,0) -> B(20,0); new order C(15,0) sits between them.
    a, b = _order("A", 10.0, 0.0), _order("B", 20.0, 0.0)
    c = _order("C", 15.0, 0.0)
    c.status = "pending"
    v = Vehicle(vehicle_id="TRK-01", capacity=100, x=0.0, y=0.0, route=["A", "B"])
    return [v], [c], {o.order_id: o for o in (a, b, c)}


def test_cheapest_insertion_beats_append_only():
    vehicles, new, by_id = _line_setup()
    appended, _ = greedy_patch_orders(vehicles, new, by_id, 0.0)
    vehicles, new, by_id = _line_setup()
    inserted, _ = cheapest_insertion_orders(vehicles, new, by_id, 0.0)
    assert appended["TRK-01"] == ["A", "B", "C"]
    assert inserted["TRK-01"] == ["A", "C", "B"]


def test_cheapest_insertion_respects_capacity():
    vehicles, new, by_id = _line_setup()
    vehicles[0].capacity = 25  # A + B already use 20, C needs 10
    vehicles[0].remaining_capacity = 25
    inserted, _ = cheapest_insertion_orders(vehicles, new, by_id, 0.0)
    assert "C" not in inserted["TRK-01"]


def _gov_case(candidate_routes):
    a, b, c, d = _order("A", 10, 10), _order("B", 12, 10), _order("C", 40, 40), _order("D", 42, 40)
    by_id = {o.order_id: o for o in (a, b, c, d)}
    vehicles = [
        Vehicle(vehicle_id="V1", capacity=100, x=25, y=25, route=["A", "B"]),
        Vehicle(vehicle_id="V2", capacity=100, x=25, y=25, route=["C", "D"]),
    ]
    incumbent = {"V1": ["A", "B"], "V2": ["C", "D"]}
    gov = GovernancePolicyAgent()
    routes, committed, state = gov.evaluate_and_govern(
        sim_time=60.0, trigger_type="SCHEDULED_EPOCH", affected_corridors=[],
        incumbent_routes=incumbent, candidate_routes=candidate_routes, vehicles=vehicles,
        pending_orders=[a, b, c, d], orders_by_id=by_id, corridor_multipliers={},
        uncertainty_buffer=1.0, solve_time_ms=1.0,
    )
    return incumbent, routes, committed, state, gov


def test_shadow_governance_rejects_low_value_churn():
    # Same stops per vehicle, reversed order: no meaningful projected improvement.
    incumbent, routes, committed, state, gov = _gov_case({"V1": ["B", "A"], "V2": ["D", "C"]})
    assert state == "REJECT_NO_OP"
    assert committed is False
    assert routes == incumbent
    assert gov.rejections == 1


def test_escalate_hold_keeps_incumbent_routes():
    # Breakdown-recovery style case: the incumbent plan leaves one truck carrying stops from three
    # different clusters. Re-clustering the stops by area is clearly beneficial in the shadow check,
    # but it moves 5 of 6 already-assigned stops (83% > 70% autonomous churn guardrail), so the
    # decision must be ESCALATE_HOLD: incumbent kept, pending human-approval packet logged.
    orders = [
        _order("A", 10.0, 10.0), _order("B", 12.0, 10.0),   # south-west cluster
        _order("C", 40.0, 40.0), _order("D", 42.0, 40.0),   # north-east cluster
        _order("E", 10.0, 40.0), _order("F", 12.0, 42.0),   # north-west cluster
    ]
    by_id = {o.order_id: o for o in orders}
    incumbent = {"V1": ["A", "C", "E"], "V2": ["B", "F"], "V3": ["D"]}
    candidate = {"V1": ["A", "B"], "V2": ["C", "D"], "V3": ["E", "F"]}
    vehicles = [
        Vehicle(vehicle_id=vid, capacity=100, x=25, y=25, route=list(seq))
        for vid, seq in incumbent.items()
    ]
    gov = GovernancePolicyAgent()
    routes, committed, state = gov.evaluate_and_govern(
        sim_time=135.0, trigger_type="VEHICLE_BREAKDOWN", affected_corridors=[],
        incumbent_routes=incumbent, candidate_routes=candidate, vehicles=vehicles,
        pending_orders=orders, orders_by_id=by_id, corridor_multipliers={},
        uncertainty_buffer=1.0, solve_time_ms=1.0,
    )
    record = gov.audit_ledger[-1]
    assert record.projected_savings >= gov.min_savings_usd  # candidate clears the benefit threshold
    assert record.route_churn_ratio > gov.churn_guardrail   # but exceeds the autonomous churn guardrail
    assert state == "ESCALATE_HOLD"
    assert committed is False
    assert routes == incumbent
    assert gov.escalations_held == 1
    assert gov.auto_commits == 0 and gov.rejections == 0
    assert record.autonomy_tier == "ESCALATE_HOLD"
    assert record.action_taken == "HOLD_PENDING_HUMAN_APPROVAL"


def test_escalate_hold_occurs_in_benchmark_simulation():
    # The held-escalation path is also exercised by the seeded simulation, not only by unit fixtures.
    held = 0
    for idx in (2, 3):
        cfg = build_standard_scenarios()[idx]
        for seed in (101, 102, 103, 104, 105):
            _, audit = run_simulation(cfg, GOVERNED, seed=seed, solver_time_limit_ms=120)
            held += sum(1 for r in audit if r.autonomy_tier == "ESCALATE_HOLD")
    assert held > 0


def test_governance_states_are_honest_in_simulation():
    cfg = build_standard_scenarios()[3]
    _, audit = run_simulation(cfg, GOVERNED, seed=101, solver_time_limit_ms=120)
    assert audit
    assert {r.autonomy_tier for r in audit} <= set(HONEST_STATES)
    for r in audit:
        if r.autonomy_tier in ("REJECT_NO_OP", "ESCALATE_HOLD"):
            assert r.action_taken != "COMMIT_REOPTIMIZED"


def test_undelivered_order_accounting():
    for strat in (STATIC_APPEND, SMART_INSERTION, GOVERNED):
        cfg = build_standard_scenarios()[3]
        m, _ = run_simulation(cfg, strat, seed=102, solver_time_limit_ms=120)
        assert m.delivered_orders + m.undelivered_orders == m.total_orders
        assert m.undelivered_orders == m.unserved_orders
        assert m.on_time_orders + m.sla_breach_count == m.delivered_orders


def test_corridor_telemetry_ema():
    mon = MonitorAgent(ema_alpha=0.5)
    mon.record_leg_telemetry("SE", nominal_min=10.0, realized_min=30.0)  # ratio capped at 3.0 -> ema 2.0
    assert abs(mon.corridor_ratio_ema["SE"] - 2.0) < 1e-9
    mon.record_leg_telemetry("SE", nominal_min=10.0, realized_min=10.0)  # ema 1.5
    assert abs(mon.corridor_ratio_ema["SE"] - 1.5) < 1e-9
    mon.register_corridor_alert("SE", 2.7)
    assert mon.get_observed_multipliers()["SE"] == 2.7
    assert mon.get_observed_multipliers()["NW"] == 1.0


def test_solver_respects_capacity():
    orders = [_order(f"O{i}", 5.0 + 5 * i, 30.0, demand=30) for i in range(4)]
    for o in orders:
        o.status = "pending"
    by_id = {o.order_id: o for o in orders}
    vehicles = [Vehicle(vehicle_id="V1", capacity=60, x=25, y=25), Vehicle(vehicle_id="V2", capacity=60, x=25, y=25)]
    routes, _ = solve_dynamic_vrptw(vehicles, orders, by_id, 0.0, time_limit_ms=100)
    for seq in routes.values():
        assert sum(by_id[oid].demand for oid in seq) <= 60


def test_solver_respects_time_windows():
    early = _order("EARLY", 30.0, 25.0, tw_start=0.0, tw_end=60.0)
    late = _order("LATE", 26.0, 25.0, tw_start=300.0, tw_end=400.0)
    by_id = {o.order_id: o for o in (early, late)}
    vehicles = [Vehicle(vehicle_id="V1", capacity=100, x=25, y=25)]
    routes, _ = solve_dynamic_vrptw(vehicles, [late, early], by_id, 0.0, time_limit_ms=100)
    seq = routes["V1"]
    assert set(seq) == {"EARLY", "LATE"}
    assert seq.index("EARLY") < seq.index("LATE")


def test_governance_on_reduces_route_changes_vs_off():
    cfg = build_standard_scenarios()[1]
    off, _ = run_simulation(cfg, ROLLING_TELEMETRY_NOGOV, seed=103, solver_time_limit_ms=120)
    on, _ = run_simulation(cfg, GOVERNED, seed=103, solver_time_limit_ms=120)
    assert on.total_route_changes <= off.total_route_changes
    assert on.replan_rejections + on.escalations_held > 0
