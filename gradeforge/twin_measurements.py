"""Review evidence in the photographed plane only. No thresholds or grading votes."""
from collections import defaultdict
from math import isfinite


def _positive(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def image_geometry(finding, detection, box, primary):
    """Use detector measurements, never the enclosing ROI as segmented damage.

    Invert the detector's own nominal conversion for relative lengths. This
    recovers an approximate canvas span, not independent physical scale.
    """
    if (not box or not primary or finding.get("classification") == "indeterminate_resolution"
            or (finding.get("resolvability") or {}).get("at_resolution_limit") is not False):
        return None
    width, height = detection["canvas"]
    kind = finding.get("category")
    metrics = finding.get("measurements") or {}
    evidence = {}
    if kind in ("surface_linear_mark", "surface_relief_line"):
        line_width = metrics.get("width_px")
        if _positive(line_width) and line_width <= width:
            evidence["line_width_in_canvas_widths"] = line_width / width
        length = metrics.get("length_mm")
        ppm = detection.get("px_per_mm")
        if _positive(ppm) and _positive(length) and isfinite(length * ppm):
            evidence["length_in_canvas_widths"] = length * ppm / width
            bounds = (finding.get("measurement_intervals") or {}).get("length_mm") or {}
            lo, hi = bounds.get("lower"), bounds.get("upper")
            if (type(lo) in (int, float) and _positive(hi) and 0 <= lo <= length <= hi
                    and isfinite(hi * ppm)):
                evidence["registration_span_in_canvas_widths"] = [lo * ppm / width, hi * ppm / width]
    elif kind == "surface_relief_dipole":
        a, b = metrics.get("positive_area_px"), metrics.get("negative_area_px")
        if _positive(a) and _positive(b) and a+b <= finding["box"][2]*finding["box"][3]:
            evidence["response_fraction"] = (a+b)/(width*height)
    elif kind in ("edge_notch", "edge_whitening"):
        # These two detectors define their along-edge bounds by the observed
        # run. Rough-cut and corner ROIs instead enclose a whole inspection area.
        if (finding.get("detector") or {}).get("id") == "edge."+kind:
            x, y, w, h = box
            side = finding.get("target")
            if side in ("edge_top", "edge_bottom"):
                evidence["edge_run"] = [x, min(1., x+w)]
            elif side in ("edge_left", "edge_right"):
                evidence["edge_run"] = [y, min(1., y+h)]
    elif kind in ("corner_whitening", "corner_fray"):
        ratio = metrics.get("whitening_fraction")
        if _positive(ratio) and ratio <= 1:
            evidence["near_white_band_fraction"] = ratio
    if evidence:
        return dict(scale="rectified_image", **evidence)
    return None


def explain(row):
    """Explain why a particular label is or is not available after reconciliation."""
    if row["status"] == "contradicted":
        return "The observations disagree at this location. Check the original views."
    if row["status"] == "rejected":
        return "This observation was excluded from severity review."
    if row["severity_intervals"]:
        return "Measurement uncertainty crosses a severity boundary."
    if row["registration_uncertainty_unavailable"]:
        return "There is too little nearby detail to check image alignment."
    if row["severity"] != "unresolved":
        return "This label comes from the review of this finding. Physical severity is uncalibrated."
    if row["status"] == "confirmed" or row["status"] == "not_assessable":
        return "The available evidence cannot establish the extent reliably."
    return "Verify whether this is damage before assigning severity."


def _union(intervals):
    """Union of normalized detector runs, including any gaps bridged by that detector."""
    end = total = 0.
    for left, right in sorted(intervals):
        total += max(0., right - max(end, left))
        end = max(end, right)
    return min(1., total)


def category_review(defects):
    """Separate sides and retain disagreement. A review summary is not a condition score."""
    groups = defaultdict(list)
    for row in defects:
        if row["status"] == "rejected":
            continue
        prefix = (row["category"] or "").partition("_")[0]
        category = {"edge": "edges", "corner": "corners", "surface": "surface"}.get(prefix, "other")
        groups[row["side"], category].append(row)
    results = []
    for (side, category), rows in sorted(groups.items()):
        reviewed = [r for r in rows if r["status"] == "confirmed" and r["severity"] != "unresolved"]
        regions = sorted({r["target"] for r in reviewed if r["target"]})
        unresolved = len(rows) - len(reviewed)
        runs = defaultdict(list)
        for r in reviewed:
            span = (r["geometry_evidence"] or {}).get("edge_run")
            if span:
                runs[r["target"]].append(span)
        labels = {r["severity"] for r in reviewed}
        strongest = next((s for s in ("moderate", "minor") if s in labels), None)
        summary = (f"Strongest reviewed label across {len(regions)} regions is {strongest}."
                   if strongest else "No reliable severity label yet.")
        if unresolved:
            summary += f" {unresolved} unresolved observation{'s' if unresolved != 1 else ''}."
        results.append(dict(side=side, category=category, reviewed_regions=regions,
                            reviewed_edge_span_fraction={k: _union(v) for k,v in runs.items()},
                            strongest_reviewed_label=strongest, unresolved=unresolved, summary=summary))
    return results


def scope(evidence):
    """Describe only observed signals, with scale and uncertainty limitations."""
    if not evidence:
        return "Physical dimensions are unavailable."
    if "edge_run" in evidence:
        start, end = evidence["edge_run"]
        text = f"The detected run spans about {100*(end-start):.2g}% of this edge."
    elif "response_fraction" in evidence:
        text = f"The bright and dark responses cover about {100*evidence['response_fraction']:.2g}% of the image."
    elif "near_white_band_fraction" in evidence:
        text = f"About {evidence['near_white_band_fraction']:.1%} of the inspected corner band appears near white."
    elif "length_in_canvas_widths" in evidence:
        text = f"The line spans about {100*evidence['length_in_canvas_widths']:.2g}% of a card width."
        if evidence.get("registration_span_in_canvas_widths"):
            lo, hi = evidence["registration_span_in_canvas_widths"]
            text += f" Alignment alone gives a range of {lo:.1%} to {hi:.1%}."
    else:
        text = "Only the width of the image response is available."
    return text + " Image measurements cannot establish physical size or depth here."
