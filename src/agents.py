"""Governed Multi-Agent Exception Control Tower.

Four specialized, deterministic-plus-policy agents:
  1. MonitorAgent: Tracks corridor speed drift, new rush orders, and vehicle breakdowns.
  2. RiskTriageAgent: Computes live corridor risk multipliers and proactive stochastic safety buffers.
  3. OptimizerAgent: Runs Google OR-Tools rolling-horizon dynamic VRPTW with risk-adjusted matrices.
  4. GovernancePolicyAgent: Performs counterfactual shadow-mode evaluation of candidate vs. incumbent
     routes, applies L1/L2/L3 scoped autonomy guardrails, and writes an immutable audit ledger.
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
    """Counterfactual Shadow Sandbox + L1/L2/L3 Scoped Autonomy Engine."""

    def __init__(self) -> None:
        self.audit_ledger: List[DecisionAuditRecord] = []
        self.l3_auto_commits = 0
        self.l2_guarded_commits = 0
        self.l1_escalations = 0
        self.shadow_rejections = 0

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
        """Project total cost, SLA breaches, and unserved count for a candidate route plan."""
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
            # Return-to-depot leg cost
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
    def compute_route_churn(
        incumbent: Dict[str, List[str]], candidate: Dict[str, List[str]]
    ) -> float:
        all_vids = sorted(set(incumbent.keys()) | set(candidate.keys()))
        if not all_vids:
            return 0.0
        changed = sum(1 for vid in all_vids if incumbent.get(vid, []) != candidate.get(vid, []))
        return changed / len(all_vids)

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
    ) -> Tuple[Dict[str, List[str]], bool]:
        """Apply shadow-mode counterfactual check + L1/L2/L3 authority guardrails."""
        inc_cost, inc_breaches, inc_unserved = self.shadow_evaluate_plan(
            incumbent_routes, vehicles, pending_orders, orders_by_id,
            sim_time, corridor_multipliers, uncertainty_buffer,
        )
        cand_cost, cand_breaches, cand_unserved = self.shadow_evaluate_plan(
            candidate_routes, vehicles, pending_orders, orders_by_id,
            sim_time, corridor_multipliers, uncertainty_buffer,
        )
        savings = inc_cost - cand_cost
        churn = self.compute_route_churn(incumbent_routes, candidate_routes)

        # Decision policy:
        # 1) Mandatory rescue / unserved reduction -> L2 Guarded Commit (or L3 if also cheaper)
        if cand_unserved < inc_unserved:
            tier = "L3_AUTO_COMMIT" if savings >= 0 else "L2_GUARDED_COMMIT"
            if tier == "L3_AUTO_COMMIT":
                self.l3_auto_commits += 1
            else:
                self.l2_guarded_commits += 1
            rec = DecisionAuditRecord(
                sim_time=round(sim_time, 1),
                trigger_type=trigger_type,
                affected_corridors=affected_corridors,
                autonomy_tier=tier,
                action_taken="COMMIT_REOPTIMIZED",
                incumbent_proj_cost=round(inc_cost, 2),
                candidate_proj_cost=round(cand_cost, 2),
                projected_savings=round(savings, 2),
                incumbent_proj_breaches=inc_breaches,
                candidate_proj_breaches=cand_breaches,
                route_churn_ratio=round(churn, 3),
                solve_time_ms=round(solve_time_ms, 2),
                rationale=f"Rescued {inc_unserved - cand_unserved} unassigned/stranded order(s); projected delta {savings:+.2f} USD.",
            )
            self.audit_ledger.append(rec)
            return candidate_routes, True

        # 2) Clear net economic or SLA improvement within L3 autonomous guardrail
        if (savings >= 20.0 or (cand_breaches < inc_breaches and savings >= -30.0)) and churn <= 0.85:
            self.l3_auto_commits += 1
            rec = DecisionAuditRecord(
                sim_time=round(sim_time, 1),
                trigger_type=trigger_type,
                affected_corridors=affected_corridors,
                autonomy_tier="L3_AUTO_COMMIT",
                action_taken="COMMIT_REOPTIMIZED",
                incumbent_proj_cost=round(inc_cost, 2),
                candidate_proj_cost=round(cand_cost, 2),
                projected_savings=round(savings, 2),
                incumbent_proj_breaches=inc_breaches,
                candidate_proj_breaches=cand_breaches,
                route_churn_ratio=round(churn, 3),
                solve_time_ms=round(solve_time_ms, 2),
                rationale=f"Passed shadow counterfactual check: saved {savings:.2f} USD and {inc_breaches - cand_breaches} SLA breach(es).",
            )
            self.audit_ledger.append(rec)
            return candidate_routes, True

        # 3) High-churn / high-cost-delta shock -> L1 Human Escalation (retain incumbent safely in auto loop)
        if churn > 0.85 and savings > 0.0:
            self.l1_escalations += 1
            # In supervised control tower mode, L1 escalations with >$150 savings are approved by duty dispatcher
            approved = savings >= 150.0
            rec = DecisionAuditRecord(
                sim_time=round(sim_time, 1),
                trigger_type=trigger_type,
                affected_corridors=affected_corridors,
                autonomy_tier="L1_ESCALATE",
                action_taken="COMMIT_REOPTIMIZED" if approved else "ESCALATE_HUMAN",
                incumbent_proj_cost=round(inc_cost, 2),
                candidate_proj_cost=round(cand_cost, 2),
                projected_savings=round(savings, 2),
                incumbent_proj_breaches=inc_breaches,
                candidate_proj_breaches=cand_breaches,
                route_churn_ratio=round(churn, 3),
                solve_time_ms=round(solve_time_ms, 2),
                rationale=(
                    f"High fleet churn ({churn:.0%}) escalated to L1 duty dispatcher; "
                    + ("approved due to >$150 projected savings." if approved else "held incumbent to avoid unnecessary driver churn.")
                ),
            )
            self.audit_ledger.append(rec)
            return (candidate_routes, True) if approved else (incumbent_routes, False)

        # 4) Shadow rejection: candidate does not beat incumbent meaningfully -> avoid thrashing
        self.shadow_rejections += 1
        rec = DecisionAuditRecord(
            sim_time=round(sim_time, 1),
            trigger_type=trigger_type,
            affected_corridors=affected_corridors,
            autonomy_tier="NO_OP",
            action_taken="RETAIN_INCUMBENT",
            incumbent_proj_cost=round(inc_cost, 2),
            candidate_proj_cost=round(cand_cost, 2),
            projected_savings=round(savings, 2),
            incumbent_proj_breaches=inc_breaches,
            candidate_proj_breaches=cand_breaches,
            route_churn_ratio=round(churn, 3),
            solve_time_ms=round(solve_time_ms, 2),
            rationale=f"Shadow sandbox rejected re-dispatch (projected savings {savings:+.2f} USD below guardrail).",
        )
        self.audit_ledger.append(rec)
        return incumbent_routes, False


class ControlTowerOrchestrator:
    """Coordinates Monitor -> RiskTriage -> Optimizer -> GovernancePolicy agents."""

    def __init__(self) -> None:
        self.monitor = MonitorAgent()
        self.triage = RiskTriageAgent()
        self.governance = GovernancePolicyAgent()

    def handle_epoch_or_event(
        self,
        sim_time: float,
        trigger_type: str,
        vehicles: List[Vehicle],
        pending_orders: List[Order],
        orders_by_id: Dict[str, Order],
        shift_end: float,
        time_limit_ms: int = 350,
    ) -> Tuple[Dict[str, List[str]], bool, float]:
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
        chosen, committed = self.governance.evaluate_and_govern(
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
        return chosen, committed, solve_ms
