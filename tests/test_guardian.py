"""Run the real monitor loop with a virtual clock and no GPU, game or Lenovo service."""

import runpy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / "guardian.py"


class MonitorTest(unittest.TestCase):
    def simulate(self, case, any_load=False):
        monitor = runpy.run_path(str(SCRIPT))["monitor"]
        calls, results = [], []
        clock = SimpleNamespace(now=0.0)

        def sleep(seconds):
            clock.now += seconds

        def sample():
            changed = clock.now >= (1 if case == "brief" else 18)
            return dict(
                state=0,
                load=1 if case == "idle" else 95,
                mw=99000,
                width=16,
                gen=4 if changed and case != "fail" else 1,
            )

        def inventory():
            calls.append(clock.now)
            return SimpleNamespace(poll=lambda: 0, wait=lambda: int(case == "error"))

        with tempfile.TemporaryDirectory() as folder:
            monitor.__globals__.update(
                root=Path(folder),
                time=SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep),
                sample=sample,
                processes=lambda: "ldeapi.server.exe" if case == "busy" else "",
                hunt_focus=lambda: int(case != "other" and not (case == "lost" and clock.now > 11)),
                report=results.append,
                diagnostics=inventory,
            )
            monitor(SimpleNamespace(hours=0.07, any_load=any_load, trial=case != "monitor"))
        return calls, results

    def test_one_second(self):
        self.assertEqual(self.simulate("hunt"), ([1.0], ["GEN4_LOAD"]))

    def test_background_workload(self):
        self.assertEqual(self.simulate("other", True), ([1.0], ["GEN4_LOAD"]))
        self.assertEqual(self.simulate("lost", True), ([1.0], ["GEN4_LOAD"]))
        self.assertEqual(self.simulate("idle", True), ([], []))
        self.assertEqual(self.simulate("monitor", True), ([], []))

    def test_retry_limit(self):
        self.assertEqual(self.simulate("fail"), ([1.0, 91.0], ["STILL_GEN1"] * 2))

    def test_no_request(self):
        for case in ("brief", "idle", "other", "busy", "monitor"):
            with self.subTest(case=case):
                self.assertEqual(self.simulate(case), ([], []))

    def test_inconclusive_or_failed(self):
        self.assertEqual(self.simulate("lost")[1], ["UNCLEAR"])
        self.assertEqual(self.simulate("error")[1], ["ERROR"])
