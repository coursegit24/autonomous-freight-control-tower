"""Generate executive-grade engineering visuals from measured benchmark results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np


PALETTE = {
    "static_append": "#94A3B8",
    "smart_insertion": "#475569",
    "rolling_ortools_blind": "#2563EB",
    "rolling_ortools_telemetry_nogov": "#D97706",
    "governed_control_tower": "#0F766E",
}
LABELS = {
    "static_append": "Static + Append (weak ref.)",
    "smart_insertion": "Static + Cheapest Insertion (strong baseline)",
    "rolling_ortools_blind": "Rolling OR-Tools, no telemetry",
    "rolling_ortools_telemetry_nogov": "Rolling OR-Tools + telemetry, governance OFF",
    "governed_control_tower": "Control Tower: telemetry + governance ON",
}
STRATEGIES = list(PALETTE)


def make_architecture_diagram(out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(13.2, 6.8), dpi=180)
    ax.set_xlim(0, 13.2)
    ax.set_ylim(0, 6.8)
    ax.axis("off")
    fig.patch.set_facecolor("#F8FAFC")

    ax.text(
        6.6, 6.40,
        "Autonomous Freight Disruption Control Tower — Hybrid Neuro-Symbolic Architecture",
        ha="center", va="center", fontsize=14, fontweight="bold", color="#0F172A"
    )
    ax.text(
        6.6, 6.02,
        "Time-Bounded OR-Tools Rolling-Horizon Optimization Wrapped in Shadow-Mode Governance (AUTO_COMMIT / REJECT_NO_OP / ESCALATE_HOLD)",
        ha="center", va="center", fontsize=10, color="#475569"
    )

    def box(x, y, w, h, title, body, fc, ec, title_c="#0F172A"):
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.14",
            facecolor=fc, edgecolor=ec, linewidth=1.8
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 0.26, title, ha="center", va="top",
                fontsize=9.5, fontweight="bold", color=title_c)
        ax.text(x + w / 2, y + h - 0.58, body, ha="center", va="top",
                fontsize=8.1, color="#334155", linespacing=1.35)

    def arrow(x1, y1, x2, y2, label=""):
        ax.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(arrowstyle="-|>,head_width=0.26,head_length=0.42",
                            color="#334155", lw=1.6)
        )
        if label:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            ax.text(mx, my + 0.14, label, ha="center", va="bottom",
                    fontsize=7.7, fontweight="bold", color="#1E293B",
                    bbox=dict(boxstyle="round,pad=0.14", fc="#F8FAFC", ec="none"))

    box(
        0.35, 3.25, 2.75, 2.25,
        "1. Stochastic Digital Twin",
        "• 50x50 km Metro Grid (4 Corridors)\n"
        "• Time-of-Day Congestion Waves\n"
        "• Log-Normal Delay Noise\n"
        "• Dynamic Rush Orders\n"
        "• Corridor Outages & Breakdowns",
        "#EFF6FF", "#2563EB", "#1D4ED8"
    )
    box(
        3.75, 4.15, 2.65, 1.45,
        "2. Monitor Agent",
        "• Realized vs. Nominal Leg EMA\n"
        "• Live Corridor Outage Feed\n"
        "• Breakdown & ETA Drift Triggers",
        "#F0FDFA", "#0F766E", "#0F766E"
    )
    box(
        7.0, 4.15, 2.65, 1.45,
        "3. Risk Triage Agent",
        "• Corridor Risk Multipliers\n"
        "• Proactive Stochastic Buffer\n"
        "• Express & Tight-SLA Cushion",
        "#F0FDFA", "#0F766E", "#0F766E"
    )
    box(
        3.75, 1.85, 5.9, 1.65,
        "4. Optimizer Agent: OR-Tools Dynamic VRPTW",
        "• Post-In-Transit Vehicle State Locking (x, y, ready_time, remaining_cap)\n"
        "• Hard Capacity & Time-Window Constraints + Priority-Weighted Soft SLA Penalties\n"
        "• Guided Local Search, 120 ms time limit per re-optimization",
        "#FEF3C7", "#D97706", "#B45309"
    )
    box(
        10.25, 2.15, 2.6, 3.45,
        "5. Governance Policy Agent",
        "Counterfactual Shadow Sandbox:\n"
        "Candidate vs. Incumbent Plan\n\n"
        "Decision States (all exercised):\n"
        "• AUTO_COMMIT: improves plan,\n"
        "   driver churn within guardrail\n"
        "• REJECT_NO_OP: low-value churn\n"
        "• ESCALATE_HOLD: churn above guardrail,\n"
        "   hold + pending human packet",
        "#FDF2F8", "#BE185D", "#9D174D"
    )
    box(
        0.35, 0.42, 12.5, 0.95,
        "6. Structured JSON Decision Log & Closed-Loop Fleet Execution",
        "Each decision records: timestamp | trigger | corridors | state (AUTO_COMMIT / REJECT_NO_OP / ESCALATE_HOLD) | "
        "projected cost & SLA breaches | churn ratio | solve latency | rationale",
        "#F1F5F9", "#475569", "#0F172A"
    )

    arrow(3.10, 4.85, 3.75, 4.85, "Telemetry")
    arrow(6.40, 4.85, 7.00, 4.85, "Alerts")
    arrow(8.32, 4.15, 8.32, 3.50, "Risk Matrix")
    arrow(9.65, 2.75, 10.25, 3.30, "Candidate")
    arrow(11.55, 2.15, 11.55, 1.37, "Audit + Action")
    arrow(1.72, 1.37, 1.72, 3.25, "Committed Routes")

    plt.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def make_benchmark_comparison(data: Dict[str, Any], out_path: Path) -> None:
    summary = data["summary"]
    scenarios = [
        ("normal_operations", "Normal\nOperations"),
        ("demand_surge", "Mid-Shift\nDemand Surge"),
        ("corridor_disruption", "Port/Industrial\nCorridor Outage"),
        ("compounding_crisis", "Compounding\nCrisis"),
    ]
    lookup = {(r["scenario"], r["strategy"]): r for r in summary}
    n_seeds = data["metadata"].get("seeds", [])

    fig, axes = plt.subplots(1, 3, figsize=(18.0, 5.8), dpi=170)
    fig.patch.set_facecolor("#FFFFFF")
    x = np.arange(len(scenarios))
    n = len(STRATEGIES)
    w = 0.16

    def offsets(i):
        return (i - (n - 1) / 2) * w

    ax = axes[0]
    for i, strat in enumerate(STRATEGIES):
        vals = [lookup[(sc, strat)]["total_cost_usd_mean"] for sc, _ in scenarios]
        errs = [lookup[(sc, strat)]["total_cost_usd_std"] for sc, _ in scenarios]
        ax.bar(x + offsets(i), vals, width=w, yerr=errs, capsize=2, color=PALETTE[strat],
               label=LABELS[strat], edgecolor="#FFFFFF", linewidth=0.6, error_kw=dict(ecolor="#334155", lw=0.8))
    ax.set_title("Total Shift Cost (Operating + SLA + Undelivered Penalties)", fontsize=10.5, fontweight="bold", pad=10)
    ax.set_ylabel("Mean Total Cost per Shift (USD)", fontsize=9.5, color="#334155")
    max_y = max(r["total_cost_usd_mean"] + r["total_cost_usd_std"] for r in summary)
    ax.set_ylim(0, max_y * 1.12)

    ax2 = axes[1]
    for i, strat in enumerate(STRATEGIES):
        vals = [lookup[(sc, strat)]["on_time_rate_pct_mean"] for sc, _ in scenarios]
        und = [lookup[(sc, strat)]["undelivered_orders_mean"] for sc, _ in scenarios]
        bars = ax2.bar(x + offsets(i), vals, width=w, color=PALETTE[strat], edgecolor="#FFFFFF", linewidth=0.6)
        for bar, v, u in zip(bars, vals, und):
            ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.8, f"{v:.0f}", ha="center", va="bottom",
                     fontsize=6.6, fontweight="bold", color="#1E293B", rotation=90)
            if u >= 0.05:
                ax2.text(bar.get_x() + bar.get_width() / 2, 3, f"u={u:.1f}", ha="center", va="bottom",
                         fontsize=6.2, color="#FFFFFF", rotation=90, fontweight="bold")
    ax2.set_title("On-Time Delivery (%) — labels: u = mean undelivered orders", fontsize=10.5, fontweight="bold", pad=10)
    ax2.set_ylabel("Mean On-Time Delivery Rate (%)", fontsize=9.5, color="#334155")
    ax2.set_ylim(0, 118)

    ax3 = axes[2]
    pair = ["rolling_ortools_telemetry_nogov", "governed_control_tower"]
    w3 = 0.34
    for j, strat in enumerate(pair):
        vals = [lookup[(sc, strat)]["total_route_changes_mean"] for sc, _ in scenarios]
        bars = ax3.bar(x + (j - 0.5) * w3, vals, width=w3, color=PALETTE[strat], label=LABELS[strat],
                       edgecolor="#FFFFFF", linewidth=0.6)
        for bar, v in zip(bars, vals):
            ax3.text(bar.get_x() + bar.get_width() / 2, v + 1.5, f"{v:.0f}", ha="center", va="bottom",
                     fontsize=8, fontweight="bold", color="#1E293B")
    for k, (sc, _) in enumerate(scenarios):
        red = lookup[(sc, "governed_control_tower")]["gov_on_vs_off_churn_reduction_pct"]
        top = max(lookup[(sc, p_)]["total_route_changes_mean"] for p_ in pair)
        ax3.text(k, top + 14, f"{red:+.0f}% churn" if red < 0 else f"-{red:.0f}% churn", ha="center",
                 va="bottom", fontsize=9, fontweight="bold", color="#0F766E" if red >= 0 else "#B91C1C")
    ax3.set_title("Governance Ablation: Stop-to-Vehicle Reassignments (same telemetry)", fontsize=10.5, fontweight="bold", pad=10)
    ax3.set_ylabel("Mean Route Plan Changes per Shift", fontsize=9.5, color="#334155")
    ax3.set_ylim(0, max(r["total_route_changes_mean"] for r in summary if r["strategy"] in pair) * 1.3 + 5)
    ax3.legend(loc="upper left", frameon=False, fontsize=8)

    for a_ in axes:
        a_.set_xticks(x)
        a_.set_xticklabels([lbl for _, lbl in scenarios], fontsize=9)
        a_.grid(axis="y", linestyle="--", alpha=0.35)
        a_.spines["top"].set_visible(False)
        a_.spines["right"].set_visible(False)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=5, frameon=False, fontsize=8.8)
    fig.suptitle(
        f"Measured Simulation Benchmark ({data['metadata']['total_runs']} Full-Shift Runs: 4 Stress Regimes x 5 Strategies x {len(n_seeds)} Seeds; "
        "seeded simulation with time-bounded OR-Tools search)",
        fontsize=12.0, fontweight="bold", y=1.07, color="#0F172A",
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def make_disruption_timeline(data: Dict[str, Any], audit: List[Dict[str, Any]], out_path: Path) -> None:
    tl = data["timelines_seed0"]["compounding_crisis"]
    strategies = ["static_append", "smart_insertion", "rolling_ortools_blind",
                  "rolling_ortools_telemetry_nogov", "governed_control_tower"]

    fig, axes = plt.subplots(2, 1, figsize=(12.2, 6.8), dpi=180, sharex=True, gridspec_kw={"height_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor("#FFFFFF")

    ax = axes[0]
    max_b = 0
    for strat in strategies:
        pts = tl[strat]
        ts = [p["time_min"] for p in pts]
        br = [p["breaches"] for p in pts]
        max_b = max(max_b, max(br))
        ax.plot(ts, br, marker="o", markersize=4.5, lw=2.3, color=PALETTE[strat], label=LABELS[strat])

    ax.axvspan(90, 330, color="#FEE2E2", alpha=0.35, label="SE Port Outage (2.6x delay)")
    ax.axvspan(210, 390, color="#FEF3C7", alpha=0.35, label="NW Weather Slowdown (1.9x)")
    for b_t, b_lbl in [(135, "TRK-02 Breakdown"), (255, "TRK-05 Breakdown")]:
        ax.axvline(b_t, color="#DC2626", linestyle="--", lw=1.3, alpha=0.85)
        ax.text(b_t + 5, max_b * 0.90, b_lbl, fontsize=8.3, fontweight="bold", color="#991B1B")

    ax.set_ylim(-0.5, max_b * 1.15)
    ax.set_ylabel("Cumulative SLA Breaches", fontsize=9.5, fontweight="bold", color="#1E293B")
    ax.set_title(
        "Compounding Crisis Operational Trace (Seed 101): SLA Breaches & Governed Control-Tower Actions",
        fontsize=11.3, fontweight="bold", pad=10, color="#0F172A"
    )
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.legend(loc="upper left", fontsize=8.2, ncol=2, frameon=True, facecolor="#FFFFFF", framealpha=0.92)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax2 = axes[1]
    tier_y = {"REJECT_NO_OP": 0, "ESCALATE_HOLD": 1, "AUTO_COMMIT": 2}
    tier_colors = {
        "REJECT_NO_OP": "#94A3B8",
        "ESCALATE_HOLD": "#D97706",
        "AUTO_COMMIT": "#0F766E",
    }
    for rec in audit:
        t = rec["sim_time"]
        tier = rec["autonomy_tier"]
        y = tier_y.get(tier, 0)
        sav = rec["projected_savings"]
        sz = 45 + min(200, max(0.0, sav) * 0.12)
        ax2.scatter(t, y, s=sz, color=tier_colors[tier], edgecolor="#0F172A", linewidth=0.7, zorder=4)

    for b_t in (135, 255):
        ax2.axvline(b_t, color="#DC2626", linestyle="--", lw=1.1, alpha=0.65)
    ax2.set_yticks([0, 1, 2])
    ax2.set_yticklabels(["REJECT_NO_OP\n(Shadow Reject)", "ESCALATE_HOLD\n(Pending Human)", "AUTO_COMMIT"], fontsize=8.6)
    ax2.set_xlabel("Shift Elapsed Time (Minutes from 08:00 Start; 540 min = 17:00)", fontsize=9.5, color="#334155")
    ax2.set_ylabel("Governance Decision", fontsize=9.5, fontweight="bold", color="#1E293B")
    ax2.set_ylim(-0.6, 2.6)
    ax2.grid(True, axis="x", linestyle="--", alpha=0.3)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.text(
        0.99, 0.06, "Marker size scaled by projected shadow-sandbox cost savings (USD)",
        transform=ax2.transAxes, ha="right", va="bottom", fontsize=8.0, color="#475569", style="italic"
    )

    plt.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    results_path = Path("results/benchmark_results.json")
    audit_path = Path("results/sample_audit_ledger.json")
    assets_dir = Path("docs/assets")
    assets_dir.mkdir(parents=True, exist_ok=True)

    with open(results_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)

    make_architecture_diagram(assets_dir / "01_architecture_diagram.png")
    make_benchmark_comparison(data, assets_dir / "02_benchmark_comparison.png")
    make_disruption_timeline(data, audit, assets_dir / "03_disruption_timeline_trace.png")
    print("Generated 3 PNG visuals in docs/assets/.")


if __name__ == "__main__":
    main()
