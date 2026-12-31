"""Governed Multi-Agent Exception Control Tower.

Four specialized agents (rule-based monitoring/triage, OR-Tools optimization, policy governance):
  1. MonitorAgent: Tracks corridor speed drift, new rush orders, and vehicle breakdowns.
  2. RiskTriageAgent: Computes live corridor risk multipliers and proactive stochastic safety buffers.
  3. OptimizerAgent: Runs Google OR-Tools rolling-horizon dynamic VRPTW with risk-adjusted matrices.
  4. GovernancePolicyAgent: Performs counterfactual shadow-mode evaluation of candidate vs. incumbent
     routes, applies AUTO_COMMIT / REJECT_NO_OP / ESCALATE_HOLD guardrails, and writes a structured JSON decision log.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from src.models import (
    COST_PER_ACTIVE_MIN_USD,
    COST_PER_KM_USD,
    DEPOT_XY,
    SLA_BREACH_BASE_USD,
    SLA_BREACH_PER_MIN_USD,
    UNSERVED_PENALTY_EXPRESS_USD,
    UNSERVED_PENALTY_STANDARD_USD,
    DecisionAuditRecord,
    Order,
    Vehicle,
    manhattan_road_distance,
)
from src.solver import effective_vehicle_state, estimated_travel_minutes, solve_dynamic_vrptw


class MonitorAgent:
    """Observes realized leg telemetry to detect corridor slowdowns and operational anomalies."""

    def __init__(self, ema_alpha: float = 0.45) -> None:
        self.ema_alpha = ema_alpha
        self.corridor_ratio_ema: Dict[str, float] = {"NE": 1.0, "SE": 1.0, "NW": 1.0, "SW": 1.0}
        self.active_alerts: Dict[str, float] = {}

    def record_leg_telemetry(self, corridor: str, nominal_min: float, realized_min: float) -> None:
        if nominal_min <= 0.1:
            return
        ratio = max(0.8, min(4.0, realized_min / nominal_min))
        prev = self.corridor_ratio_ema.get(corridor, 1.0)
        self.corridor_ratio_ema[corridor] = self.ema_alpha * ratio + (1.0 - self.ema_alpha) * prev

    def register_corridor_alert(self, corridor: str, severity_multiplier: float) -> None:
        self.active_alerts[corridor] = max(self.active_alerts.get(corridor, 1.0), severity_multiplier)

    def clear_expired_alerts(self, active_corridors: Dict[str, float]) -> None:
        self.active_alerts = dict(active_corridors)

    def get_observed_multipliers(self) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for c in ("NE", "SE", "NW", "SW"):
            out[c] = max(self.corridor_ratio_ema.get(c, 1.0), self.active_alerts.get(c, 1.0))
        return out


class RiskTriageAgent:
    """Translates telemetry & disruption state into risk-aware solver parameters."""

    def compute_risk_profile(
        self,
        observed_multipliers: Dict[str, float],
        pending_orders: List[Order],
        current_time: float,
    ) -> Tuple[Dict[str, float], float, List[str]]:
        affected = [c for c, m in observed_multipliers.items() if m >= 1.35]
        # Proactive stochastic buffer absorbs log-normal tail delays before SLA breaches cascade
        express_share = (
            sum(1 for o in pending_orders if o.priority == "express") / max(1, len(pending_orders))
        )
        tight_share = (
            sum(1 for o in pending_orders if (o.tw_end - current_time) <= 120.0)
            / max(1, len(pending_orders))
        )
        # Base 1.08x proactive quantile buffer, rising up to 1.16x under severe disruption or tight windows
        buffer = 1.08 + 0.04 * express_share + 0.04 * tight_share
        if affected:
            buffer = min(1.18, buffer + 0.02)
        return dict(observed_multipliers), buffer, affected


class GovernancePolicyAgent:
    """Counterfactual Shadow Sandbox with three honest, code-exercised decision states.

    AUTO_COMMIT   candidate clears the net-improvement threshold and driver churn is within guardrail.
    REJECT_NO_OP  candidate fails the net-improvement or churn-to-benefit guardrail (prevents thrashing).
    ESCALATE_HOLD candidate is beneficial but exceeds the autonomous churn guardrail: incumbent routes are
                  held and a pending human-approval packet is logged. No human approval is simulated.
    """

    CHURN_GUARDRAIL = 0.70  # max share of already-assigned pending stops that may change vehicle autonomously
    MIN_SAVINGS_USD = 20.0  # projected shadow savings needed for a candidate to count as beneficial

    def __init__(self, churn_guardrail: Optional[float] = None, min_savings_usd: Optional[float] = None) -> None:
        self.churn_guardrail = self.CHURN_GUARDRAIL if churn_guardrail is None else float(churn_guardrail)
        self.min_savings_usd = self.MIN_SAVINGS_USD if min_savings_usd is None else float(min_savings_usd)
        self.audit_ledger: List[DecisionAuditRecord] = []
        self.auto_commits = 0
        self.rejections = 0
        self.escalations_held = 0

    @staticmethod
    def shadow_evaluate_plan(
        routes: Dict[str, List[str]],
        vehicles: List[Vehicle],
        pending_orders: List[Order],
        orders_by_id: Dict[str, Order],
        current_time: float,
        corridor_multipliers: Dict[str, float],
        uncertainty_buffer: float,
    ) -> Tuple[float, int, int]:
        """Project total cost, SLA breaches, and unserved count for a candidate route plan
        (uses the optimizer's own planning assumptions, so it is a model-based check, not ground truth)."""
        assigned = set()
        total_cost = 0.0
        breaches = 0
        veh_map = {v.vehicle_id: v for v in vehicles if v.status == "active"}

        for vid, seq in routes.items():
            v = veh_map.get(vid)
            if v is None:
                continue
            cx, cy, t, _ = effective_vehicle_state(v, orders_by_id, current_time)
            for oid in seq:
                o = orders_by_id.get(oid)
                if o is None or o.status not in ("pending", "assigned"):
                    continue
                assigned.add(oid)
                dist = manhattan_road_distance(cx, cy, o.x, o.y)
                travel = estimated_travel_minutes(
                    cx, cy, o.x, o.y,
                    current_time=t,
                    corridor_multipliers=corridor_multipliers,
                    uncertainty_buffer=uncertainty_buffer,
                )
                arrival = max(t + travel, o.tw_start)
                late = max(0.0, arrival - o.tw_end)
                prio = 2.0 if o.priority == "express" else 1.0
                total_cost += dist * COST_PER_KM_USD + travel * COST_PER_ACTIVE_MIN_USD
                if late > 0.0:
                    breaches += 1
                    total_cost += (SLA_BREACH_BASE_USD + late * SLA_BREACH_PER_MIN_USD) * prio
                t = arrival + o.service_time
                cx, cy = o.x, o.y
            if seq:
                d_ret = manhattan_road_distance(cx, cy, DEPOT_XY[0], DEPOT_XY[1])
                t_ret = estimated_travel_minutes(
                    cx, cy, DEPOT_XY[0], DEPOT_XY[1],
                    current_time=t,
                    corridor_multipliers=corridor_multipliers,
                    uncertainty_buffer=uncertainty_buffer,
                )
                total_cost += d_ret * COST_PER_KM_USD + t_ret * COST_PER_ACTIVE_MIN_USD

        unserved = 0
        for o in pending_orders:
            if o.order_id not in assigned:
                unserved += 1
                total_cost += (
                    UNSERVED_PENALTY_EXPRESS_USD if o.priority == "express" else UNSERVED_PENALTY_STANDARD_USD
                )
        return total_cost, breaches, unserved

    @staticmethod
    def count_stop_reassignments(
        incumbent: Dict[str, List[str]], candidate: Dict[str, List[str]]
    ) -> Tuple[int, int]:
        """Return (stops moved to a different vehicle or dropped, already-assigned pending stops)."""
        inc_assign = {oid: vid for vid, seq in incumbent.items() for oid in seq}
        cand_assign = {oid: vid for vid, seq in candidate.items() for oid in seq}
        moved = sum(1 for oid, vid in inc_assign.items() if cand_assign.get(oid) != vid)
        return moved, len(inc_assign)

    def _record(self, **kw) -> None:
        self.audit_ledger.append(DecisionAuditRecord(**kw))

    def evaluate_and_govern(
        self,
        sim_time: float,
        trigger_type: str,
        affected_corridors: List[str],
        incumbent_routes: Dict[str, List[str]],
        candidate_routes: Dict[str, List[str]],
        vehicles: List[Vehicle],
        pending_orders: List[Order],
        orders_by_id: Dict[str, Order],
        corridor_multipliers: Dict[str, float],
        uncertainty_buffer: float,
        solve_time_ms: float,
    ) -> Tuple[Dict[str, List[str]], bool, str]:
        """Shadow-evaluate candidate vs incumbent and return (routes, committed, decision_state)."""
        inc_cost, inc_breaches, inc_unserved = self.shadow_evaluate_plan(
            incumbent_routes, vehicles, pending_orders, orders_by_id,
            sim_time, corridor_multipliers, uncertainty_buffer,
        )
        cand_cost, cand_breaches, cand_unserved = self.shadow_evaluate_plan(
            candidate_routes, vehicles, pending_orders, orders_by_id,
            sim_time, corridor_multipliers, uncertainty_buffer,
        )
        savings = inc_cost - cand_cost
        moved, n_assigned = self.count_stop_reassignments(incumbent_routes, candidate_routes)
        churn = moved / max(1, n_assigned)
        identical = all(
            incumbent_routes.get(k, []) == candidate_routes.get(k, [])
            for k in set(incumbent_routes) | set(candidate_routes)
        )

        beneficial = (not identical) and (
            cand_unserved < inc_unserved
            or savings >= self.min_savings_usd
            or (cand_breaches < inc_breaches and savings >= -30.0)
        )

        if beneficial and churn <= self.churn_guardrail:
            state, action, chosen, committed = "AUTO_COMMIT", "COMMIT_REOPTIMIZED", candidate_routes, True
            self.auto_commits += 1
            why = (f"Shadow check: projected delta {savings:+.2f} USD, unserved {inc_unserved}->{cand_unserved}, "
                   f"breaches {inc_breaches}->{cand_breaches}; {moved} stop reassignment(s) ({churn:.0%}) within guardrail.")
        elif beneficial:
            state, action, chosen, committed = "ESCALATE_HOLD", "HOLD_PENDING_HUMAN_APPROVAL", incumbent_routes, False
            self.escalations_held += 1
            why = (f"Beneficial candidate (projected delta {savings:+.2f} USD) exceeds autonomous churn guardrail: "
                   f"{moved} stop reassignment(s) ({churn:.0%} > {self.churn_guardrail:.0%}). Incumbent held; "
                   f"pending human-approval packet logged (no approval simulated).")
        else:
            state, action, chosen, committed = "REJECT_NO_OP", "RETAIN_INCUMBENT", incumbent_routes, False
            self.rejections += 1
            why = (f"Shadow check rejected re-dispatch: projected delta {savings:+.2f} USD, "
                   f"{moved} stop reassignment(s); below net-improvement guardrail.")

        self._record(
            sim_time=round(sim_time, 1),
            trigger_type=trigger_type,
            affected_corridors=affected_corridors,
            autonomy_tier=state,
            action_taken=action,
            incumbent_proj_cost=round(inc_cost, 2),
            candidate_proj_cost=round(cand_cost, 2),
            projected_savings=round(savings, 2),
            incumbent_proj_breaches=inc_breaches,
            candidate_proj_breaches=cand_breaches,
            route_churn_ratio=round(churn, 3),
            solve_time_ms=round(solve_time_ms, 2),
            rationale=why,
        )
        return chosen, committed, state


class ControlTowerOrchestrator:
    """Coordinates Monitor -> RiskTriage -> Optimizer -> GovernancePolicy agents."""

    def __init__(self, churn_guardrail: Optional[float] = None, min_savings_usd: Optional[float] = None) -> None:
        self.monitor = MonitorAgent()
        self.triage = RiskTriageAgent()
        self.governance = GovernancePolicyAgent(
            churn_guardrail=churn_guardrail, min_savings_usd=min_savings_usd
        )

    def handle_epoch_or_event(
        self,
        sim_time: float,
        trigger_type: str,
        vehicles: List[Vehicle],
        pending_orders: List[Order],
        orders_by_id: Dict[str, Order],
        shift_end: float,
        time_limit_ms: int = 350,
    ) -> Tuple[Dict[str, List[str]], bool, float, str]:
        observed = self.monitor.get_observed_multipliers()
        risk_mults, buffer, affected = self.triage.compute_risk_profile(
            observed, pending_orders, sim_time
        )
        incumbent = {v.vehicle_id: list(v.route) for v in vehicles if v.status == "active"}
        candidate, solve_ms = solve_dynamic_vrptw(
            vehicles=vehicles,
            pending_orders=pending_orders,
            orders_by_id=orders_by_id,
            current_time=sim_time,
            shift_end=shift_end,
            corridor_multipliers=risk_mults,
            uncertainty_buffer=buffer,
            time_limit_ms=time_limit_ms,
        )
        chosen, committed, state = self.governance.evaluate_and_govern(
            sim_time=sim_time,
            trigger_type=trigger_type,
            affected_corridors=affected,
            incumbent_routes=incumbent,
            candidate_routes=candidate,
            vehicles=vehicles,
            pending_orders=pending_orders,
            orders_by_id=orders_by_id,
            corridor_multipliers=risk_mults,
            uncertainty_buffer=buffer,
            solve_time_ms=solve_ms,
        )
        return chosen, committed, solve_ms, state
