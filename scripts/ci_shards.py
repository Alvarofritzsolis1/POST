"""pytest plugin and independent, fail-closed reducer for GALANT CI."""
from collections import Counter, defaultdict
import json
import os
import resource
import shutil
from pathlib import Path
import sys

COUNT = 8
WEIGHTS = Path(__file__).with_name("ci_durations.json")
ALLOWED_SKIPS = {
    "tests/test_network.py::test_concurrent_administrators_cannot_overallocate[sqlite]",
    "tests/test_network.py::test_legacy_admin_route_cannot_remove_both_administrators_concurrently[sqlite]",
    "tests/test_javiera_201_real_source.py::test_private_original_import_edit_download_keeps_graphics_and_namespaces",
}


def partition(nodes, weights):
    """Longest processing time first. Preserve pytest order and module fixtures."""
    sizes = Counter(node.split("::")[0] for node in nodes)
    if len(nodes) != len(set(nodes)) or len(sizes) < COUNT:
        raise ValueError("Duplicate node IDs or insufficient modules")
    estimates = {name: max(0.05, weights.get(name, size)) for name, size in sizes.items()}
    loads = [0.0] * COUNT
    owners = {}
    for name in sorted(sizes, key=lambda n: (-estimates[n], n)):
        group = loads.index(min(loads))
        owners[name] = group
        loads[group] += estimates[name]
    return {node: owners[node.split("::")[0]] for node in nodes}


def network():
    rows = [line.split(":")[1].split() for line in Path("/proc/net/dev").read_text().splitlines()[2:]]
    return [sum(int(row[i]) for row in rows) for i in (0, 8)]


class Shard:
    def __init__(self, index, folder):
        self.initial_bytes = network()
        self.index = index
        self.folder = folder
        self.inventory = []
        self.results = {}
        self.finished = []
        self.seconds = defaultdict(float)
        self.subtests = 0

    def pytest_collection_modifyitems(self, session, config, items):
        self.inventory = [item.nodeid for item in items]
        owners = partition(self.inventory, json.loads(WEIGHTS.read_text()))
        items[:] = [item for item in items if owners[item.nodeid] == self.index]

    def pytest_deselected(self, items):
        if items:
            raise ValueError("Unexpected deselection before partition")

    def pytest_runtest_logreport(self, report):
        node = report.nodeid
        self.seconds[node.split("::")[0]] += report.duration
        if hasattr(report, "context"):
            self.subtests += 1
        if report.failed:
            self.results[node] = "failed"
        elif report.skipped and self.results.get(node) != "failed":
            self.results[node] = "skipped"
        elif report.when == "call":
            self.results.setdefault(node, "passed")

    def pytest_runtest_logfinish(self, nodeid, location):
        self.finished.append(nodeid)

    def pytest_sessionfinish(self, session, exitstatus):
        usage = resource.getrusage(resource.RUSAGE_SELF)
        delta = [end - start for start, end in zip(self.initial_bytes, network())]
        metrics = dict(pytest_cpu_s=usage.ru_utime + usage.ru_stime, pytest_peak_kib=usage.ru_maxrss,
                       disk_free=shutil.disk_usage(".").free, host_rx_bytes=delta[0], host_tx_bytes=delta[1])
        data = dict(resources=metrics, index=self.index, inventory=self.inventory, results=self.results,
                    finished=self.finished, seconds=self.seconds, status=int(exitstatus),
                    subtests=self.subtests, sha=os.environ["GITHUB_SHA"])
        (self.folder / f"group-{self.index}.json").write_text(json.dumps(data))


def combine(folder, sha):
    groups = [json.loads((folder / f"group-{i}.json").read_text()) for i in range(COUNT)]
    nodes = json.loads((folder / "inventory.json").read_text())
    owners = partition(nodes, json.loads(WEIGHTS.read_text()))
    results = {}
    durations = Counter()
    for i, data in enumerate(groups):
        expected = {n for n in nodes if owners[n] == i}
        if (data["index"] != i or data["sha"] != sha or data["inventory"] != nodes
                or Counter(data["finished"]) != Counter(expected)
                or set(data["results"]) != expected):
            raise ValueError(f"Incomplete, duplicate or foreign test evidence in shard {i}")
        results.update(data["results"])
        durations.update(data["seconds"])
    counts = Counter(results.values())
    skipped = sorted(n for n, result in results.items() if result == "skipped")
    failed = sorted(n for n, result in results.items() if result == "failed")
    summary = dict(sha=sha, collected=len(nodes), counts=counts, skipped=skipped,
                   failed=failed, subtests=sum(d["subtests"] for d in groups),
                   shard_seconds=[round(sum(d["seconds"].values()), 2) for d in groups])
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    (folder / "ci_durations.json").write_text(json.dumps(
        {k: round(v, 3) for k, v in durations.items()}, sort_keys=True, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    if (failed or set(skipped) - ALLOWED_SKIPS or any(d["status"] != 0 for d in groups)
            or counts["passed"] + counts["skipped"] != len(nodes)):
        raise ValueError("Failed, interrupted or unexpectedly skipped tests")
    return summary


if __name__ == "__main__":
    if sys.argv[1] == "combine":
        combine(Path(sys.argv[2]), os.environ["GITHUB_SHA"])
    elif sys.argv[1] == "inventory":
        import pytest

        class Inventory:
            def pytest_collection_finish(self, session):
                Path(sys.argv[2]).write_text(json.dumps([item.nodeid for item in session.items]))

        raise SystemExit(pytest.main(["--collect-only", "-qq"], plugins=[Inventory()]))
    else:
        import pytest
        raise SystemExit(pytest.main(["-q", "-rs", "--durations=20"],
                                     plugins=[Shard(int(sys.argv[1]), Path(sys.argv[2]))]))
