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
        "Autonomous Freight Disruption Control Tower — Hybrid Optimization-and-Policy Architecture",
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
    fig.suptitle(
        f"Measured Simulation Benchmark ({data['metadata']['total_runs']} Full-Shift Runs: 4 Stress Regimes x 5 Strategies x {len(n_seeds)} Seeds; "
        "seeded simulation with time-bounded OR-Tools search)",
        fontsize=12.0, fontweight="bold", y=0.99, color="#0F172A",
    )
    plt.tight_layout(rect=(0, 0.07, 1, 0.95))
    # Legend in its own row below the panels so it never overlaps panel titles or bars.
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=5, frameon=False, fontsize=8.8)
    fig.savefig(out_path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def make_disruption_timeline(data: Dict[str, Any], audit: List[Dict[str, Any]], out_path: Path) -> None:
    """Compounding Crisis: 20-seed mean cumulative SLA breaches (+/-1 SD) and mean governance decisions."""
    strategies = ["static_append", "smart_insertion", "rolling_ortools_blind",
                  "rolling_ortools_telemetry_nogov", "governed_control_tower"]
    all_tl = data["compounding_crisis_timelines_all_seeds"]
    decisions = data["compounding_crisis_governed_decisions_all_seeds"]
    n_seeds = len(all_tl["governed_control_tower"])

    fig, axes = plt.subplots(2, 1, figsize=(12.6, 9.2), dpi=180, sharex=True,
                             gridspec_kw={"height_ratios": [1.45, 1.0]})
    fig.patch.set_facecolor("#FFFFFF")

    ax = axes[0]
    ax.axvspan(90, 330, color="#FEE2E2", alpha=0.35, zorder=0)
    ax.axvspan(210, 390, color="#FEF3C7", alpha=0.40, zorder=0)
    top = 0.0
    line_handles = []
    for strat in strategies:
        per_seed = all_tl[strat]
        seeds = sorted(per_seed, key=int)
        ts = np.array([p["time_min"] for p in per_seed[seeds[0]]], dtype=float)
        mat = np.array([[p["breaches"] for p in per_seed[sd]] for sd in seeds], dtype=float)
        mean = mat.mean(axis=0)
        sd = mat.std(axis=0)
        ax.fill_between(ts, np.maximum(mean - sd, 0.0), mean + sd, color=PALETTE[strat], alpha=0.10,
                        linewidth=0, zorder=1)
        (ln,) = ax.plot(ts, mean, marker="o", markersize=4.2, lw=2.3, color=PALETTE[strat], zorder=3)
        line_handles.append(ln)
        top = max(top, float((mean + sd).max()))

    # Headroom above the curves holds the disruption-window and breakdown labels.
    ax.set_ylim(-0.4, top * 1.42)
    label_y = top * 1.30
    ax.text(210, label_y, "SE Port Outage\n(2.6x, min 90-330)", ha="center", va="center", fontsize=8.2,
            color="#991B1B", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", fc="#FFFFFF", ec="#FCA5A5", alpha=0.9))
    ax.text(352, label_y, "NW Slowdown\n(1.9x, min 210-390)", ha="center", va="center", fontsize=8.2,
            color="#92400E", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", fc="#FFFFFF", ec="#FCD34D", alpha=0.9))
    for b_t, b_lbl, dx in [(135, "TRK-02 breakdown (min 135)", -6), (255, "TRK-05 breakdown (min 255)", 6)]:
        ax.axvline(b_t, color="#DC2626", linestyle="--", lw=1.2, alpha=0.8, zorder=2)
        ax.text(b_t + dx, top * 1.12, b_lbl, ha="right" if dx < 0 else "left", va="center", fontsize=8.2,
                fontweight="bold", color="#991B1B",
                bbox=dict(boxstyle="round,pad=0.2", fc="#FFFFFF", ec="none", alpha=0.85))

    ax.set_ylabel(f"Cumulative SLA Breaches\n(mean of {n_seeds} seeds)", fontsize=9.5, fontweight="bold",
                  color="#1E293B")
    ax.set_title(
        f"Compounding Crisis: Mean Cumulative SLA Breaches Across {n_seeds} Seeds (shaded band = +/-1 SD)",
        fontsize=11.3, fontweight="bold", pad=10, color="#0F172A",
    )
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Legend sits in its own row between the two panels: no overlap with curves or labels.
    span_handles = [
        patches.Patch(facecolor="#FEE2E2", edgecolor="#FCA5A5", label="SE Port Outage window"),
        patches.Patch(facecolor="#FEF3C7", edgecolor="#FCD34D", label="NW Slowdown window"),
        plt.Line2D([0], [0], color="#DC2626", linestyle="--", lw=1.2, label="Truck breakdown"),
        patches.Patch(facecolor="#64748B", alpha=0.15, label="+/-1 SD across seeds"),
    ]
    ax.legend(handles=line_handles + span_handles,
              labels=[LABELS[s_] for s_ in strategies] + [h.get_label() for h in span_handles],
              loc="upper center", bbox_to_anchor=(0.5, -0.06), ncol=3, frameon=False, fontsize=8.4,
              columnspacing=1.6, handlelength=2.2)

    # Lower panel: mean governance decisions per 30-minute bin across the same seeds.
    ax2 = axes[1]
    states = [("AUTO_COMMIT", "#0F766E"), ("REJECT_NO_OP", "#94A3B8"), ("ESCALATE_HOLD", "#D97706")]
    edges = np.arange(0, 571, 30, dtype=float)
    centers = edges[:-1] + 15
    width = 8.0
    seed_keys = sorted(decisions, key=int)
    totals = {}
    for j, (state, color) in enumerate(states):
        counts = []
        for sd in seed_keys:
            times = [r["sim_time"] for r in decisions[sd] if r["autonomy_tier"] == state]
            h, _ = np.histogram(times, bins=edges)
            counts.append(h)
        counts = np.array(counts, dtype=float)
        mean_c = counts.mean(axis=0)
        totals[state] = counts.sum(axis=1).mean()
        ax2.bar(centers + (j - 1) * width, mean_c, width=width, color=color, edgecolor="#FFFFFF",
                label=f"{state} (mean {totals[state]:.2f} per shift)")
    for b_t in (135, 255):
        ax2.axvline(b_t, color="#DC2626", linestyle="--", lw=1.1, alpha=0.65)
    ax2.set_xlabel("Shift Elapsed Time (minutes from 08:00 start; 540 min = 17:00)", fontsize=9.5, color="#334155")
    ax2.set_ylabel(f"Governance Decisions\n(mean per 30-min bin, {len(seed_keys)} seeds)", fontsize=9.2,
                   fontweight="bold", color="#1E293B")
    ax2.set_title("Governed Control Tower: Mean Governance Decisions per 30-Minute Bin", fontsize=10.5,
                  fontweight="bold", pad=8, color="#0F172A")
    ax2.set_xlim(-5, 560)
    ax2.set_ylim(0, ax2.get_ylim()[1] * 1.25)
    ax2.legend(loc="upper right", frameon=False, fontsize=8.4, ncol=3)
    ax2.grid(True, axis="y", linestyle="--", alpha=0.3)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout(h_pad=4.2)
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def make_threshold_sweep(sweep_rows: List[Dict[str, Any]], out_path: Path) -> None:
    """Churn vs on-time trade-off across governance threshold configurations."""
    scenarios = [
        ("normal_operations", "Normal Operations"),
        ("demand_surge", "Mid-Shift Demand Surge"),
        ("corridor_disruption", "Port/Industrial Corridor Outage"),
        ("compounding_crisis", "Compounding Crisis"),
    ]
    cfg_style = {
        "gov_off": ("Governance OFF", "#D97706", "o"),
        "loose": ("Loose ($5 / 90%)", "#60A5FA", "s"),
        "default": ("Default ($20 / 70%)", "#0F766E", "D"),
        "strict": ("Strict ($60 / 45%)", "#7C3AED", "^"),
        "very_strict": ("Very strict ($120 / 25%)", "#BE185D", "v"),
    }
    lookup = {(r["scenario"], r["config"]): r for r in sweep_rows}
    fig, axes = plt.subplots(2, 2, figsize=(13.2, 9.0), dpi=170)
    fig.patch.set_facecolor("#FFFFFF")
    for ax, (sc, title) in zip(axes.flat, scenarios):
        xs = []
        for cfg, (lbl, color, marker) in cfg_style.items():
            r = lookup[(sc, cfg)]
            x = float(r["route_changes_per_truck_mean"])
            y = float(r["on_time_rate_pct_mean"])
            xs.append(x)
            ax.scatter(x, y, s=110, color=color, marker=marker, edgecolor="#0F172A", linewidth=0.6,
                       zorder=3, label=lbl)
        order = ["gov_off", "loose", "default", "strict", "very_strict"]
        ax.plot([float(lookup[(sc, c)]["route_changes_per_truck_mean"]) for c in order],
                [float(lookup[(sc, c)]["on_time_rate_pct_mean"]) for c in order],
                color="#CBD5E1", lw=1.4, zorder=2)
        ax.set_title(title, fontsize=10.5, fontweight="bold", color="#0F172A")
        ax.set_xlabel("Stop reassignments per truck per shift (mean)", fontsize=9, color="#334155")
        ax.set_ylabel("On-time delivery (% of all orders, mean)", fontsize=9, color="#334155")
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.margins(x=0.15, y=0.25)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.955), ncol=5, frameon=False,
               fontsize=9)
    fig.suptitle("Governance Threshold Sweep: Driver Churn vs On-Time Delivery (20 seeds per point)",
                 fontsize=12.5, fontweight="bold", y=0.995, color="#0F172A")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out_path, dpi=170, bbox_inches="tight")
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
    sweep_path = Path("results/governance_threshold_sweep.csv")
    n = 3
    if sweep_path.exists():
        import csv
        with open(sweep_path, newline="", encoding="utf-8") as f:
            make_threshold_sweep(list(csv.DictReader(f)), assets_dir / "04_governance_threshold_sweep.png")
        n = 4
    print(f"Generated {n} PNG visuals in docs/assets/.")


if __name__ == "__main__":
    main()
