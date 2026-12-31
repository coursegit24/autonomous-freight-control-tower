"""Stochastic Freight Disruption Digital Twin Simulator.

Models a 9-hour regional freight operating shift across a 50x50 km metropolitan network
with 4 freight corridors, time-dependent congestion waves, log-normal stochastic travel
delays (inspired by NeurIPS 2025 SVRPBench), dynamic rush-order arrivals, corridor
outages, and mid-shift vehicle breakdowns.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.agents import ControlTowerOrchestrator
from src.models import (
    BASE_SPEED_KM_PER_MIN,
    COST_PER_ACTIVE_MIN_USD,
    COST_PER_KM_USD,
    DEPOT_XY,
    SLA_BREACH_BASE_USD,
    SLA_BREACH_PER_MIN_USD,
    UNSERVED_PENALTY_EXPRESS_USD,
    UNSERVED_PENALTY_STANDARD_USD,
    BreakdownEvent,
    CorridorDisruption,
    DecisionAuditRecord,
    Order,
    ScenarioConfig,
    SimulationMetrics,
    Vehicle,
    manhattan_road_distance,
    point_corridor,
)
from src.solver import (
    estimated_travel_minutes,
    cheapest_insertion_orders,
    greedy_patch_orders,
    solve_dynamic_vrptw,
    time_of_day_congestion,
)


STATIC_APPEND = "static_append"
SMART_INSERTION = "smart_insertion"
ROLLING_BLIND = "rolling_ortools_blind"
ROLLING_TELEMETRY_NOGOV = "rolling_ortools_telemetry_nogov"
GOVERNED = "governed_control_tower"
STRATEGIES = [STATIC_APPEND, SMART_INSERTION, ROLLING_BLIND, ROLLING_TELEMETRY_NOGOV, GOVERNED]
TELEMETRY_STRATEGIES = (ROLLING_TELEMETRY_NOGOV, GOVERNED)
ROLLING_STRATEGIES = (ROLLING_BLIND, ROLLING_TELEMETRY_NOGOV, GOVERNED)


def _assignments(vehicles: List[Vehicle]) -> Dict[str, str]:
    return {oid: v.vehicle_id for v in vehicles if v.status == "active" for oid in v.route}


def build_standard_scenarios() -> List[ScenarioConfig]:
    """Four representative North American regional freight stress regimes."""
    return [
        ScenarioConfig(
            name="normal_operations",
            label="Normal Operations",
            n_vehicles=6,
            vehicle_capacity=150,
            n_base_orders=40,
            n_rush_orders=4,
            lognormal_sigma=0.12,
            corridor_disruptions=[],
            breakdowns=[],
        ),
        ScenarioConfig(
            name="demand_surge",
            label="Mid-Shift Demand Surge",
            n_vehicles=6,
            vehicle_capacity=165,
            n_base_orders=40,
            n_rush_orders=16,
            lognormal_sigma=0.14,
            corridor_disruptions=[],
            breakdowns=[],
        ),
        ScenarioConfig(
            name="corridor_disruption",
            label="Port/Industrial Corridor Outage",
            n_vehicles=6,
            vehicle_capacity=150,
            n_base_orders=40,
            n_rush_orders=8,
            lognormal_sigma=0.16,
            corridor_disruptions=[
                CorridorDisruption(
                    corridor="SE",
                    start_time=90.0,
                    end_time=300.0,
                    delay_multiplier=2.7,
                    description="Major port/intermodal highway closure & detour (SE corridor)",
                ),
                CorridorDisruption(
                    corridor="NE",
                    start_time=180.0,
                    end_time=360.0,
                    delay_multiplier=1.8,
                    description="Secondary industrial artery congestion spillover (NE corridor)",
                ),
            ],
            breakdowns=[],
        ),
        ScenarioConfig(
            name="compounding_crisis",
            label="Compounding Crisis (Outage + Breakdowns + Surge)",
            n_vehicles=6,
            vehicle_capacity=175,
            n_base_orders=40,
            n_rush_orders=12,
            lognormal_sigma=0.18,
            corridor_disruptions=[
                CorridorDisruption(
                    corridor="SE",
                    start_time=90.0,
                    end_time=330.0,
                    delay_multiplier=2.6,
                    description="Severe port corridor blockage (SE)",
                ),
                CorridorDisruption(
                    corridor="NW",
                    start_time=210.0,
                    end_time=390.0,
                    delay_multiplier=1.9,
                    description="Commercial hub weather slowdown (NW)",
                ),
            ],
            breakdowns=[
                BreakdownEvent(
                    vehicle_id="TRK-02",
                    trigger_time=135.0,
                    description="Mechanical breakdown mid-route; remaining stops stranded",
                ),
                BreakdownEvent(
                    vehicle_id="TRK-05",
                    trigger_time=255.0,
                    description="Hydraulic lift failure; remaining stops require rescue",
                ),
            ],
        ),
    ]


def generate_scenario_instance(
    cfg: ScenarioConfig, seed: int
) -> Tuple[List[Vehicle], List[Order]]:
    """Generate clustered regional freight orders and fleet from a seeded RNG (reproducible per seed)."""
    rng = np.random.default_rng(seed)

    # Four regional cluster centers (industrial, port, commercial, suburban)
    centers = {
        "NE": (38.0, 38.0),
        "SE": (39.0, 12.0),
        "NW": (12.0, 38.0),
        "SW": (13.0, 13.0),
    }
    corridor_names = ["NE", "SE", "NW", "SW"]
    corridor_probs = [0.28, 0.30, 0.22, 0.20]  # Slightly heavier industrial/port volume

    vehicles = [
        Vehicle(
            vehicle_id=f"TRK-{i + 1:02d}",
            capacity=cfg.vehicle_capacity,
            x=DEPOT_XY[0],
            y=DEPOT_XY[1],
            available_time=0.0,
            remaining_capacity=cfg.vehicle_capacity,
        )
        for i in range(cfg.n_vehicles)
    ]

    orders: List[Order] = []
    # Base orders known at shift start (t=0)
    for i in range(cfg.n_base_orders):
        c = str(rng.choice(corridor_names, p=corridor_probs))
        cx, cy = centers[c]
        x = float(np.clip(rng.normal(cx, 6.0), 2.0, 48.0))
        y = float(np.clip(rng.normal(cy, 6.0), 2.0, 48.0))
        actual_c = point_corridor(x, y)
        demand = int(rng.integers(8, 23))
        prio = "express" if rng.random() < 0.28 else "standard"
        # Commercial receiving windows spread across morning and afternoon
        tw_start = float(rng.integers(15, 300))
        tw_width = float(rng.integers(65, 110) if prio == "express" else rng.integers(95, 155))
        tw_end = min(cfg.shift_duration_min - 15.0, tw_start + tw_width)
        service = float(rng.integers(8, 16))
        orders.append(
            Order(
                order_id=f"ORD-{i + 1:03d}",
                x=round(x, 2),
                y=round(y, 2),
                demand=demand,
                tw_start=tw_start,
                tw_end=tw_end,
                service_time=service,
                release_time=0.0,
                priority=prio,
                corridor=actual_c,
            )
        )

    # Dynamic rush orders arriving mid-shift (t=45 .. 330)
    for j in range(cfg.n_rush_orders):
        c = str(rng.choice(corridor_names, p=corridor_probs))
        cx, cy = centers[c]
        x = float(np.clip(rng.normal(cx, 6.5), 2.0, 48.0))
        y = float(np.clip(rng.normal(cy, 6.5), 2.0, 48.0))
        actual_c = point_corridor(x, y)
        demand = int(rng.integers(6, 18))
        prio = "express" if rng.random() < 0.55 else "standard"
        rel = float(rng.integers(45, 330))
        tw_start = rel + 15.0
        tw_width = float(rng.integers(65, 105) if prio == "express" else rng.integers(90, 140))
        tw_end = min(cfg.shift_duration_min - 10.0, tw_start + tw_width)
        service = float(rng.integers(7, 14))
        orders.append(
            Order(
                order_id=f"RUSH-{j + 1:03d}",
                x=round(x, 2),
                y=round(y, 2),
                demand=demand,
                tw_start=tw_start,
                tw_end=tw_end,
                service_time=service,
                release_time=rel,
                priority=prio,
                corridor=actual_c,
            )
        )

    return vehicles, orders


def realized_travel_minutes(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    sim_time: float,
    cfg: ScenarioConfig,
    rng: np.random.Generator,
) -> Tuple[float, float, float]:
    """Sample actual stochastic travel time (nominal, realized, road_dist_km)."""
    dist = manhattan_road_distance(x1, y1, x2, y2)
    base_min = dist / BASE_SPEED_KM_PER_MIN
    tod = time_of_day_congestion(sim_time)
    c1 = point_corridor(x1, y1)
    c2 = point_corridor(x2, y2)

    # Check active corridor disruptions
    m1 = 1.0
    m2 = 1.0
    for d in cfg.corridor_disruptions:
        if d.start_time <= sim_time <= d.end_time:
            if d.corridor == c1:
                m1 = max(m1, d.delay_multiplier)
            if d.corridor == c2:
                m2 = max(m2, d.delay_multiplier)
    disruption_mult = 0.5 * (m1 + m2)

    nominal = base_min * tod
    # Log-normal stochastic travel noise (mean ~1.0, right-skewed tail delays)
    mu = -0.5 * (cfg.lognormal_sigma ** 2)
    noise = float(rng.lognormal(mean=mu, sigma=cfg.lognormal_sigma))
    # Small 4% probability of localized traffic incident adding 8-18 min
    incident = float(rng.uniform(8.0, 18.0)) if rng.random() < 0.04 else 0.0
    realized = nominal * disruption_mult * noise + incident
    return nominal, realized, dist


def run_simulation(
    cfg: ScenarioConfig,
    strategy: str,
    seed: int,
    epoch_step_min: float = 15.0,
    solver_time_limit_ms: int = 280,
    governance_churn_guardrail: Optional[float] = None,
    governance_min_savings_usd: Optional[float] = None,
) -> Tuple[SimulationMetrics, List[DecisionAuditRecord]]:
    """Run one complete 9-hour freight shift simulation for a given strategy.

    Strategies:
      - 'static_append': shift-start OR-Tools plan + append-only patching of new/stranded orders (weak reference baseline).
      - 'smart_insertion': shift-start OR-Tools plan + cheapest-insertion of new/stranded orders (strong operational baseline).
      - 'rolling_ortools_blind': rolling-horizon OR-Tools re-optimization, no live corridor telemetry, commits every re-solve.
      - 'rolling_ortools_telemetry_nogov': rolling OR-Tools + live corridor telemetry + safety buffer, governance OFF (commits every re-solve).
      - 'governed_control_tower': same telemetry + buffer, shadow governance ON (AUTO_COMMIT / REJECT_NO_OP / ESCALATE_HOLD).
    """
    vehicles, orders = generate_scenario_instance(cfg, seed)
    orders_by_id: Dict[str, Order] = {o.order_id: o for o in orders}
    # Separate RNG for stochastic travel execution so all strategies experience matched randomness
    exec_rng = np.random.default_rng(seed * 10007 + 17)

    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    uses_telemetry = strategy in TELEMETRY_STRATEGIES
    orchestrator = (
        ControlTowerOrchestrator(
            churn_guardrail=governance_churn_guardrail,
            min_savings_usd=governance_min_savings_usd,
        )
        if uses_telemetry
        else None
    )
    solve_times_ms: List[float] = []
    reopt_commits = 0
    replan_rejections = 0
    escalations_held = 0
    total_route_changes = 0
    timeline: List[Dict[str, Any]] = []

    # Initial shift-start optimization at t=0 for base orders
    base_orders = [o for o in orders if o.release_time <= 0.0]
    init_buffer = 1.08 if uses_telemetry else 1.0
    init_routes, init_ms = solve_dynamic_vrptw(
        vehicles=vehicles,
        pending_orders=base_orders,
        orders_by_id=orders_by_id,
        current_time=0.0,
        shift_end=cfg.shift_duration_min,
        uncertainty_buffer=init_buffer,
        time_limit_ms=solver_time_limit_ms + 120,
    )
    solve_times_ms.append(init_ms)
    for v in vehicles:
        v.route = list(init_routes.get(v.vehicle_id, []))
        for oid in v.route:
            orders_by_id[oid].status = "assigned"
            orders_by_id[oid].assigned_vehicle = v.vehicle_id

    released_ids = {o.order_id for o in base_orders}
    triggered_breakdowns = set()

    def dispatch_idle_vehicles(sim_t: float) -> None:
        """Start the next route leg for any active vehicle that is currently idle."""
        for v in vehicles:
            if v.status != "active" or v.in_transit_order is not None:
                continue
            if sim_t < v.available_time:
                continue
            # Pop next valid pending/assigned order
            while v.route:
                nxt_id = v.route.pop(0)
                nxt = orders_by_id[nxt_id]
                if nxt.status in ("pending", "assigned") and nxt.demand <= v.remaining_capacity:
                    nominal, realized, dist = realized_travel_minutes(
                        v.x, v.y, nxt.x, nxt.y, sim_t, cfg, exec_rng
                    )
                    arrival = max(sim_t + realized, nxt.tw_start)
                    v.in_transit_order = nxt_id
                    v.in_transit_arrival = arrival
                    v.total_distance_km += dist
                    v.total_active_min += realized
                    nxt.status = "in_transit"
                    nxt.assigned_vehicle = v.vehicle_id
                    # Feed telemetry to MonitorAgent upon leg dispatch/arrival
                    if orchestrator is not None:
                        orchestrator.monitor.record_leg_telemetry(nxt.corridor, nominal, realized)
                    break

    def complete_arrivals(sim_t: float) -> None:
        for v in vehicles:
            if v.status != "active" or v.in_transit_order is None:
                continue
            if v.in_transit_arrival is not None and v.in_transit_arrival <= sim_t:
                o = orders_by_id[v.in_transit_order]
                o.arrival_time = v.in_transit_arrival
                o.completion_time = v.in_transit_arrival + o.service_time
                o.lateness = max(0.0, v.in_transit_arrival - o.tw_end)
                o.status = "delivered"
                v.x, v.y = o.x, o.y
                v.remaining_capacity = max(0, v.remaining_capacity - o.demand)
                v.available_time = o.completion_time
                v.total_active_min += o.service_time
                v.completed_orders.append(o.order_id)
                v.in_transit_order = None
                v.in_transit_arrival = None

    # Step through the operating day in 1-minute resolution, with epoch decisions every 15 minutes or on events
    t = 0.0
    next_epoch = epoch_step_min
    dispatch_idle_vehicles(0.0)

    while t <= cfg.shift_duration_min + 120.0:
        complete_arrivals(t)

        # Check newly released rush orders
        new_rush = [
            o for o in orders
            if o.order_id not in released_ids and o.release_time <= t
        ]
        for o in new_rush:
            released_ids.add(o.order_id)

        # Check vehicle breakdowns
        new_breakdowns: List[BreakdownEvent] = []
        for b in cfg.breakdowns:
            if b.vehicle_id not in triggered_breakdowns and b.trigger_time <= t:
                triggered_breakdowns.add(b.vehicle_id)
                new_breakdowns.append(b)
                for v in vehicles:
                    if v.vehicle_id == b.vehicle_id and v.status == "active":
                        v.status = "broken_down"
                        # Release all unvisited stops (and in-transit stop if not yet arrived) back to pending
                        if v.in_transit_order is not None:
                            stranded_o = orders_by_id[v.in_transit_order]
                            if stranded_o.status == "in_transit":
                                stranded_o.status = "pending"
                                stranded_o.assigned_vehicle = None
                            v.in_transit_order = None
                            v.in_transit_arrival = None
                        for oid in v.route:
                            so = orders_by_id[oid]
                            if so.status in ("assigned", "pending"):
                                so.status = "pending"
                                so.assigned_vehicle = None
                        v.route = []

        # Update active corridor disruption alerts in MonitorAgent (simulating real-time traffic feed)
        active_corridor_map: Dict[str, float] = {}
        corridor_alert_changed = False
        for d in cfg.corridor_disruptions:
            if d.start_time <= t <= d.end_time:
                active_corridor_map[d.corridor] = max(
                    active_corridor_map.get(d.corridor, 1.0), d.delay_multiplier
                )
                if abs(t - d.start_time) < 1e-6:
                    corridor_alert_changed = True
        if orchestrator is not None:
            orchestrator.monitor.clear_expired_alerts(active_corridor_map)

        # Determine if an event or epoch decision should trigger
        is_epoch = (t >= next_epoch) and (t <= cfg.shift_duration_min)
        if is_epoch:
            next_epoch += epoch_step_min

        trigger_type: Optional[str] = None
        if new_breakdowns:
            trigger_type = "VEHICLE_BREAKDOWN"
        elif corridor_alert_changed:
            trigger_type = "CORRIDOR_DISRUPTION"
        elif new_rush:
            trigger_type = "RUSH_ORDER_ARRIVAL"
        elif is_epoch:
            trigger_type = "SCHEDULED_EPOCH"

        pending_pool = [
            o for o in orders
            if o.order_id in released_ids and o.status in ("pending", "assigned")
        ]

        if trigger_type is not None and pending_pool and t <= cfg.shift_duration_min:
            if strategy in (STATIC_APPEND, SMART_INSERTION):
                unassigned = [o for o in pending_pool if o.status == "pending"]
                if unassigned:
                    patcher = greedy_patch_orders if strategy == STATIC_APPEND else cheapest_insertion_orders
                    before = _assignments(vehicles)
                    patched, ms = patcher(vehicles, unassigned, orders_by_id, t)
                    solve_times_ms.append(ms)
                    for v in vehicles:
                        if v.status == "active":
                            v.route = list(patched.get(v.vehicle_id, []))
                            for oid in v.route:
                                orders_by_id[oid].status = "assigned"
                                orders_by_id[oid].assigned_vehicle = v.vehicle_id
                    after = _assignments(vehicles)
                    total_route_changes += sum(1 for oid, vid in before.items() if after.get(oid) != vid)
                    reopt_commits += 1

            elif strategy in ROLLING_STRATEGIES:
                if trigger_type != "SCHEDULED_EPOCH" or (int(t) % 30 == 0):
                    before = _assignments(vehicles)
                    if strategy == ROLLING_BLIND:
                        new_routes, ms = solve_dynamic_vrptw(
                            vehicles=vehicles,
                            pending_orders=pending_pool,
                            orders_by_id=orders_by_id,
                            current_time=t,
                            shift_end=cfg.shift_duration_min,
                            corridor_multipliers=None,  # blind to live corridor telemetry
                            uncertainty_buffer=1.0,
                            time_limit_ms=solver_time_limit_ms,
                        )
                        chosen, committed = new_routes, True
                    elif strategy == ROLLING_TELEMETRY_NOGOV and orchestrator is not None:
                        observed = orchestrator.monitor.get_observed_multipliers()
                        risk_mults, buffer, _ = orchestrator.triage.compute_risk_profile(
                            observed, pending_pool, t
                        )
                        chosen, ms = solve_dynamic_vrptw(
                            vehicles=vehicles,
                            pending_orders=pending_pool,
                            orders_by_id=orders_by_id,
                            current_time=t,
                            shift_end=cfg.shift_duration_min,
                            corridor_multipliers=risk_mults,
                            uncertainty_buffer=buffer,
                            time_limit_ms=solver_time_limit_ms,
                        )
                        committed = True  # governance OFF: every re-solve is committed
                    else:
                        chosen, committed, ms, state = orchestrator.handle_epoch_or_event(
                            sim_time=t,
                            trigger_type=trigger_type,
                            vehicles=vehicles,
                            pending_orders=pending_pool,
                            orders_by_id=orders_by_id,
                            shift_end=cfg.shift_duration_min,
                            time_limit_ms=solver_time_limit_ms,
                        )
                        if state == "REJECT_NO_OP":
                            replan_rejections += 1
                        elif state == "ESCALATE_HOLD":
                            escalations_held += 1
                    solve_times_ms.append(ms)
                    if committed:
                        for o in pending_pool:
                            o.status = "pending"
                            o.assigned_vehicle = None
                        for v in vehicles:
                            if v.status == "active":
                                v.route = list(chosen.get(v.vehicle_id, []))
                                for oid in v.route:
                                    orders_by_id[oid].status = "assigned"
                                    orders_by_id[oid].assigned_vehicle = v.vehicle_id
                        after = _assignments(vehicles)
                        total_route_changes += sum(1 for oid, vid in before.items() if after.get(oid) != vid)
                        reopt_commits += 1

        dispatch_idle_vehicles(t)

        # Record timeline snapshot every 30 min
        if int(t) % 30 == 0 and t <= cfg.shift_duration_min:
            deliv = sum(1 for o in orders if o.status == "delivered")
            breach_so_far = sum(1 for o in orders if o.status == "delivered" and o.lateness > 0.0)
            active_v = sum(1 for v in vehicles if v.status == "active")
            timeline.append(
                {
                    "time_min": t,
                    "delivered": deliv,
                    "breaches": breach_so_far,
                    "active_vehicles": active_v,
                    "released_orders": len(released_ids),
                }
            )

        # Early stop once all orders delivered and no vehicle in transit after shift end
        all_done = all(o.status == "delivered" for o in orders)
        if all_done and t >= cfg.shift_duration_min:
            break
        t += 1.0

    # Add return-to-depot distance/time for active vehicles that left depot
    for v in vehicles:
        if v.status == "active" and (v.x != DEPOT_XY[0] or v.y != DEPOT_XY[1]):
            d_ret = manhattan_road_distance(v.x, v.y, DEPOT_XY[0], DEPOT_XY[1])
            v.total_distance_km += d_ret
            v.total_active_min += d_ret / BASE_SPEED_KM_PER_MIN

    # Mark any remaining non-delivered orders as unserved
    for o in orders:
        if o.status != "delivered":
            o.status = "unserved"

    delivered = [o for o in orders if o.status == "delivered"]
    unserved = [o for o in orders if o.status != "delivered"]
    on_time = [o for o in delivered if o.lateness <= 1e-6]
    breached = [o for o in delivered if o.lateness > 1e-6]

    total_dist = sum(v.total_distance_km for v in vehicles)
    total_active = sum(v.total_active_min for v in vehicles)
    op_cost = total_dist * COST_PER_KM_USD + total_active * COST_PER_ACTIVE_MIN_USD

    sla_pen = sum(
        (SLA_BREACH_BASE_USD + o.lateness * SLA_BREACH_PER_MIN_USD)
        * (2.0 if o.priority == "express" else 1.0)
        for o in breached
    )
    unserved_pen = sum(
        UNSERVED_PENALTY_EXPRESS_USD if o.priority == "express" else UNSERVED_PENALTY_STANDARD_USD
        for o in unserved
    )
    total_cost = op_cost + sla_pen + unserved_pen

    gov = orchestrator.governance if orchestrator is not None else None
    metrics = SimulationMetrics(
        scenario=cfg.name,
        strategy=strategy,
        seed=seed,
        total_orders=len(orders),
        delivered_orders=len(delivered),
        unserved_orders=len(unserved),
        on_time_orders=len(on_time),
        on_time_rate_pct=round(100.0 * len(on_time) / max(1, len(orders)), 2),
        sla_breach_count=len(breached),
        total_lateness_min=round(sum(o.lateness for o in breached), 2),
        total_distance_km=round(total_dist, 2),
        operating_cost_usd=round(op_cost, 2),
        sla_penalty_usd=round(sla_pen, 2),
        unserved_penalty_usd=round(unserved_pen, 2),
        total_cost_usd=round(total_cost, 2),
        avg_solve_time_ms=round(float(np.mean(solve_times_ms)) if solve_times_ms else 0.0, 2),
        reopt_commits=reopt_commits,
        undelivered_orders=len(unserved),
        replan_commits=reopt_commits,
        replan_rejections=replan_rejections,
        escalations_held=escalations_held,
        auto_commits=gov.auto_commits if gov else 0,
        total_route_changes=total_route_changes,
        timeline=timeline,
    )
    return metrics, (gov.audit_ledger if gov else [])
