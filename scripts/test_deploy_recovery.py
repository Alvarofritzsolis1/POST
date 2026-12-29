"""Exercise the actual updater's EXIT trap in a disposable shell without a daemon."""
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
UPDATER = (ROOT / "scripts/update-preview.sh").read_text()


class Rollback(unittest.TestCase):
    def scenario(self, phase):
        functions = UPDATER[UPDATER.index('probe_pid=""'):UPDATER.index("trap rollback EXIT") + len("trap rollback EXIT")]
        with tempfile.TemporaryDirectory() as directory:
            fixture = r"""
set -Eeuo pipefail
previous_ref=stable
state="$PWD/images"
mkdir "$state"
echo '{"services":{}}' > "$state/previous.json"
printf 'synthetic' > record
switched=1
runtime_changed=1
previous_has_calc=0
facebook_services=()
training_services=()
max_power_services=()
previous_training=()
previous_max_power=()
existing_ai=()
calc_services=()
git() { echo "git $*" >> actions; }
report_time() { echo "$1" >> actions; }
fake_docker() { echo "docker $*" >> actions; }
configure_compose() { compose=(fake_docker compose); }
wait_for_health() { echo "health $*" >> actions; [[ $1 == stable ]]; }
configure_compose
"""
            fault = {"prepare": "runtime_changed=0; exit 71", "migration": "false",
                     "startup": "exit 42", "success": "switched=0; exit 0"}[phase]
            run = subprocess.run(["bash", "-c", fixture + functions + "\n" + fault],
                                 cwd=directory, capture_output=True, text=True, timeout=10)
            events = Path(directory) / "actions"
            self.assertEqual((Path(directory) / "record").read_text(), "synthetic")
            return run.returncode, events.read_text() if events.exists() else ""

    def test_preflight(self):
        status, trace = self.scenario("prepare")
        self.assertEqual(status, 71)
        self.assertIn("git checkout --detach stable", trace)
        self.assertNotIn("docker", trace)

    def test_after_freeze(self):
        for phase, expected in (("migration", 1), ("startup", 42)):
            with self.subTest(phase=phase):
                status, trace = self.scenario(phase)
                self.assertEqual(status, expected)
                self.assertIn("previous.json up -d --no-build --pull never", trace)
                self.assertIn("health stable", trace)
                self.assertNotIn("--build", trace)
                self.assertNotIn("down", trace)

    def test_success(self):
        self.assertEqual(self.scenario("success"), (0, ""))
