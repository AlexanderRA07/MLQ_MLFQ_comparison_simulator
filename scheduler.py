"""
CPU Scheduling Simulator: MLQ and MLFQ Algorithms
Evaluates performance under multiple workload scenarios.
"""

import random
from dataclasses import dataclass, field
from typing import List, Optional
from copy import deepcopy


# ─────────────────────────────────────────────
# Data Structures
# ─────────────────────────────────────────────

@dataclass
class Process:
    pid: int
    arrival_time: int
    burst_time: int
    priority: int          # 0 = highest priority queue
    remaining_time: int = field(init=False)
    start_time: int = field(default=-1)
    finish_time: int = field(default=-1)
    waiting_time: int = field(default=0)
    turnaround_time: int = field(default=0)
    response_time: int = field(default=-1)
    queue_level: int = field(default=0)   # used by MLFQ

    def __post_init__(self):
        self.remaining_time = self.burst_time


@dataclass
class SchedulerResult:
    algorithm: str
    scenario: str
    processes: List[Process]
    total_time: int
    cpu_utilization: float
    throughput: float
    avg_waiting_time: float
    avg_turnaround_time: float
    avg_response_time: float
    context_switches: int


# ─────────────────────────────────────────────
# MLQ Scheduler
# ─────────────────────────────────────────────

class MLQScheduler:
    """
    Multi-Level Queue Scheduling.
    Queues (fixed, process never migrates):
      Q0 – System   → RR  (quantum=2)
      Q1 – Interactive → RR (quantum=4)
      Q2 – Batch    → FCFS
    Priority assignment by process.priority:
      0 → Q0, 1 → Q1, 2+ → Q2
    """

    QUEUE_QUANTUM = {0: 2, 1: 4, 2: None}  # None = FCFS

    def run(self, processes: List[Process]) -> tuple:
        procs = deepcopy(processes)
        queues = {0: [], 1: [], 2: []}
        time = 0
        completed = []
        context_switches = 0
        current = None

        # Map processes to queues by priority
        ready_pool = sorted(procs, key=lambda p: p.arrival_time)

        def enqueue_arrived(t):
            for p in ready_pool:
                if p.arrival_time <= t and p not in [item for q in queues.values() for item in q] \
                        and p not in completed and p is not current:
                    q = min(p.priority, 2)
                    if p not in queues[q]:
                        queues[q].append(p)

        total_burst = sum(p.burst_time for p in procs)

        while len(completed) < len(procs):
            enqueue_arrived(time)

            # Pick highest-priority non-empty queue
            selected_queue = None
            for qid in [0, 1, 2]:
                if queues[qid]:
                    selected_queue = qid
                    break

            if selected_queue is None:
                time += 1
                continue

            proc = queues[selected_queue][0]
            quantum = self.QUEUE_QUANTUM[selected_queue]

            if proc.start_time == -1:
                proc.start_time = time
                proc.response_time = time - proc.arrival_time

            if current is not proc:
                context_switches += 1
                current = proc

            if quantum is None:  # FCFS
                run_for = proc.remaining_time
            else:
                run_for = min(quantum, proc.remaining_time)

            # Run slice, checking for higher-priority arrivals each tick
            for tick in range(run_for):
                time += 1
                proc.remaining_time -= 1
                enqueue_arrived(time)

                # Preempt if a higher-priority queue got something
                preempted = False
                for qid in range(selected_queue):
                    if queues[qid]:
                        preempted = True
                        break

                if proc.remaining_time == 0:
                    proc.finish_time = time
                    proc.turnaround_time = proc.finish_time - proc.arrival_time
                    proc.waiting_time = proc.turnaround_time - proc.burst_time
                    queues[selected_queue].pop(0)
                    completed.append(proc)
                    current = None
                    break

                if preempted:
                    # Put back at front of its queue
                    break
            else:
                # Quantum expired without completion or preemption
                if proc.remaining_time > 0:
                    queues[selected_queue].pop(0)
                    queues[selected_queue].append(proc)  # round-robin within queue

        return completed, time, context_switches


# ─────────────────────────────────────────────
# MLFQ Scheduler
# ─────────────────────────────────────────────

class MLFQScheduler:
    """
    Multi-Level Feedback Queue Scheduling.
    Queues:
      Q0 → RR quantum=2   (highest priority)
      Q1 → RR quantum=4
      Q2 → FCFS           (lowest priority)
    Rules:
      - New processes enter Q0.
      - If a process uses its full quantum, demote to next queue.
      - If a process yields before quantum, stay in same queue.
      - Aging: processes waiting >20 ticks in Q1/Q2 get promoted.
    """

    QUANTUMS = [2, 4, None]
    AGING_THRESHOLD = 20

    def run(self, processes: List[Process]) -> tuple:
        procs = deepcopy(processes)
        queues = [[], [], []]
        time = 0
        completed = []
        context_switches = 0
        current = None
        wait_counter = {p.pid: 0 for p in procs}  # for aging

        ready_pool = sorted(procs, key=lambda p: p.arrival_time)
        arrived = set()

        def enqueue_arrived(t):
            for p in ready_pool:
                if p.arrival_time <= t and p.pid not in arrived:
                    p.queue_level = 0
                    queues[0].append(p)
                    arrived.add(p.pid)

        def apply_aging(t):
            for level in [1, 2]:
                for p in list(queues[level]):
                    wait_counter[p.pid] += 1
                    if wait_counter[p.pid] >= self.AGING_THRESHOLD:
                        queues[level].remove(p)
                        new_level = level - 1
                        p.queue_level = new_level
                        queues[new_level].insert(0, p)
                        wait_counter[p.pid] = 0

        while len(completed) < len(procs):
            enqueue_arrived(time)
            apply_aging(time)

            # Pick highest-priority queue
            selected_level = None
            for lvl in [0, 1, 2]:
                if queues[lvl]:
                    selected_level = lvl
                    break

            if selected_level is None:
                time += 1
                continue

            proc = queues[selected_level][0]
            quantum = self.QUANTUMS[selected_level]

            if proc.start_time == -1:
                proc.start_time = time
                proc.response_time = time - proc.arrival_time

            if current is not proc:
                context_switches += 1
                current = proc

            wait_counter[proc.pid] = 0

            run_for = proc.remaining_time if quantum is None else min(quantum, proc.remaining_time)
            used_full_quantum = False

            for tick in range(run_for):
                time += 1
                proc.remaining_time -= 1
                enqueue_arrived(time)

                preempted = False
                for qid in range(selected_level):
                    if queues[qid]:
                        preempted = True
                        break

                if proc.remaining_time == 0:
                    proc.finish_time = time
                    proc.turnaround_time = proc.finish_time - proc.arrival_time
                    proc.waiting_time = proc.turnaround_time - proc.burst_time
                    queues[selected_level].pop(0)
                    completed.append(proc)
                    current = None
                    break

                if preempted:
                    used_full_quantum = False
                    break
            else:
                used_full_quantum = (quantum is not None and proc.remaining_time > 0)

            # Demotion on full quantum use
            if proc.remaining_time > 0 and proc in queues[selected_level]:
                queues[selected_level].pop(0)
                if used_full_quantum:
                    new_level = min(selected_level + 1, 2)
                    proc.queue_level = new_level
                    queues[new_level].append(proc)
                else:
                    queues[selected_level].append(proc)

        return completed, time, context_switches


# ─────────────────────────────────────────────
# Workload Generators
# ─────────────────────────────────────────────

def make_mixed_workload(seed: int) -> List[Process]:
    """Realistic mix: some interactive, some batch, some system."""
    random.seed(seed)
    procs = []
    pid = 1
    # System processes (P=0, short bursts)
    for i in range(3):
        procs.append(Process(pid=pid, arrival_time=random.randint(0, 5),
                             burst_time=random.randint(1, 4), priority=0))
        pid += 1
    # Interactive (P=1, medium bursts)
    for i in range(5):
        procs.append(Process(pid=pid, arrival_time=random.randint(0, 15),
                             burst_time=random.randint(3, 10), priority=1))
        pid += 1
    # Batch (P=2, long bursts)
    for i in range(4):
        procs.append(Process(pid=pid, arrival_time=random.randint(0, 10),
                             burst_time=random.randint(10, 25), priority=2))
        pid += 1
    return sorted(procs, key=lambda p: p.arrival_time)


def make_cpu_bound_workload(seed: int) -> List[Process]:
    """All long-running CPU-intensive processes."""
    random.seed(seed)
    procs = []
    for pid in range(1, 9):
        procs.append(Process(pid=pid, arrival_time=random.randint(0, 8),
                             burst_time=random.randint(15, 40), priority=random.randint(0, 2)))
    return sorted(procs, key=lambda p: p.arrival_time)


def make_io_bound_workload(seed: int) -> List[Process]:
    """Short, frequent I/O-like bursts."""
    random.seed(seed)
    procs = []
    for pid in range(1, 13):
        procs.append(Process(pid=pid, arrival_time=random.randint(0, 20),
                             burst_time=random.randint(1, 6), priority=random.randint(0, 2)))
    return sorted(procs, key=lambda p: p.arrival_time)


def make_high_priority_starvation(seed: int) -> List[Process]:
    """Many high-priority short jobs + one long low-priority job (starvation test)."""
    random.seed(seed)
    procs = []
    # One long batch job arriving first; burst randomised so starvation severity varies
    procs.append(Process(pid=1, arrival_time=0,
                         burst_time=random.randint(30, 70), priority=2))
    # Stream of high-priority jobs
    for pid in range(2, 10):
        procs.append(Process(pid=pid, arrival_time=random.randint(1, 20),
                             burst_time=random.randint(2, 6), priority=0))
    return sorted(procs, key=lambda p: p.arrival_time)


def make_uniform_workload(seed: int) -> List[Process]:
    """Equal priority processes – burst length randomised for fairness variance."""
    random.seed(seed)
    procs = []
    for pid in range(1, 11):
        procs.append(Process(pid=pid, arrival_time=(pid - 1) * 2,
                             burst_time=random.randint(5, 12), priority=1))
    return procs


WORKLOADS = {
    "Mixed Workload":           make_mixed_workload,
    "CPU-Bound":                make_cpu_bound_workload,
    "I/O-Bound":                make_io_bound_workload,
    "Starvation Risk":          make_high_priority_starvation,
    "Uniform / Fairness":       make_uniform_workload,
}


# ─────────────────────────────────────────────
# Run all combinations
# ─────────────────────────────────────────────

def run_all(run_number: int) -> List[SchedulerResult]:
    """
    run_number seeds every workload generator uniquely.
    Each scenario gets its own derived seed so their distributions
    stay independent of each other while still varying across runs.
    Passing the same run_number always reproduces the identical output,
    making any individual run fully debuggable.
    """
    results = []
    mlq   = MLQScheduler()
    mlfq  = MLFQScheduler()

    for i, (scenario_name, gen_fn) in enumerate(WORKLOADS.items()):
        # Each scenario gets a unique seed derived from the run number
        # Multiplying by a large prime spreads seeds far apart so
        # scenario seeds don't accidentally collide across run numbers.
        scenario_seed = run_number * 104729 + i * 6271
        for algo_name, scheduler in [("MLQ", mlq), ("MLFQ", mlfq)]:
            procs = gen_fn(scenario_seed)
            completed, total_time, ctx_sw = scheduler.run(procs)

            n = len(completed)
            avg_wt  = sum(p.waiting_time    for p in completed) / n
            avg_tat = sum(p.turnaround_time for p in completed) / n
            avg_rt  = sum(p.response_time   for p in completed) / n
            total_burst = sum(p.burst_time  for p in completed)
            cpu_util = (total_burst / total_time * 100) if total_time > 0 else 0
            throughput = n / total_time if total_time > 0 else 0

            results.append(SchedulerResult(
                algorithm=algo_name,
                scenario=scenario_name,
                processes=completed,
                total_time=total_time,
                cpu_utilization=cpu_util,
                throughput=throughput,
                avg_waiting_time=avg_wt,
                avg_turnaround_time=avg_tat,
                avg_response_time=avg_rt,
                context_switches=ctx_sw,
            ))

    return results
