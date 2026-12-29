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

class Snapshot(unittest.TestCase):
    """The production preflight must prove image identity before pinning it."""

    def scenario(self, scenario):
        functions = UPDATER[UPDATER.index("snapshot_running_image() {"):
                            UPDATER.index("# Capture the image actually running")]
        fixture = r"""
set -Eeuo pipefail
scenario="$1"
mock_id="sha256:$(printf '%064d' 1)"
mock_other="sha256:$(printf '%064d' 2)"
mock_manifest="sha256:$(printf '%064d' 3)"
mock_original="galant-preview-api:latest"
mock_tag="galant-stable-api:rollback"
if [[ "$scenario" == pinned* ]]; then
    mock_original="registry.example/galant/api@$mock_manifest"
fi
timeout() { shift; "$@"; }
docker() {
    if [[ "$1 $2" == "container inspect" ]]; then
        case "$4" in
            '{{.Image}}') echo "$mock_id" ;;
            '{{.Config.Image}}') echo "$mock_original" ;;
            *ImageManifestDescriptor*)
                if [[ "$scenario" == manifest || "$scenario" == bad_manifest ]]; then
                    echo "$mock_manifest"
                else
                    return 1
                fi ;;
            *) return 1 ;;
        esac
    elif [[ "$1 $2" == "image ls" ]]; then
        if [[ "$scenario" == alternate ]]; then
            printf '%s %s\n' "$mock_id" alternate:old
        fi
    elif [[ "$1 $2" == "image pull" ]]; then
        echo "pull $3" >> actions
        [[ "$3" == "$mock_original" && "$scenario" != pinned_unavailable ]] || return 1
        touch recovered
    elif [[ "$1 $2" == "image inspect" ]]; then
        local ref="$5" field="$4" result=""
        if [[ "$ref" == "$mock_tag" ]]; then
            [[ -f pinned ]] || return 1
            result="$(cat pinned)"
            if [[ "$scenario" == alias_mismatch ]]; then result="$mock_other"; fi
        elif [[ "$scenario" == pinned* ]]; then
            [[ -f recovered && "$ref" == "$mock_original" ]] || return 1
            if [[ "$scenario" == pinned_wrong ]]; then result="$mock_other"; else result="$mock_id"; fi
        elif [[ "$scenario" == missing ]]; then
            return 1
        elif [[ "$ref" == "$mock_id" || "$ref" == "${mock_id#sha256:}" ]]; then
            if [[ "$scenario" == alternate || "$scenario" == moved ||
                  "$scenario" == manifest || "$scenario" == bad_manifest ]]; then
                return 1
            fi
            result="$mock_id"
        elif [[ "$ref" == "$mock_original" ]]; then
            case "$scenario" in
                moved|manifest|bad_manifest|alternate) result="$mock_other" ;;
                *) result="$mock_id" ;;
            esac
        elif [[ "$ref" == alternate:old && "$scenario" == alternate ]]; then
            result="$mock_id"
        else
            return 1
        fi
        if [[ "$field" == '{{.Id}}' ]]; then
            echo "$result"
        elif [[ "$field" == *Descriptor* ]]; then
            if [[ "$scenario" == manifest ]]; then echo "$mock_manifest"; else echo "$mock_other"; fi
        else
            return 1
        fi
    elif [[ "$1 $2" == "image tag" ]]; then
        echo "tag $3 $4" >> actions
        if [[ "$scenario" == name_only && "$3" != "$mock_original" ]]; then return 1; fi
        if [[ "$scenario" == hex_only && "$3" != "${mock_id#sha256:}" ]]; then return 1; fi
        docker image inspect --format '{{.Id}}' "$3" > pinned
    else
        echo "unexpected docker command $*" >&2
        return 1
    fi
}
"""
        with tempfile.TemporaryDirectory() as directory:
            run = subprocess.run(
                ["bash", "-c", fixture + functions +
                 '\nsnapshot_running_image api container "$mock_tag"\n', "_", scenario],
                cwd=directory, capture_output=True, text=True, timeout=10)
            actions = Path(directory) / "actions"
            return run.returncode, run.stderr, actions.read_text() if actions.exists() else ""

    def test_exact_identity_paths(self):
        for scenario, ref in (("direct", "sha256:"), ("hex_only", "0000"),
                              ("name_only", "galant-preview-api:latest"),
                              ("alternate", "alternate:old"),
                              ("manifest", "galant-preview-api:latest")):
            with self.subTest(scenario=scenario):
                status, diagnostics, actions = self.scenario(scenario)
                self.assertEqual(status, 0, diagnostics)
                self.assertIn("service=api verified", diagnostics)
                self.assertIn("tag " + ref, actions)

    def test_moved_tag_or_unproven_manifest_never_selected(self):
        for scenario in ("moved", "missing", "bad_manifest"):
            with self.subTest(scenario=scenario):
                status, diagnostics, actions = self.scenario(scenario)
                self.assertNotEqual(status, 0)
                self.assertIn("service=api missing_exact_image", diagnostics)
                self.assertEqual(actions, "")

    def test_alias_identity_is_verified_after_tagging(self):
        status, diagnostics, actions = self.scenario("alias_mismatch")
        self.assertNotEqual(status, 0)
        self.assertIn("alias_identity_mismatch", diagnostics)
        self.assertIn("tag ", actions)

    def test_pinned_recovery_can_not_pull_moved_latest_or_accept_wrong_image(self):
        for scenario, expected_status in (("pinned_ok", 0), ("pinned_wrong", 1),
                                          ("pinned_unavailable", 1)):
            with self.subTest(scenario=scenario):
                status, diagnostics, actions = self.scenario(scenario)
                self.assertEqual(status, expected_status, diagnostics)
                self.assertIn("pull registry.example/galant/api@sha256:", actions)
                self.assertNotIn(":latest", actions)
                if expected_status:
                    self.assertNotIn("tag ", actions)
                    self.assertIn("missing_exact_image", diagnostics)
                else:
                    self.assertIn("service=api verified", diagnostics)
                    self.assertIn("tag registry.example/galant/api@sha256:", actions)
