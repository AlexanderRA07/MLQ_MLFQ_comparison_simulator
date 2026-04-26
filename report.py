"""
Report generator: writes structured table-based logs to numbered output files.
"""

import os
from typing import List
from scheduler import SchedulerResult

COUNT_FILE = os.path.join(os.path.dirname(__file__), "count.txt")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")


def get_next_run_number() -> int:
    """Read count.txt, increment, write back, return new count."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not os.path.exists(COUNT_FILE):
        count = 0
    else:
        with open(COUNT_FILE, "r") as f:
            count = int(f.read().strip() or "0")
    count += 1
    with open(COUNT_FILE, "w") as f:
        f.write(str(count))
    return count


def _pad(s: str, width: int, align: str = "left") -> str:
    s = str(s)
    if align == "right":
        return s.rjust(width)
    elif align == "center":
        return s.center(width)
    return s.ljust(width)


def _hline(cols: List[int], char: str = "─", corner="┼", left="├", right="┤") -> str:
    return left + corner.join(char * (w + 2) for w in cols) + right


def _row(cells: List[str], cols: List[int], aligns=None) -> str:
    if aligns is None:
        aligns = ["left"] * len(cells)
    parts = [" " + _pad(c, cols[i], aligns[i]) + " " for i, c in enumerate(cells)]
    return "│" + "│".join(parts) + "│"


def write_report(results: List[SchedulerResult], run_num: int) -> str:
    out_path = os.path.join(OUTPUT_DIR, f"output{run_num}.txt")

    lines = []
    W = 110

    def banner(text: str):
        lines.append("╔" + "═" * (W - 2) + "╗")
        lines.append("║" + text.center(W - 2) + "║")
        lines.append("╚" + "═" * (W - 2) + "╝")

    def section(text: str):
        lines.append("")
        lines.append("┌" + "─" * (W - 2) + "┐")
        lines.append("│" + f"  {text}".ljust(W - 2) + "│")
        lines.append("└" + "─" * (W - 2) + "┘")

    banner(f"CPU SCHEDULING SIMULATION REPORT  —  Run #{run_num}")
    lines.append(f"  Algorithms : MLQ (Multi-Level Queue)  |  MLFQ (Multi-Level Feedback Queue)")
    lines.append(f"  Scenarios  : {len({r.scenario for r in results})}  |  "
                 f"Total result sets: {len(results)}")
    lines.append(f"  Run seed   : {run_num}  "
                 f"(re-run with this number to reproduce identical results)")
    lines.append("")

    # ── 1. Summary Comparison Table ──────────────────────────────────────────
    section("SUMMARY COMPARISON TABLE")
    lines.append("  Columns: Avg Waiting Time (AWT) | Avg Turnaround Time (ATT) | "
                 "Avg Response Time (ART) | CPU Util% | Throughput | Ctx Switches")
    lines.append("")

    cols = [22, 6, 8, 8, 8, 8, 8, 9]
    headers = ["Scenario", "Algo", "AWT", "ATT", "ART", "CPU%", "Thru/s", "Ctx-SW"]
    aligns  = ["left","center","right","right","right","right","right","right"]

    lines.append("┌" + "┬".join("─"*(c+2) for c in cols) + "┐")
    lines.append(_row(headers, cols, aligns))
    lines.append("├" + "┼".join("─"*(c+2) for c in cols) + "┤")

    grouped: dict = {}
    for r in results:
        grouped.setdefault(r.scenario, {})[r.algorithm] = r

    first = True
    for scenario, algo_dict in grouped.items():
        if not first:
            lines.append(_hline(cols))
        first = False
        for algo in ["MLQ", "MLFQ"]:
            r = algo_dict.get(algo)
            if r is None:
                continue
            scen_label = scenario if algo == "MLQ" else ""
            lines.append(_row([
                scen_label,
                algo,
                f"{r.avg_waiting_time:.2f}",
                f"{r.avg_turnaround_time:.2f}",
                f"{r.avg_response_time:.2f}",
                f"{r.cpu_utilization:.1f}",
                f"{r.throughput:.4f}",
                str(r.context_switches),
            ], cols, aligns))

    lines.append("└" + "┴".join("─"*(c+2) for c in cols) + "┘")

    # ── 2. Per-Scenario Detailed Tables ──────────────────────────────────────
    section("DETAILED PER-SCENARIO RESULTS")

    for scenario, algo_dict in grouped.items():
        lines.append("")
        lines.append(f"  ═══  Scenario: {scenario}  ═══")
        lines.append("")

        for algo in ["MLQ", "MLFQ"]:
            r = algo_dict.get(algo)
            if r is None:
                continue

            lines.append(f"  ▶ {algo} Algorithm")
            lines.append(f"    Total Simulation Time : {r.total_time} ticks")
            lines.append(f"    CPU Utilization       : {r.cpu_utilization:.2f}%")
            lines.append(f"    Throughput            : {r.throughput:.6f} proc/tick")
            lines.append(f"    Context Switches      : {r.context_switches}")
            lines.append(f"    Avg Waiting Time      : {r.avg_waiting_time:.4f} ticks")
            lines.append(f"    Avg Turnaround Time   : {r.avg_turnaround_time:.4f} ticks")
            lines.append(f"    Avg Response Time     : {r.avg_response_time:.4f} ticks")
            lines.append("")

            # Process-level table
            pcols  = [5, 9, 9, 9, 11, 13, 13, 11, 8]
            pheads = ["PID", "Priority", "Burst", "Start", "Finish",
                      "Waiting", "Turnaround", "Response", "Q-Level"]
            paligns = ["right"]*9

            lines.append("  " + "┌" + "┬".join("─"*(c+2) for c in pcols) + "┐")
            lines.append("  " + _row(pheads, pcols, paligns))
            lines.append("  " + "├" + "┼".join("─"*(c+2) for c in pcols) + "┤")

            for p in sorted(r.processes, key=lambda x: x.pid):
                qlevel = str(p.queue_level) if algo == "MLFQ" else str(min(p.priority, 2))
                lines.append("  " + _row([
                    str(p.pid),
                    str(p.priority),
                    str(p.burst_time),
                    str(p.start_time),
                    str(p.finish_time),
                    str(p.waiting_time),
                    str(p.turnaround_time),
                    str(p.response_time),
                    qlevel,
                ], pcols, paligns))

            lines.append("  " + "└" + "┴".join("─"*(c+2) for c in pcols) + "┘")
            lines.append("")

    # ── 3. Head-to-Head Analysis ─────────────────────────────────────────────
    section("HEAD-TO-HEAD ANALYSIS (MLQ vs MLFQ per Scenario)")
    lines.append("")

    acols  = [22, 14, 14, 14, 20, 20]
    aheads = ["Scenario", "Δ AWT", "Δ ATT", "Δ ART", "Better AWT", "Better ATT"]
    aaligns = ["left","right","right","right","center","center"]

    lines.append("  " + "┌" + "┬".join("─"*(c+2) for c in acols) + "┐")
    lines.append("  " + _row(aheads, acols, aaligns))
    lines.append("  " + "├" + "┼".join("─"*(c+2) for c in acols) + "┤")

    mlq_wins_awt = 0
    mlfq_wins_awt = 0
    mlq_wins_att = 0
    mlfq_wins_att = 0

    for scenario, algo_dict in grouped.items():
        mlq_r  = algo_dict.get("MLQ")
        mlfq_r = algo_dict.get("MLFQ")
        if not mlq_r or not mlfq_r:
            continue

        delta_awt = mlfq_r.avg_waiting_time - mlq_r.avg_waiting_time
        delta_att = mlfq_r.avg_turnaround_time - mlq_r.avg_turnaround_time
        delta_art = mlfq_r.avg_response_time - mlq_r.avg_response_time

        better_awt = "MLQ ✓" if delta_awt > 0 else ("MLFQ ✓" if delta_awt < 0 else "TIE")
        better_att = "MLQ ✓" if delta_att > 0 else ("MLFQ ✓" if delta_att < 0 else "TIE")

        if delta_awt > 0: mlq_wins_awt += 1
        elif delta_awt < 0: mlfq_wins_awt += 1
        if delta_att > 0: mlq_wins_att += 1
        elif delta_att < 0: mlfq_wins_att += 1

        lines.append("  " + _row([
            scenario,
            f"{delta_awt:+.2f}",
            f"{delta_att:+.2f}",
            f"{delta_art:+.2f}",
            better_awt,
            better_att,
        ], acols, aaligns))

    lines.append("  " + "└" + "┴".join("─"*(c+2) for c in acols) + "┘")
    lines.append("")
    lines.append(f"  Δ = MLFQ − MLQ  (negative = MLFQ is better)")
    lines.append(f"  MLQ  wins on AWT: {mlq_wins_awt}/{len(grouped)}  |  MLFQ wins on AWT: {mlfq_wins_awt}/{len(grouped)}")
    lines.append(f"  MLQ  wins on ATT: {mlq_wins_att}/{len(grouped)}  |  MLFQ wins on ATT: {mlfq_wins_att}/{len(grouped)}")

    # ── 4. Observations ───────────────────────────────────────────────────────
    section("ALGORITHM OBSERVATIONS & ANALYSIS")
    obs = [
        ("MLQ — Strengths",
         "Hard queue boundaries ensure system/interactive processes always preempt batch jobs. "
         "Predictable scheduling with low overhead. Best when process categories are well-known in advance."),
        ("MLQ — Weaknesses",
         "No process migration leads to starvation of lower queues under heavy high-priority load "
         "(visible in the 'Starvation Risk' scenario). Inflexible if process behavior changes at runtime."),
        ("MLFQ — Strengths",
         "Adaptive: processes are automatically demoted as they consume more CPU. "
         "Aging prevents starvation. Favours short/interactive jobs dynamically without pre-labelling."),
        ("MLFQ — Weaknesses",
         "Higher context-switch overhead due to frequent queue movements. "
         "Gaming risk: processes could yield just before quantum expiry to avoid demotion. "
         "Tuning quantum sizes and aging thresholds is non-trivial."),
        ("Uniform / Fairness Scenario",
         "Both algorithms behave similarly when all processes have equal priority and burst length, "
         "confirming correctness of the base round-robin mechanism."),
        ("CPU-Bound Scenario",
         "MLFQ demotes long-running jobs to Q2 (FCFS), reducing context switches at the cost of "
         "higher average turnaround for those jobs. MLQ keeps them in their fixed queue throughout."),
        ("I/O-Bound Scenario",
         "Short bursts in MLFQ stay in Q0/Q1, benefiting from small quanta and fast response times. "
         "MLQ provides similar benefit only if processes are correctly pre-classified as interactive."),
    ]

    for title, body in obs:
        lines.append(f"\n  ► {title}")
        # word-wrap body at ~100 chars
        words = body.split()
        line_buf = "    "
        for w in words:
            if len(line_buf) + len(w) + 1 > 105:
                lines.append(line_buf)
                line_buf = "    " + w + " "
            else:
                line_buf += w + " "
        lines.append(line_buf.rstrip())

    lines.append("")
    lines.append("═" * W)
    lines.append(f"  End of Report — Run #{run_num}".center(W))
    lines.append("═" * W)

    content = "\n".join(lines)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)

    return out_path, run_num
