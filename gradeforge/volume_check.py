"""Operator-only Fly snapshot verification. Never log tokens, IDs or response bodies."""
from datetime import datetime, timezone
import json
import os
import re
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(path, method="GET"):
    request = Request("https://api.machines.dev/v1/apps/gradeforgepsa/volumes" + path,
                      headers={"Authorization":"Bearer " + os.environ["FLY_API_TOKEN"]},
                      method=method)
    with build_opener(NoRedirect).open(request, timeout=20) as res:
        raw = res.read(2000000)
        return json.loads(raw) if raw else None


def verify(api, now, create=False, sleep=time.sleep):
    volumes = [v for v in api("") if v["name"] == "gradeforge_data" and v["state"] == "created"]
    if not volumes:
        raise RuntimeError("No active application volume")
    for v in volumes:
        if not re.fullmatch(r"vol_[A-Za-z0-9]+",v["id"]):
            raise ValueError("Invalid volume response")
        path = "/" + v["id"] + "/snapshots"

        def current():
            for item in api(path):
                if item["status"] != "created":
                    continue
                timestamp = datetime.fromisoformat(item["created_at"].replace("Z","+00:00"))
                if -300 <= (now - timestamp).total_seconds() <= 36*3600:
                    return True
            return False

        if current():
            continue
        if not create:
            raise RuntimeError("Snapshot missing or stale")
        api(path,"POST")
        for _ in range(18):
            sleep(10)
            if current():
                break
        else:
            raise RuntimeError("Snapshot creation not confirmed")
    return len(volumes)


if __name__ == "__main__":
    try:
        count = verify(call,datetime.now(timezone.utc),os.getenv("CREATE_IF_STALE")=="true")
    except Exception as exc:
        raise SystemExit("Snapshot verification failed: " + type(exc).__name__) from None
    print(f"Verified a completed snapshot within 36 hours for all {count} active data volumes.")
