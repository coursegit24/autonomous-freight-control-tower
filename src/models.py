"""Core data models for the Autonomous Freight Disruption Control Tower."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class Order:
    order_id: str
    x: float
    y: float
    demand: int
    tw_start: float  # minutes from 08:00 shift start
    tw_end: float
    service_time: float
    release_time: float  # 0.0 for base orders, >0 for dynamic rush orders
    priority: str = "standard"  # "standard" or "express"
    corridor: str = "NE"
    # Realized execution fields
    status: str = "pending"  # pending, assigned, in_transit, delivered, unserved
    assigned_vehicle: Optional[str] = None
    arrival_time: Optional[float] = None
    completion_time: Optional[float] = None
    lateness: float = 0.0


@dataclass
class Vehicle:
    vehicle_id: str
    capacity: int
    x: float
    y: float
    available_time: float = 0.0
    remaining_capacity: int = 0
    status: str = "active"  # active, broken_down, returned
    route: List[str] = field(default_factory=list)  # ordered list of pending order_ids
    in_transit_order: Optional[str] = None
    in_transit_arrival: Optional[float] = None
    total_distance_km: float = 0.0
    total_active_min: float = 0.0
    completed_orders: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.remaining_capacity == 0:
            self.remaining_capacity = self.capacity


@dataclass
class CorridorDisruption:
    corridor: str
    start_time: float
    end_time: float
    delay_multiplier: float  # e.g. 2.5x travel time
    description: str


@dataclass
class BreakdownEvent:
    vehicle_id: str
    trigger_time: float
    description: str


@dataclass
class ScenarioConfig:
    name: str
    label: str
    n_vehicles: int = 8
    vehicle_capacity: int = 120
    n_base_orders: int = 36
    n_rush_orders: int = 4
    shift_duration_min: float = 540.0  # 9-hour shift (08:00 - 17:00)
    lognormal_sigma: float = 0.12
    corridor_disruptions: List[CorridorDisruption] = field(default_factory=list)
    breakdowns: List[BreakdownEvent] = field(default_factory=list)


@dataclass
class DecisionAuditRecord:
    sim_time: float
    trigger_type: str
    affected_corridors: List[str]
    autonomy_tier: str  # AUTO_COMMIT, REJECT_NO_OP, ESCALATE_HOLD
    action_taken: str   # COMMIT_REOPTIMIZED, RETAIN_INCUMBENT, HOLD_PENDING_HUMAN_APPROVAL
    incumbent_proj_cost: float
    candidate_proj_cost: float
    projected_savings: float
    incumbent_proj_breaches: int
    candidate_proj_breaches: int
    route_churn_ratio: float
    solve_time_ms: float
    rationale: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SimulationMetrics:
    scenario: str
    strategy: str
    seed: int
    total_orders: int
    delivered_orders: int
    unserved_orders: int
    on_time_orders: int
    on_time_rate_pct: float
    sla_breach_count: int
    total_lateness_min: float
    total_distance_km: float
    operating_cost_usd: float
    sla_penalty_usd: float
    unserved_penalty_usd: float
    total_cost_usd: float
    avg_solve_time_ms: float
    reopt_commits: int
    undelivered_orders: int = 0
    replan_commits: int = 0
    replan_rejections: int = 0
    escalations_held: int = 0
    auto_commits: int = 0
    total_route_changes: int = 0
    timeline: List[Dict[str, Any]] = field(default_factory=list)

    def to_summary_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d.pop("timeline", None)
        return d


# Simulated regional freight economic parameters (explicitly documented as prototype assumptions)
COST_PER_KM_USD = 1.85
COST_PER_ACTIVE_MIN_USD = 0.65
SLA_BREACH_BASE_USD = 45.0
SLA_BREACH_PER_MIN_USD = 1.50
UNSERVED_PENALTY_STANDARD_USD = 350.0
UNSERVED_PENALTY_EXPRESS_USD = 650.0
BASE_SPEED_KM_PER_MIN = 0.65  # ~39 km/h urban-regional average
DEPOT_XY: Tuple[float, float] = (25.0, 25.0)


def point_corridor(x: float, y: float) -> str:
    """Assign a coordinate on the 50x50 km metro grid to one of 4 freight corridors."""
    if x >= 25.0 and y >= 25.0:
        return "NE"  # Industrial Corridor
    if x >= 25.0 and y < 25.0:
        return "SE"  # Port & Intermodal Corridor
    if x < 25.0 and y >= 25.0:
        return "NW"  # Commercial Distribution
    return "SW"      # Suburban / Last-Mile


def manhattan_road_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """Blended Euclidean-Manhattan road distance approximation (circuity factor ~1.22)."""
    euclid = ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5
    manh = abs(x1 - x2) + abs(y1 - y2)
    return 0.65 * euclid + 0.35 * manh
