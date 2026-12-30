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


import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from scripts.rollback_image_store import make_archive

class ExactArchive(unittest.TestCase):
    def setUp(self):
        self.blobs = {}
        self.tag = 'galant-recovered-cpu-lora:' + 'a' * 64
        self.layer = self.add(b'fictional layer')
        config = json.dumps({'rootfs': {'type':'layers','diff_ids':[self.layer]},'architecture':'amd64','os':'linux'}).encode()
        self.config = self.add(config)
        desc = lambda d, t: {'digest': d, 'size': len(self.blobs[d]), 'mediaType':t}
        self.manifest = self.add(json.dumps({'schemaVersion':2,'mediaType':'application/vnd.oci.image.manifest.v1+json','config':desc(self.config,'application/vnd.oci.image.config.v1+json'),'layers':[desc(self.layer,'application/vnd.oci.image.layer.v1.tar')]}).encode())
    def add(self, raw):
        digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
        self.blobs[digest] = raw
        return digest
    def fetch(self, digest, path):
        path.write_bytes(self.blobs[digest])
    def produce(self, expect, fail=False):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/'image.tar'
            if fail:
                with self.assertRaises((KeyError,ValueError)):
                    make_archive(self.fetch,self.manifest,expect,self.tag,dest)
                self.assertFalse(dest.exists())
            else:
                make_archive(self.fetch,self.manifest,expect,self.tag,dest)
                with tarfile.open(dest) as tar:
                    index = json.load(tar.extractfile("index.json"))
                    self.assertEqual(index["mediaType"], "application/vnd.oci.image.index.v1+json")
                    desc = index["manifests"][0]
                    self.assertEqual(desc["digest"], self.manifest)
                    self.assertEqual(desc["platform"], {"os": "linux", "architecture": "amd64"})
                    self.assertEqual(desc["annotations"]["io.containerd.image.name"], "docker.io/library/" + self.tag)
                    self.assertNotIn("manifest.json", tar.getnames())
                    for digest, raw in self.blobs.items():
                        self.assertEqual(tar.extractfile('blobs/sha256/'+digest.split(':')[1]).read(),raw)
    def test_exact_config(self): self.produce(self.config)
    def test_exact_manifest(self): self.produce(self.manifest)
    def test_mismatch(self): self.produce('sha256:'+'f'*64,True)
    def test_corrupt_layer(self):
        self.blobs[self.layer]=b'modified'
        self.produce(self.config,True)
    def test_missing_layer(self):
        del self.blobs[self.layer]
        self.produce(self.config,True)
    def test_corrupt_config(self):
        self.blobs[self.config]=b'{}'
        self.produce(self.config,True)

    def test_orphaned_index_id_recovers_exact_platform_manifest(self):
        # Production audit: old Container.Image does not exist, but a live
        # ImageManifestDescriptor points to verified config and all layers.
        missing_index = "sha256:"+"d"*64
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"image.tar"
            actual = make_archive(self.fetch,self.manifest,missing_index,self.tag,dest,self.manifest)
            self.assertEqual(actual,self.config)
            self.assertTrue(dest.exists())
            with self.assertRaises(ValueError):
                make_archive(self.fetch,self.manifest,missing_index,self.tag,Path(tmp)/"bad.tar","sha256:"+"e"*64)





class IndependentArchiveStore(unittest.TestCase):
    def setUp(self):
        import json, hashlib
        from scripts import rollback_image_store as store
        self.store = store
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/"archive"
        self.source = Path(self.temp.name)/"source"
        self.source.mkdir()
        self.revision = "a"*40
        self.identity = "sha256:"+"b"*64
        self.meta = {"sha": self.revision, "transport": "ssh", "images": {}}
        for n in store.NAMES:
            path = self.source/(n+".tar.zst")
            path.write_bytes(n.encode())
            self.meta["images"][n] = {"id": self.identity,
                                      "archive_sha256": "sha256:"+hashlib.sha256(n.encode()).hexdigest()}

    def test_preserve_and_verify_exact_archives(self):
        self.store.preserve(self.root,self.revision,self.source,self.meta)
        self.store.preserve(self.root,self.revision,self.source,self.meta)
        self.store.verify_generation(self.root,self.revision,self.meta)
        self.assertEqual((self.root/self.revision).stat().st_mode & 0o777,0o700)

    def test_corruption_rejects_without_replacing_good_archive(self):
        self.store.preserve(self.root,self.revision,self.source,self.meta)
        self.source.joinpath("cpu-lora.tar.zst").write_bytes(b"corrupt")
        # Existing trusted copy remains unchanged.
        self.store.preserve(self.root,self.revision,self.source,self.meta)
        self.store.verify_generation(self.root,self.revision,self.meta)
        self.root.joinpath(self.revision,"cpu-lora.tar.zst").write_bytes(b"tamper")
        with self.assertRaises(ValueError):
            self.store.preserve(self.root,self.revision,self.source,self.meta)

    def test_refuse_corrupt_first_generation(self):
        self.source.joinpath("cpu-lora.tar.zst").write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.store.preserve(self.root,self.revision,self.source,self.meta)
        self.assertFalse((self.root/self.revision).exists())

    def test_recovery_never_accepts_wrong_running_identity(self):
        from unittest.mock import patch
        self.store.preserve(self.root,self.revision,self.source,self.meta)
        original = "galant-candidate-cpu-lora:"+self.revision
        with patch.object(self.store,"cmd") as cmd:
            self.assertFalse(self.store.recover_cached(self.root,original,"sha256:"+"0"*64,"","galant-stable-cpu-lora-manager:rollback"))
            cmd.assert_not_called()

    def test_recovery_checks_loaded_image_and_commit(self):
        from unittest.mock import patch
        self.store.preserve(self.root,self.revision,self.source,self.meta)
        original = "galant-candidate-cpu-lora:"+self.revision
        tag = "galant-stable-cpu-lora-manager:rollback"
        def fake(*args,**kwargs):
            if args[2]=="inspect":
                return self.revision if "revision" in args[4] else self.identity
            return ""
        with patch.object(self.store,"cmd",side_effect=fake) as cmd:
            self.assertTrue(self.store.recover_cached(self.root,original,self.identity,"",tag))
            cmd.assert_any_call("docker","image","tag","galant-ci-cpu-lora",tag)
        with patch.object(self.store,"cmd",side_effect=lambda *a,**k: "wrong-revision" if a[2]=="inspect" and "revision" in a[4] else fake(*a,**k)):
            with self.assertRaises(ValueError):
                self.store.recover_cached(self.root,original,self.identity,"",tag)

    def test_retention_preserves_unknown_and_active(self):
        self.store.preserve(self.root,self.revision,self.source,self.meta)
        old = "c"*40
        oldmeta = dict(self.meta,sha=old)
        self.store.preserve(self.root,old,self.source,oldmeta)
        unknown = self.root/("d"*40)
        unknown.mkdir(mode=0o700)
        (unknown/"unrelated").write_text("untouched")
        self.store.retain(self.root,self.revision)
        self.assertFalse((self.root/old).exists())
        self.assertTrue((self.root/self.revision).exists())
        self.assertEqual((unknown/"unrelated").read_text(),"untouched")

    def test_content_candidates_exact_only(self):
        d = "sha256:"+"c"*64
        x = "sha256:"+"d"*64
        listing = f"{self.identity} 10B\n{d} 100B containerd.io/gc.ref.content.config={self.identity}\n{x} 200B other"
        self.assertEqual(self.store.local_manifest_candidates(listing,self.identity,d),[d])
        self.assertEqual(self.store.local_manifest_candidates(listing,self.identity,""),[self.identity,d])
        self.assertEqual(self.store.local_manifest_candidates(listing,self.identity,"sha256:"+"0"*64),[])

    def test_manual_and_automatic_supervisors_have_different_names(self):
        compose = (ROOT/"docker-compose.preview.yml").read_text()
        self.assertIn("image: galant-post-preview-cpu-lora-manager:local",compose)
        self.assertIn("image: galant-post-preview-cpu-lora-manual:local",compose)

class DockerStoreCompatibility(unittest.TestCase):
    def test_manifest_proof_config_and_commit(self):
        import hashlib, json
        from unittest.mock import patch
        from scripts import rollback_image_store as store
        revision = "a"*40
        config_body = json.dumps({"config":{"Labels":{"org.opencontainers.image.revision":revision}}}).encode()
        config = "sha256:"+hashlib.sha256(config_body).hexdigest()
        manifest_body = json.dumps({"config":{"digest":config},"layers":[]}).encode()
        manifest = "sha256:"+hashlib.sha256(manifest_body).hexdigest()
        fixture = {config:config_body,manifest:manifest_body}
        with patch.object(store,"content_sources",return_value=[("ctr","content")]), patch.object(store.subprocess,"check_output",side_effect=lambda args,**kw:fixture[args[-1]]):
            self.assertTrue(store.manifest_config_matches(manifest,config,revision))
            self.assertFalse(store.manifest_config_matches(manifest,config,"b"*40))
            self.assertFalse(store.manifest_config_matches(manifest,"sha256:"+"f"*64,revision))
        fixture[manifest]=b'{"config":{}}'
        with patch.object(store,"content_sources",return_value=[("ctr","content")]), patch.object(store.subprocess,"check_output",side_effect=lambda args,**kw:fixture[args[-1]]):
            self.assertFalse(store.manifest_config_matches(manifest,config,revision))

    def test_runtime_archive_identity_proof_survives_missing_index(self):
        from unittest.mock import patch
        from scripts import rollback_image_store as store
        fixture=IndependentArchiveStore()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        store.preserve(fixture.root,fixture.revision,fixture.source,fixture.meta)
        index="sha256:"+"e"*64
        manifest="sha256:"+"f"*64
        store.record_runtime(fixture.root,fixture.revision,{"cpu-lora-manager":{"group":"cpu-lora","id":index,"manifest":manifest,"config":fixture.identity}})
        with patch.object(store,"manifest_config_matches",return_value=False), patch.object(store,"image_config_matches",return_value=True), patch.object(store,"cmd"):
            self.assertTrue(store.recover_cached(fixture.root,"galant-candidate-cpu-lora:"+fixture.revision,index,manifest,"galant-stable-cpu-lora-manager:rollback"))
            self.assertFalse(store.recover_cached(fixture.root,"galant-candidate-cpu-lora:"+fixture.revision,index,"sha256:"+"1"*64,"galant-stable-cpu-lora-manager:rollback"))


class SavedConfigIdentity(unittest.TestCase):
    def test_saved_config_bytes_and_revision_not_daemon_id(self):
        import io
        from scripts import rollback_image_store as store
        revision = "a" * 40
        layer = "sha256:" + "b" * 64
        raw = json.dumps({"rootfs": {"type": "layers", "diff_ids": [layer]},
                          "config": {"Labels": {"org.opencontainers.image.revision": revision}}}).encode()
        digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        path = "blobs/sha256/" + digest.split(":")[1]
        entry = {"Config": path, "Layers": ["layer.tar"]}
        def archive(entries):
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w") as tar:
                info = tarfile.TarInfo(path)
                info.size = len(raw)
                tar.addfile(info, io.BytesIO(raw))
                store.add_json(tar, "manifest.json", entries)
            stream.seek(0)
            return stream
        self.assertEqual(store.archive_config_digest(archive([entry]), revision), digest)
        with self.assertRaises(ValueError):
            store.archive_config_digest(archive([entry]), "c" * 40)
        with self.assertRaises(ValueError):
            store.archive_config_digest(archive([entry, entry]), revision)

    def test_reimport_with_new_index_requires_config_proof(self):
        from unittest.mock import patch
        from scripts import rollback_image_store as store
        config = "sha256:" + "a" * 64
        index = "sha256:" + "b" * 64
        with patch.object(store, "cmd", return_value=index), \
                patch.object(store, "manifest_config_matches", return_value=False), \
                patch.object(store, "streamed_config_digest", return_value=config) as proof:
            self.assertTrue(store.image_config_matches("recovered:test", config))
            proof.assert_called_once_with(["docker", "image", "save", "recovered:test"], None)
            proof.return_value = index
            self.assertFalse(store.image_config_matches("recovered:test", config))

