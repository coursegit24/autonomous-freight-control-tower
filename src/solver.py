"""Google OR-Tools Dynamic VRPTW Solver and Baseline Greedy Patcher."""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from src.models import (
    BASE_SPEED_KM_PER_MIN,
    COST_PER_ACTIVE_MIN_USD,
    COST_PER_KM_USD,
    DEPOT_XY,
    SLA_BREACH_BASE_USD,
    SLA_BREACH_PER_MIN_USD,
    UNSERVED_PENALTY_EXPRESS_USD,
    UNSERVED_PENALTY_STANDARD_USD,
    Order,
    Vehicle,
    manhattan_road_distance,
    point_corridor,
)


def time_of_day_congestion(t_min: float) -> float:
    """Deterministic baseline urban congestion wave (SVRPBench-inspired)."""
    if 30.0 <= t_min <= 120.0:
        return 1.25
    if 420.0 <= t_min <= 540.0:
        return 1.30
    return 1.0


def estimated_travel_minutes(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    current_time: float,
    corridor_multipliers: Optional[Dict[str, float]] = None,
    uncertainty_buffer: float = 1.0,
) -> float:
    """Deterministic planning estimate of travel time between two points."""
    dist = manhattan_road_distance(x1, y1, x2, y2)
    base_min = dist / BASE_SPEED_KM_PER_MIN
    tod = time_of_day_congestion(current_time)
    c1 = point_corridor(x1, y1)
    c2 = point_corridor(x2, y2)
    cm = 1.0
    if corridor_multipliers:
        cm = 0.5 * (corridor_multipliers.get(c1, 1.0) + corridor_multipliers.get(c2, 1.0))
    return base_min * tod * cm * uncertainty_buffer


def effective_vehicle_state(
    v: Vehicle, orders_by_id: Dict[str, Order], current_time: float
) -> Tuple[float, float, float, int]:
    """Return (start_x, start_y, ready_time, effective_remaining_capacity) accounting for in-transit leg."""
    if v.in_transit_order is not None and v.in_transit_order in orders_by_id:
        ito = orders_by_id[v.in_transit_order]
        ready = max(current_time, (v.in_transit_arrival or current_time) + ito.service_time)
        rem_cap = max(0, v.remaining_capacity - ito.demand)
        return ito.x, ito.y, ready, rem_cap
    return v.x, v.y, max(current_time, v.available_time), max(0, v.remaining_capacity)


def solve_dynamic_vrptw(
    vehicles: List[Vehicle],
    pending_orders: List[Order],
    orders_by_id: Dict[str, Order],
    current_time: float,
    shift_end: float = 540.0,
    corridor_multipliers: Optional[Dict[str, float]] = None,
    uncertainty_buffer: float = 1.0,
    time_limit_ms: int = 260,
) -> Tuple[Dict[str, List[str]], float]:
    """Solve rolling-horizon Dynamic VRPTW using Google OR-Tools.

    Each active vehicle starts from its exact post-in-transit (x, y, ready_time, remaining_cap)
    and returns to the central depot. Unvisited orders may only be dropped at a steep
    disjunction penalty so the solver always returns a hard-feasible plan.
    """
    t0 = time.perf_counter()
    active_vehicles = [v for v in vehicles if v.status == "active"]
    if not active_vehicles or not pending_orders:
        return {v.vehicle_id: [] for v in active_vehicles}, (time.perf_counter() - t0) * 1000.0

    n_veh = len(active_vehicles)
    depot_idx = n_veh
    order_offset = n_veh + 1
    n_orders = len(pending_orders)
    n_nodes = order_offset + n_orders

    veh_states = [effective_vehicle_state(v, orders_by_id, current_time) for v in active_vehicles]

    coords: List[Tuple[float, float]] = [(sx, sy) for sx, sy, _, _ in veh_states]
    coords.append(DEPOT_XY)
    for o in pending_orders:
        coords.append((o.x, o.y))

    starts = list(range(n_veh))
    ends = [depot_idx] * n_veh

    manager = pywrapcp.RoutingIndexManager(n_nodes, n_veh, starts, ends)
    routing = pywrapcp.RoutingModel(manager)

    dist_cost_mat: List[List[int]] = [[0] * n_nodes for _ in range(n_nodes)]
    time_mat: List[List[int]] = [[0] * n_nodes for _ in range(n_nodes)]

    for i in range(n_nodes):
        xi, yi = coords[i]
        service_i = pending_orders[i - order_offset].service_time if i >= order_offset else 0.0
        for j in range(n_nodes):
            if i == j:
                continue
            xj, yj = coords[j]
            d_km = manhattan_road_distance(xi, yi, xj, yj)
            t_min = estimated_travel_minutes(
                xi, yi, xj, yj,
                current_time=current_time,
                corridor_multipliers=corridor_multipliers,
                uncertainty_buffer=uncertainty_buffer,
            )
            arc_usd = d_km * COST_PER_KM_USD + t_min * COST_PER_ACTIVE_MIN_USD
            dist_cost_mat[i][j] = int(round(arc_usd * 10))
            time_mat[i][j] = int(round((t_min + service_i) * 10))

    def cost_cb(from_index: int, to_index: int) -> int:
        return dist_cost_mat[manager.IndexToNode(from_index)][manager.IndexToNode(to_index)]

    transit_cost_idx = routing.RegisterTransitCallback(cost_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_cost_idx)

    demands = [0] * order_offset + [o.demand for o in pending_orders]

    def demand_cb(from_index: int) -> int:
        return demands[manager.IndexToNode(from_index)]

    demand_idx = routing.RegisterUnaryTransitCallback(demand_cb)
    routing.AddDimensionWithVehicleCapacity(
        demand_idx,
        0,
        [cap for _, _, _, cap in veh_states],
        True,
        "Capacity",
    )

    def time_cb(from_index: int, to_index: int) -> int:
        return time_mat[manager.IndexToNode(from_index)][manager.IndexToNode(to_index)]

    time_idx = routing.RegisterTransitCallback(time_cb)
    horizon = int(round((shift_end + 180.0) * 10))
    routing.AddDimension(
        time_idx,
        horizon,
        horizon,
        False,
        "Time",
    )
    time_dim = routing.GetDimensionOrDie("Time")

    for v_idx, (_, _, ready_t, _) in enumerate(veh_states):
        start_idx = routing.Start(v_idx)
        ready = int(round(min(ready_t, shift_end + 150.0) * 10))
        time_dim.CumulVar(start_idx).SetRange(ready, horizon)

    for o_idx, o in enumerate(pending_orders):
        node = order_offset + o_idx
        idx = manager.NodeToIndex(node)
        tw_s = int(round(o.tw_start * 10))
        # Proactive SLA cushion when uncertainty_buffer > 1.0: aim slightly before hard deadline
        cushion = 6.0 if uncertainty_buffer > 1.02 else 0.0
        tw_e = int(round(max(o.tw_start, o.tw_end - cushion) * 10))
        time_dim.CumulVar(idx).SetRange(tw_s, horizon)
        prio_mult = 2.0 if o.priority == "express" else 1.0
        # Strong linear surrogate for base breach fee ($45/$90) + per-min lateness ($1.50/$3.00)
        soft_pen = int(round((SLA_BREACH_PER_MIN_USD + SLA_BREACH_BASE_USD / 8.0) * prio_mult))
        time_dim.SetCumulVarSoftUpperBound(idx, tw_e, soft_pen)

        drop_pen = int(
            round(
                (UNSERVED_PENALTY_EXPRESS_USD if o.priority == "express" else UNSERVED_PENALTY_STANDARD_USD) * 10
            )
        )
        routing.AddDisjunction([idx], drop_pen)

    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    search_params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    search_params.time_limit.FromMilliseconds(time_limit_ms)

    solution = routing.SolveWithParameters(search_params)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    routes: Dict[str, List[str]] = {v.vehicle_id: [] for v in active_vehicles}
    if solution is None:
        return routes, elapsed_ms

    for v_idx, v in enumerate(active_vehicles):
        index = routing.Start(v_idx)
        seq: List[str] = []
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            if node >= order_offset:
                seq.append(pending_orders[node - order_offset].order_id)
            index = solution.Value(routing.NextVar(index))
        routes[v.vehicle_id] = seq

    return routes, elapsed_ms


def greedy_patch_orders(
    vehicles: List[Vehicle],
    unassigned_orders: List[Order],
    orders_by_id: Dict[str, Order],
    current_time: float,
) -> Tuple[Dict[str, List[str]], float]:
    """Legacy TMS baseline: keep existing routes frozen, append new/stranded orders greedily."""
    t0 = time.perf_counter()
    active_vehicles = [v for v in vehicles if v.status == "active"]
    routes: Dict[str, List[str]] = {v.vehicle_id: list(v.route) for v in active_vehicles}
    eff_cap: Dict[str, int] = {}
    cap_used: Dict[str, int] = {}
    for v in active_vehicles:
        _, _, _, rem_c = effective_vehicle_state(v, orders_by_id, current_time)
        eff_cap[v.vehicle_id] = rem_c
        cap_used[v.vehicle_id] = sum(orders_by_id[oid].demand for oid in v.route if oid in orders_by_id)
    veh_map = {v.vehicle_id: v for v in active_vehicles}

    for o in sorted(unassigned_orders, key=lambda x: (x.tw_end, x.order_id)):
        best_vid: Optional[str] = None
        best_score = float("inf")
        for vid, v in veh_map.items():
            if cap_used[vid] + o.demand > eff_cap[vid]:
                continue
            if routes[vid]:
                last_o = orders_by_id[routes[vid][-1]]
                lx, ly = last_o.x, last_o.y
            else:
                lx, ly, _, _ = effective_vehicle_state(v, orders_by_id, current_time)
            dist = manhattan_road_distance(lx, ly, o.x, o.y)
            score = dist + len(routes[vid]) * 4.5
            if score < best_score:
                best_score = score
                best_vid = vid
        if best_vid is not None:
            routes[best_vid].append(o.order_id)
            cap_used[best_vid] += o.demand

    return routes, (time.perf_counter() - t0) * 1000.0
