import unittest

from scripts.ci_metrics import summarize


class Metrics(unittest.TestCase):
    def test_parallel_jobs_and_retry(self):
        start = "2026-12-28T12:00:00Z"
        retry = "2026-12-28T12:10:00Z"
        end = "2026-12-28T12:11:01Z"
        run = dict(id=1, head_sha="abc", conclusion="success", run_attempt=2,
                   created_at=start, run_started_at=retry, updated_at=end)
        job = dict(name="group", conclusion="success", steps=[], started_at=retry, completed_at=end)
        data = summarize(run, [job, job, dict(job, conclusion="skipped")], 0.01)
        self.assertEqual(data["wall_seconds"], 661)
        self.assertEqual(data["attempt_seconds"], 61)
        self.assertEqual(data["rounded_runner_minutes"], 4)
        self.assertEqual(data["estimated_usd"], 0.04)
        self.assertIsNone(summarize(run, [job])["estimated_usd"])
