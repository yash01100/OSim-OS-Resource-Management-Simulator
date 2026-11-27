"""OSim test suite. Run:  python3 -m unittest discover -s tests -v"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from osim import analysis, bash_bridge, deadlock, disk, memory, scheduler  # noqa: E402
from osim.validators import (ValidationError, validate_banker, validate_disk,  # noqa: E402
                             validate_frames, validate_processes, validate_quantum,
                             validate_refs, validate_scenario)

TEXTBOOK_PROCS = [{"pid": "P1", "arrival": 0, "burst": 24},
                  {"pid": "P2", "arrival": 0, "burst": 3},
                  {"pid": "P3", "arrival": 0, "burst": 3}]
TEXTBOOK_REFS = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]
DISK_Q = [98, 183, 37, 122, 14, 124, 65, 67]
AVAIL = [3, 3, 2]
MAXM = [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]]
ALLOC = [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]]
SAMPLE = os.path.join(ROOT, "data", "sample_input.json")


def one(pid="P1", arrival=0, burst=5, priority=1):
    return {"pid": pid, "arrival": arrival, "burst": burst, "priority": priority}


# ======================================================================= VALID
class ValidScheduling(unittest.TestCase):
    def test_fcfs_average_waiting(self):
        self.assertEqual(scheduler.simulate(TEXTBOOK_PROCS, "FCFS")["avg_waiting"], 17.0)

    def test_sjf_average_waiting(self):
        self.assertEqual(scheduler.simulate(TEXTBOOK_PROCS, "SJF")["avg_waiting"], 3.0)

    def test_rr_average_waiting(self):
        self.assertAlmostEqual(scheduler.simulate(TEXTBOOK_PROCS, "RR", 4)["avg_waiting"], 5.67, 2)

    def test_srtf_preempts_longer_job(self):
        procs = [one("A", 0, 8), one("B", 1, 2)]
        g = scheduler.simulate(procs, "SRTF")["gantt"]
        self.assertEqual(g, [("A", 0, 1), ("B", 1, 3), ("A", 3, 10)])

    def test_priority_lower_number_wins(self):
        procs = [one("A", 0, 3, 5), one("B", 0, 3, 1)]
        self.assertEqual(scheduler.simulate(procs, "PRIORITY")["gantt"][0][0], "B")

    def test_preemptive_priority_interrupts(self):
        procs = [one("A", 0, 6, 5), one("B", 2, 2, 1)]
        g = scheduler.simulate(procs, "PRIORITY_P")["gantt"]
        self.assertEqual(g, [("A", 0, 2), ("B", 2, 4), ("A", 4, 8)])

    def test_waiting_equals_turnaround_minus_burst(self):
        for algo in scheduler.ALGORITHMS:
            for r in scheduler.simulate(analysis.CPU_DATASETS["A: mixed"], algo)["rows"]:
                self.assertEqual(r["waiting"], r["turnaround"] - r["burst"])

    def test_every_process_gets_full_burst(self):
        for algo in scheduler.ALGORITHMS:
            res = scheduler.simulate(analysis.CPU_DATASETS["B: convoy"], algo)
            for r in res["rows"]:
                got = sum(e - s for pid, s, e in res["gantt"] if pid == r["pid"])
                self.assertEqual(got, r["burst"], f"{algo} {r['pid']}")

    def test_srtf_never_worse_than_fcfs_on_convoy(self):
        c = scheduler.compare(analysis.CPU_DATASETS["B: convoy"])
        self.assertLess(c["SRTF"]["avg_waiting"], c["FCFS"]["avg_waiting"])


class ValidMemory(unittest.TestCase):
    def test_fifo_textbook(self):
        self.assertEqual(memory.page_replace(TEXTBOOK_REFS, 3, "FIFO")["faults"], 15)

    def test_lru_textbook(self):
        self.assertEqual(memory.page_replace(TEXTBOOK_REFS, 3, "LRU")["faults"], 12)

    def test_opt_textbook(self):
        self.assertEqual(memory.page_replace(TEXTBOOK_REFS, 3, "OPT")["faults"], 9)

    def test_belady_anomaly_fifo(self):
        s = analysis.REF_STRINGS["belady"]
        self.assertEqual(memory.page_replace(s, 3, "FIFO")["faults"], 9)
        self.assertEqual(memory.page_replace(s, 4, "FIFO")["faults"], 10)

    def test_opt_is_lower_bound(self):
        for refs in analysis.REF_STRINGS.values():
            for f in range(1, 7):
                opt = memory.page_replace(refs, f, "OPT")["faults"]
                for a in ("FIFO", "LRU", "CLOCK"):
                    self.assertLessEqual(opt, memory.page_replace(refs, f, a)["faults"])

    def test_lru_has_no_belady_anomaly(self):
        for refs in analysis.REF_STRINGS.values():
            faults = [memory.page_replace(refs, f, "LRU")["faults"] for f in range(1, 7)]
            self.assertEqual(faults, sorted(faults, reverse=True))

    def test_hits_plus_faults_equals_refs(self):
        r = memory.page_replace(TEXTBOOK_REFS, 3, "CLOCK")
        self.assertEqual(r["hits"] + r["faults"], len(TEXTBOOK_REFS))

    def test_frames_never_exceed_capacity(self):
        for t in memory.page_replace(TEXTBOOK_REFS, 3, "LRU")["trace"]:
            self.assertLessEqual(len(t["frames"]), 3)

    def test_best_fit_places_all_textbook(self):
        r = memory.allocate([100, 500, 200, 300, 600], [212, 417, 112, 426], "best")
        self.assertEqual(r["unplaced"], [])
        self.assertEqual(r["internal_fragmentation"], 433)

    def test_first_fit_leaves_one_unplaced(self):
        r = memory.allocate([100, 500, 200, 300, 600], [212, 417, 112, 426], "first")
        self.assertEqual(r["unplaced"], ["P4"])

    def test_worst_fit_picks_largest_partition(self):
        r = memory.allocate([100, 500, 200, 300, 600], [212], "worst")
        self.assertEqual(r["placement"][0]["partition"], 5)


class ValidDeadlock(unittest.TestCase):
    def test_textbook_safe_sequence(self):
        r = deadlock.safety(AVAIL, MAXM, ALLOC)
        self.assertTrue(r["safe"])
        self.assertEqual(r["sequence"], ["P1", "P3", "P4", "P0", "P2"])

    def test_safe_request_granted(self):
        self.assertTrue(deadlock.request(1, [1, 0, 2], AVAIL, MAXM, ALLOC)["granted"])

    def test_unsafe_request_denied(self):
        alloc = [[0, 1, 0], [3, 0, 2], [3, 0, 2], [2, 1, 1], [0, 0, 2]]
        r = deadlock.request(0, [0, 2, 0], [2, 3, 0], MAXM, alloc)
        self.assertFalse(r["granted"])
        self.assertIn("UNSAFE", r["reason"])

    def test_request_beyond_available_waits(self):
        r = deadlock.request(4, [4, 0, 0], AVAIL, MAXM, ALLOC)
        self.assertFalse(r["granted"])
        self.assertIn("not available", r["reason"])

    def test_request_beyond_max_claim_denied(self):
        r = deadlock.request(1, [9, 0, 0], AVAIL, MAXM, ALLOC)
        self.assertIn("maximum claim", r["reason"])

    def test_unsafe_state_detected(self):
        self.assertFalse(deadlock.safety([0, 0, 0], MAXM, ALLOC)["safe"])

    def test_detection_finds_deadlock(self):
        r = deadlock.detect([0, 0, 0], [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]],
                            [[0, 0, 0], [2, 0, 2], [0, 0, 1], [1, 0, 0], [0, 0, 2]])
        self.assertEqual(r["processes"], ["P1", "P2", "P3", "P4"])

    def test_detection_no_deadlock(self):
        r = deadlock.detect([0, 0, 0], [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]],
                            [[0, 0, 0], [2, 0, 2], [0, 0, 0], [1, 0, 0], [0, 0, 2]])
        self.assertFalse(r["deadlocked"])


class ValidDisk(unittest.TestCase):
    EXPECTED = {"FCFS": 640, "SSTF": 236, "SCAN": 331, "C-SCAN": 382, "LOOK": 299, "C-LOOK": 322}

    def test_textbook_movements(self):
        for algo, total in self.EXPECTED.items():
            self.assertEqual(disk.schedule(DISK_Q, 53, 200, algo)["total_movement"], total, algo)

    def test_every_request_served_once(self):
        for algo in disk.DISK_ALGOS:
            r = disk.schedule(DISK_Q, 53, 200, algo)
            self.assertEqual(sorted(r["service_order"]), sorted(DISK_Q), algo)

    def test_sstf_is_minimum(self):
        res = disk.compare(DISK_Q, 53, 200)
        self.assertEqual(min(r["total_movement"] for r in res.values()),
                         res["SSTF"]["total_movement"])

    def test_scan_downwards(self):
        r = disk.schedule(DISK_Q, 53, 200, "SCAN", "down")
        self.assertEqual(r["path"][1], 37)


# ===================================================================== INVALID
class InvalidInputs(unittest.TestCase):
    def test_empty_process_list(self):
        with self.assertRaises(ValidationError):
            validate_processes([])

    def test_zero_burst(self):
        with self.assertRaises(ValidationError):
            validate_processes([one(burst=0)])

    def test_negative_arrival(self):
        with self.assertRaises(ValidationError):
            validate_processes([one(arrival=-1)])

    def test_duplicate_pid(self):
        with self.assertRaises(ValidationError):
            validate_processes([one("A"), one("A")])

    def test_missing_field(self):
        with self.assertRaises(ValidationError):
            validate_processes([{"pid": "A", "arrival": 0}])

    def test_non_numeric_burst(self):
        with self.assertRaises(ValidationError):
            validate_processes([one(burst="abc")])

    def test_fractional_burst(self):
        with self.assertRaises(ValidationError):
            validate_processes([one(burst=2.5)])

    def test_quantum_zero_and_negative(self):
        for q in (0, -3):
            with self.assertRaises(ValidationError):
                validate_quantum(q)

    def test_frames_zero_and_65(self):
        for f in (0, 65):
            with self.assertRaises(ValidationError):
                validate_frames(f)

    def test_negative_page_number(self):
        with self.assertRaises(ValidationError):
            validate_refs([1, -2, 3])

    def test_empty_reference_string(self):
        with self.assertRaises(ValidationError):
            validate_refs("   ")

    def test_mismatched_banker_matrices(self):
        with self.assertRaises(ValidationError):
            validate_banker([1, 1], [[1, 1]], [[0, 0], [0, 0]])

    def test_allocation_exceeds_max(self):
        with self.assertRaises(ValidationError):
            validate_banker([1], [[2]], [[3]])

    def test_banker_wrong_row_width(self):
        with self.assertRaises(ValidationError):
            validate_banker([1, 1], [[1]], [[0]])

    def test_banker_bad_process_index(self):
        with self.assertRaises(ValidationError):
            deadlock.request(9, [0, 0, 0], AVAIL, MAXM, ALLOC)

    def test_negative_request_vector(self):
        with self.assertRaises(ValidationError):
            deadlock.request(0, [-1, 0, 0], AVAIL, MAXM, ALLOC)

    def test_disk_request_out_of_range(self):
        with self.assertRaises(ValidationError):
            validate_disk([10, 250], 50, 200)

    def test_disk_head_out_of_range(self):
        with self.assertRaises(ValidationError):
            validate_disk([10], 200, 200)

    def test_disk_empty_queue(self):
        with self.assertRaises(ValidationError):
            validate_disk([], 10, 200)

    def test_unknown_algorithms(self):
        with self.assertRaises(ValueError):
            scheduler.simulate([one()], "MAGIC")
        with self.assertRaises(ValueError):
            memory.page_replace([1], 2, "MAGIC")
        with self.assertRaises(ValueError):
            disk.schedule([1], 0, 10, "MAGIC")

    def test_rr_rejects_bad_quantum(self):
        with self.assertRaises(ValidationError):
            scheduler.simulate([one()], "RR", 0)

    def test_partition_zero_size(self):
        with self.assertRaises(ValidationError):
            memory.allocate([0, 100], [10], "best")

    def test_scenario_missing_section(self):
        with open(SAMPLE) as fh:
            sc = json.load(fh)
        del sc["disk"]
        with self.assertRaises(ValidationError):
            validate_scenario(sc)

    def test_bool_is_not_a_number(self):
        with self.assertRaises(ValidationError):
            validate_frames(True)


# ==================================================================== BOUNDARY
class BoundaryCases(unittest.TestCase):
    def test_single_process_every_algorithm(self):
        for algo in scheduler.ALGORITHMS:
            r = scheduler.simulate([one(burst=4)], algo, 2)
            self.assertEqual(r["avg_waiting"], 0)
            self.assertEqual(r["context_switches"], 0)

    def test_idle_gap_at_start(self):
        r = scheduler.simulate([one(arrival=5, burst=2)], "FCFS")
        self.assertEqual(r["gantt"][0], ("IDLE", 0, 5))
        self.assertLess(r["cpu_utilisation"], 100)

    def test_idle_gap_in_middle(self):
        r = scheduler.simulate([one("A", 0, 2), one("B", 6, 2)], "SJF")
        self.assertIn(("IDLE", 2, 6), r["gantt"])

    def test_quantum_one(self):
        r = scheduler.simulate([one("A", 0, 3), one("B", 0, 3)], "RR", 1)
        self.assertEqual([g[0] for g in r["gantt"]], ["A", "B", "A", "B", "A", "B"])

    def test_quantum_larger_than_all_bursts_equals_fcfs(self):
        rr = scheduler.simulate(TEXTBOOK_PROCS, "RR", 100)["avg_waiting"]
        self.assertEqual(rr, scheduler.simulate(TEXTBOOK_PROCS, "FCFS")["avg_waiting"])

    def test_equal_burst_tie_broken_by_arrival_then_pid(self):
        r = scheduler.simulate([one("B", 0, 3), one("A", 0, 3)], "SJF")
        self.assertEqual(r["gantt"][0][0], "A")

    def test_one_frame_every_new_page_faults(self):
        self.assertEqual(memory.page_replace([1, 2, 1, 2], 1, "LRU")["faults"], 4)

    def test_repeated_page_hits_with_one_frame(self):
        self.assertEqual(memory.page_replace([5, 5, 5, 5], 1, "FIFO")["faults"], 1)

    def test_frames_at_least_distinct_pages(self):
        for a in memory.PAGING:
            self.assertEqual(memory.page_replace(TEXTBOOK_REFS, 8, a)["faults"], 6, a)  # 6 distinct pages

    def test_single_page_reference(self):
        self.assertEqual(memory.page_replace([3], 4, "OPT")["faults"], 1)

    def test_frame_limits_accepted(self):
        self.assertEqual(validate_frames(1), 1)
        self.assertEqual(validate_frames(64), 64)

    def test_head_at_zero(self):
        r = disk.schedule([10, 20], 0, 100, "SCAN")
        self.assertEqual(r["total_movement"], 20)
        self.assertEqual(r["service_order"], [10, 20])

    def test_head_at_last_cylinder(self):
        r = disk.schedule([10, 20], 99, 100, "SCAN")
        self.assertEqual(r["service_order"], [20, 10])
        self.assertEqual(r["total_movement"], 89)

    def test_duplicate_disk_requests(self):
        r = disk.schedule([40, 40, 60], 50, 100, "FCFS")
        self.assertEqual(r["service_order"], [40, 40, 60])

    def test_request_equal_to_head(self):
        r = disk.schedule([50, 70], 50, 100, "SSTF")
        self.assertEqual(r["total_movement"], 20)

    def test_zero_resource_request_is_granted(self):
        self.assertTrue(deadlock.request(2, [0, 0, 0], AVAIL, MAXM, ALLOC)["granted"])

    def test_process_with_zero_need_finishes_first(self):
        r = deadlock.safety([0], [[2], [3]], [[2], [1]])
        self.assertEqual(r["sequence"][0], "P0")

    def test_allocation_with_no_fitting_partition(self):
        r = memory.allocate([10, 20], [50], "best")
        self.assertEqual(r["unplaced"], ["P1"])
        self.assertEqual(r["utilisation"], 0.0)


# ================================================================= INTEGRATION
def run_main(*args, stdin=None):
    return subprocess.run([sys.executable, os.path.join(ROOT, "main.py"), *args],
                          input=stdin, capture_output=True, text=True, cwd=ROOT, timeout=120)


class Integration(unittest.TestCase):
    def test_auto_mode_exit_code_zero(self):
        r = run_main("--auto", SAMPLE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("INTEGRATED PIPELINE", r.stdout)

    def test_auto_mode_bad_dataset_exit_code_two(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"processes": []}, fh)
        r = run_main("--auto", fh.name)
        os.unlink(fh.name)
        self.assertEqual(r.returncode, 2)
        self.assertIn("ERROR", r.stderr)

    def test_corrupt_json_rejected(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write("{ not json")
        r = run_main("--auto", fh.name)
        os.unlink(fh.name)
        self.assertEqual(r.returncode, 2)
        self.assertIn("not valid JSON", r.stderr)

    def test_missing_dataset_file(self):
        r = run_main("--auto", "/no/such/file.json")
        self.assertEqual(r.returncode, 2)

    def test_menu_exits_cleanly_on_zero(self):
        r = run_main(stdin="0\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Goodbye", r.stdout)

    def test_menu_survives_eof(self):
        r = run_main(stdin="")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Input closed", r.stdout)

    def test_menu_reprompts_on_bad_choice(self):
        r = run_main(stdin="abc\n99\n0\n")
        self.assertIn("not a whole number", r.stdout)
        self.assertIn("between 0 and 11", r.stdout)
        self.assertIn("Goodbye", r.stdout)

    def test_bad_manual_entry_then_recovery(self):
        keys = "2\n1\n-5\nx\n0\n4\n1\n0\n"       # bad arrival '-5', 'x', then valid 0,4,1
        r = run_main(stdin=keys)
        self.assertIn("enter a value between 0 and 1000", r.stdout)
        self.assertIn("Processes stored", r.stdout)

    def test_menu_runs_scheduler_comparison(self):
        r = run_main(stdin="3\n2\n4\n0\n")
        self.assertIn("CPU scheduling comparison", r.stdout)

    def test_invalid_pages_logged_and_reprompted(self):
        r = run_main(stdin="4\n1\nfoo\n1 2 3 1\n3\n2\n0\n")
        self.assertIn("whole number", r.stdout)
        self.assertIn("Page replacement: LRU", r.stdout)

    def test_pipeline_option(self):
        r = run_main(stdin="8\n0\n")
        self.assertIn("STAGE 4", r.stdout)

    def test_bash_sysinfo_helper(self):
        self.assertIn("Host system snapshot", bash_bridge.system_info())

    def test_bash_log_summary_helper(self):
        self.assertIn("Activity log summary", bash_bridge.log_summary())

    def test_bash_missing_script_raises(self):
        with self.assertRaises(bash_bridge.BashError):
            bash_bridge.run_script("nope.sh")

    def test_bash_log_summary_missing_file_raises(self):
        with self.assertRaises(bash_bridge.BashError):
            bash_bridge.log_summary("/no/such/log")

    def test_activity_log_is_written(self):
        run_main("--auto", SAMPLE)
        with open(os.path.join(ROOT, "logs", "activity.log")) as fh:
            self.assertIn("session started (auto)", fh.read())

    def test_page_stream_follows_schedule(self):
        procs = [dict(one("A", 0, 2), pages=[1, 2]), dict(one("B", 0, 2), pages=[9])]
        res = scheduler.simulate(procs, "RR", 1)
        stream = scheduler.page_reference_stream(res, procs)
        self.assertEqual(stream, [("A", 1), ("B", 9), ("A", 2), ("B", 9)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
