"""Run with python -m tests.benchmark_precision --repeat 3 on Linux."""
import argparse
import json
import resource
import tempfile
import time

import cv2

from gradeforge.analyze import analyze_card
from gradeforge.intelligence.service import Intelligence
from tests.synth import comprehensive_photos


def macros(photos, side, count):
    if count < 13:
        return []
    prefixes = [side + "_corner_"]
    if count == 23:
        prefixes.append(side + "_edge_")
    views = [(key, value, key[len(side)+1:]) for key, value in photos.items()
             if key.startswith(tuple(prefixes))]
    views.append((side + "_closeup", photos[side + "_closeup"], None))
    if side == "front":
        views.append(("detail", photos["detail"], "surface"))
    return views


def benchmark(engine, repeat):
    photos = comprehensive_photos()
    for count in (1, 2, 13, 23):
        angles = [photos["angled_1"], photos["angled_2"]] if count == 23 else []
        front, back = (macros(photos, side, count) for side in ("front", "back"))
        assert min(count, 2) + len(front) + len(back) + len(angles) == count
        for run in range(repeat):
            start, cpu = time.perf_counter(), time.process_time()
            report, _ = analyze_card(
                photos["front_full"], photos["back_full"] if count > 1 else None,
                angles, [], front, back, intelligence=engine,
            )
            print(json.dumps(dict(
                photos=count, run=run, seconds=time.perf_counter()-start,
                process_seconds=time.process_time()-cpu,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                cv_seconds=report["processing"]["computer_vision_seconds"],
                unique_checks=report["photo_analysis"]["unique_checks_evaluated"],
                diagnostics=report.get("precision", {}).get("diagnostic_counts"),
            )), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("repeat must be positive")
    cv2.setNumThreads(1)
    with tempfile.TemporaryDirectory() as root:
        benchmark(Intelligence(root + "/catalog.db"), args.repeat)
