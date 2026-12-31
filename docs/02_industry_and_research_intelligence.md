# Industry, Competitive & Research Intelligence

**Verification Date:** December 28, 2026 (citation review updated December 30, 2026)  
**Domain:** Autonomous Freight Dispatch, Supply Chain Control Towers & Governed Agentic Execution  

---

## 1. Commercial Vendor Landscape (Secondary Sources; Not Independently Re-Verified)

> **Source-quality note (Dec 30, 2026):** Most vendor rows below cite a single blog published by **Locus**, which is itself a vendor listed in this table. Treat vendor capability descriptions as secondary and vendor-adjacent claims, not independent verification. The only claims used as primary evidence in this project are the Gartner 60%-by-2031 forecast and the NeurIPS 2025 SVRPBench >20% degradation finding.

Between 2025 and 2026, nearly every major Transportation Management System (TMS), visibility platform, and supply chain suite announced "agentic AI." A review of secondary sources as of December 2026 suggests a sharp divide between **workflow/document agents** and **governed operational decision agents**:

| Vendor | Platform / Announcement (Verified 2026) | Stated Capability | Primary Category | Verified Source |
|---|---|---|---|---|
| **project44** | *Movement AI* (April 2026 launch of 6 AI agents + acquisition of AI-native execution-agent company; March 2026 transshipment roll-risk agent) | Freight procurement, disruption management, network ops, exceptions, slot booking, carrier onboarding; acts "within customer-defined parameters" across 259,000+ carriers | Visibility + Workflow / Partial Decision | https://locus.sh/blogs/tms-vendors-shipped-agentic-ai-2026/ ; https://the-ai-future.com/tools/ai-supply-chain |
| **Blue Yonder** | *Supply Chain Control Tower* & 5 Ops Agents (2025–2026) | Five ops agents across inventory, logistics, warehouse, space, and network operations plus orchestrator app | Planning Suite + Workflow Orchestration | https://locus.sh/blogs/tms-vendors-shipped-agentic-ai-2026/ |
| **Manhattan Associates** | *Manhattan Active AI Agent Workforce* (2026) | Embedded agents diagnosing root causes and orchestrating WMS/OMS workflows | WMS/OMS Workflow | https://locus.sh/blogs/tms-vendors-shipped-agentic-ai-2026/ |
| **Kinaxis** | *Maestro Agent Studio* (2026) | Agentic orchestration layered on supply chain planning | Planning Workflow | https://www.tadanow.com/top-supply-chain-control-tower-platforms |
| **Oracle / SAP** | *Fusion Cloud SCM Agents* / *SAP Joule* (2025–2026) | Prebuilt ERP/SCM agents (rerouting advisory, wave research, task prioritization) | ERP Workflow & Conversational | https://locus.sh/blogs/tms-vendors-shipped-agentic-ai-2026/ |
| **Descartes / Trimble** | Visibility & TMS Agents (2025–2026) | Tracking restoration, geofence arrival confirmation, order intake, invoice scanning, road call agents | Document & Visibility Workflow | https://locus.sh/blogs/tms-vendors-shipped-agentic-ai-2026/ |
| **FarEye / Locus** | *FarEye PILOT* (11 agents) / *Locus Agentic TMS* (2026) | Transportation execution decision agents; Locus publishes a 6-part governance framework (Explainability, Traceability, Evaluation vs. human baseline, L1/L2/L3 Autonomy Levels, Execution Sandbox with rollback, Human Review) | Execution Decision + Governance | https://locus.sh/blogs/tms-vendors-shipped-agentic-ai-2026/ |

### Commercial Gap Identified
1. **Workflow Automation ≠ Mathematically Optimal Execution:** Most enterprise "agents" summarize exceptions, email carriers, or trigger ticketing workflows while leaving actual multi-stop route re-optimization and SLA trade-offs to static TMS rules or manual dispatchers at 2:00 AM.
2. **Governance Is Rarely Engineered Into the Execution Loop:** Outside a small subset of execution-focused vendors, published autonomy guardrails (explicit L1/L2/L3 authority boundaries, counterfactual shadow-mode scoring before committing re-dispatch, and auditable cost/SLA escalation policies) are absent or opaque.
3. **Closed-Box Vendor Stacks Prevent Transparent Benchmarking:** Enterprises cannot easily stress-test how a control tower behaves across compounding disruptions (rush order surge + traffic corridor outage + mid-shift vehicle breakdown) before committing production authority.

---


---

## 2A. 2025–2026 Industry Conference, Seminar & Summit Pain Points

To ground this initiative in the exact operational problems North American supply chain executives are debating right now, we reviewed 2025–2026 recaps and keynote publications from six major industry summits:

| Summit / Forum | Date & Source (verification status) | Documented Executive Pain Point | How Our Flagship Answers It |
|---|---|---|---|
| **Gartner Supply Chain Symposium/Xpo 2026** (Orlando) | Mar 18, 2026 & May 4, 2026 — [Gartner PR (Mar 2026)](https://www.gartner.com/en/newsroom/press-releases/2026-03-18-gartner-predicts-60-percent-of-supply-chain-disruptions-will-be-resolved-without-human-intervention-by-2031) ; [Gartner PR (May 2026)](https://www.gartner.com/en/newsroom/press-releases/2026-05-04-gartner-highlights-three-building-blocks-for-autonomous-supply-chain-future) | Gartner predicts **60% of supply chain disruptions will be resolved without human intervention by 2031** (and its Oct 2025 survey of 509 supply chain leaders ranked agentic AI ways-of-working #1). Opening keynote emphasized moving beyond efficiency automation to operating models where intelligent machines act with independence **"guided by clear outcomes, risk tolerance and human judgment."** | Implements three explicit shadow-governance states (**AUTO_COMMIT / REJECT_NO_OP / ESCALATE_HOLD**) that check a candidate re-dispatch against the incumbent plan before committing it. |
| **CSCMP EDGE 2026** (Nashville) | Oct 14, 2026 — [Amazon Supply Chain Services Keynote Recap](https://supplychain.amazon.com/blog/cscmp26-peter-larsen) ; [Inbound Logistics](https://www.inboundlogistics.com/articles/cscmp-edge-2026-ai-and-freight-fraud-dominate-conversation-in-nashville/) | *(Unverified secondary quote; confirm before external use.)* Amazon VP Peter Larsen's opening keynote is reported as saying **"The clock speed of disruption has changed, and your planning cadence should, too."** Real-time data and AI only create value when **decision rights and planning cadence** match disruption velocity. | Replaces static shift-start planning with **event-triggered & 30-min rolling-horizon OR-Tools re-optimization (120 ms solver time limit per re-solve in the benchmark)** paired with clear automated vs. escalated decision rights. |
| **MODEX 2026** (Atlanta) & **ProMat 2025** | May 12, 2026 — [MODEX 2026 Emerging Trends](https://www.linkedin.com/pulse/emerging-trends-from-modex-2026-bryan-gross-aursc) ; [Honeywell ProMat 2025](https://www.honeywell.com/us/en/insights/articles/promat-2025-its-a-wrap) | *(Unverified secondary quote from a LinkedIn post; confirm before external use.)* A MODEX 2026 recap is reported as saying **"The robots are impressive. The coordination layer is missing."** Point automation is mature, but cross-fleet real-time orchestration under exceptions remains weak. | Builds the **coordination and exception-orchestration layer** (Monitor → Risk Triage → OR-Tools Optimizer → Governance Policy) rather than another isolated dashboard. |
| **TPM26** (S&P Global) | Mar 11, 2026 — [Supply Chain Dive TPM26 Coverage](https://www.supplychaindive.com/news/iran-conflict-global-ocean-shipping-flows-lars-jensen-tpm26/814250/) | Geopolitical shocks (e.g., >700 vessels backed up in early March 2026 during Strait of Hormuz closures, impacting ~10% of global ocean flows) cascade into sudden **port and inland corridor congestion**. | Directly models **Port/Industrial Corridor Outages (2.6×–2.7× delay)** and **Compounding Crises**, In the 20-seed benchmark, the governed control tower reaches 95.4% on-time in the corridor outage vs. 84.2% for rolling OR-Tools without telemetry and 82.3% for the cheapest-insertion baseline (simulation only). |
| **Manifest 2025 & Year-End 2026 Assessment** | Feb 2025 & Dec 28, 2026 — [Supply Chain Dive Manifest 2025](https://www.supplychaindive.com/news/manifest-2025-takeaways-ai-technology/741029/) ; [Logistics Viewpoints (Dec 28, 2026)](https://logisticsviewpoints.com/2026/12/28/ai-supply-chain-2026-measurable-economic-value/) | Highlighted the gap between **AI alert summarization** (summarizing 100 exception alerts in 30 seconds) and **measurable economic value** when organizations lack execution authority and financial proof. | Quantifies economic value in **simulated USD shift cost, SLA compliance and undelivered orders across 400 runs**, rejecting non-accretive re-dispatches in shadow mode and logging every dollar of projected savings. |
| **FreightWaves F3 / Fleet TMS Debates** | 2026 — [FreightWaves TMS Bypass Analysis](https://www.freightwaves.com/news/beyondtrucks-galland-fleets-tms-dispatch) | Dispatchers routinely bypass legacy TMS plans when mid-shift exceptions hit because static plans break under real-world volatility. | Locks exact post-in-transit vehicle states and re-optimizes feasible rescue routes in <250 ms, eliminating the need for ad-hoc manual spreadsheet patching. |

---

## 2B. Peer-Reviewed & Open-Source Research Landscape

1. **SVRPBench (Heakl et al., NeurIPS 2025 Datasets & Benchmarks Track, DOI: 10.52202/085713-3983)**  
   - *Source:* https://papers.nips.cc/paper_files/paper/2025/hash/ad0e5a0e026f1b0ff259140564d18680-Abstract-Datasets_and_Benchmarks_Track.html  
   - *Key Verified Finding:* Models realistic urban stochastic routing with time-dependent congestion, log-normal delays, probabilistic accidents, and empirically grounded residential/commercial time windows across 500+ instances (up to 1,000 customers). **State-of-the-art RL solvers (POMO, Attention Model) degrade by >20% under distributional shift, while classical and metaheuristic methods remain robust.**
   - *Design Implication:* Do **not** rely on pure end-to-end neural/LLM routing for hard-constraint freight dispatch; use a **constraint-based OR-Tools solver** for feasibility and optimality, paired with stochastic risk buffers and agentic exception governance.

2. **EURO Meets NeurIPS 2022 Dynamic Vehicle Routing Problem with Time Windows (Kool et al., PMLR 220:35–49, 2023)**  
   - *Source:* https://proceedings.mlr.press/v220/kool23a/kool23a.pdf ; https://github.com/ortec/euro-neurips-vrp-2022-quickstart  
   - *Key Verified Finding:* Formalized rolling-horizon dynamic VRPTW where requests arrive across discrete epochs during the operating day, requiring solvers to jointly decide **which requests to dispatch now vs. postpone** while maintaining feasible routes.
   - *Design Implication:* Our control tower adopts a rolling-horizon epoch architecture where in-flight vehicles lock committed legs while unvisited stops, stranded loads from broken-down trucks, and newly arrived rush orders are dynamically re-optimized.

3. **Multi-Agent Path Finding & Stochastic Execution Uncertainty (League of Robot Runners 2026 & GRAND, arXiv:2512.03194)**  
   - *Sources:* https://www.leagueofrobotrunners.org/ ; https://arxiv.org/abs/2512.03194  
   - *Key Verified Finding:* Both the 2026 Amazon Robotics *League of Robot Runners* (introducing stochastic execution delay probabilities) and *GRAND* (Dec 2025) highlight that **coupled guidance, rebalancing, and assignment under execution uncertainty** outperforms static offline plans.

---

## 3. Exact Technical Gap Our Flagship Addresses

We bridge the gap between **academic dynamic VRPTW solvers** (which lack enterprise exception governance, auditability, and multi-agent escalation) and **commercial 2026 "agentic" TMS announcements** (which often lack transparent, hard-constraint combinatorial optimization under compounding stochastic shocks).

Our **Autonomous Freight Disruption Control Tower** delivers:
1. **Stochastic Freight Disruption Digital Twin** (calibrated to SVRPBench-style dynamics: time-dependent congestion waves, log-normal travel delays, probabilistic corridor/lane closures, mid-shift vehicle breakdowns, and late-arriving rush orders).
2. **Two Baselines and a Fair Telemetry / Governance Ablation (five strategies):**
   - **`static_append`:** shift-start OR-Tools plan; new or stranded orders are appended to the end of a route (weak reference baseline).
   - **`smart_insertion`:** shift-start OR-Tools plan; new or stranded orders go to the minimum marginal-cost position across all capacity-feasible routes (strong operational baseline).
   - **`rolling_ortools_blind`:** rolling-horizon OR-Tools re-optimization without live corridor telemetry.
   - **`rolling_ortools_telemetry_nogov`:** rolling OR-Tools with live corridor telemetry and safety buffer; governance OFF, every re-solve is committed.
   - **`governed_control_tower`:** same telemetry and buffer, with shadow governance ON (`AUTO_COMMIT` / `REJECT_NO_OP` / `ESCALATE_HOLD`) and a structured JSON decision log. `ESCALATE_HOLD` holds the incumbent and records a pending human-approval packet; no human approval is simulated.
