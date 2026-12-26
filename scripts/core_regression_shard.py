"""Deterministic pytest node sharding with durable per-test evidence."""
import hashlib
import json
import os
from pathlib import Path
import pytest

def main():
    index = int(os.environ["SHARD_INDEX"])
    count = int(os.environ["SHARD_COUNT"])
    if not 0 <= index < count:
        raise ValueError("Invalid shard")
    out = Path("core-evidence")
    out.mkdir(exist_ok=True)
    class Evidence:
        def pytest_collection_modifyitems(self, session, config, items):
            nodes = [item.nodeid for item in items]
            if len(nodes) != len(set(nodes)):
                raise ValueError("Duplicate collected node IDs")
            selected = [item for item in items if int(hashlib.sha256(item.nodeid.encode()).hexdigest(), 16) % count == index]
            chosen = {item.nodeid for item in selected}
            (out / "manifest.json").write_text(json.dumps({"commit": os.environ["GITHUB_SHA"], "index": index, "count": count, "all": sorted(nodes), "selected": sorted(chosen)}))
            config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in chosen])
            items[:] = selected

        def pytest_runtest_logreport(self, report):
            with (out / "reports.jsonl").open("a") as stream:
                stream.write(json.dumps({"nodeid": report.nodeid, "phase": report.when, "outcome": report.outcome, "duration": report.duration, "detail": str(report.longrepr) if report.failed or report.skipped else None}) + "\n")
                stream.flush()
                os.fsync(stream.fileno())

    raise SystemExit(pytest.main(["tests", "-v", "--tb=short", "--junitxml=core-evidence/junit.xml", "--durations=30"], plugins=[Evidence()]))

if __name__ == "__main__":
    main()
