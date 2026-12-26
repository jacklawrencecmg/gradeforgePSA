"""Empirical registration sensitivity intervals, not calibrated confidence bounds."""
import math


def interval(value, error_px, ppm):
    if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (value,error_px,ppm)):
        return None
    if value<0 or error_px<0 or ppm<=0:
        return None
    delta=2*error_px/ppm
    return dict(lower=max(0.,value-delta),upper=value+delta,
                error_mm=delta,basis="empirical_two_endpoint_registration_error")


def annotate_finding(finding,error_px,ppm):
    m=finding.get("measurements",{})
    bounds={k:interval(v,error_px,ppm) for k,v in m.items()
            if k in ("length_mm","depth_mm","radius_mm","roughness_rms_mm","notch_mm")}
    bounds={k:v for k,v in bounds.items() if v is not None}
    finding["measurement_intervals"]=bounds
    category=finding["category"]
    rules={"surface_linear_mark":("length_mm",5.),"surface_relief_line":("length_mm",5.),
           "edge_notch":("depth_mm",.4)}
    rule=rules.get(category)
    if category=="edge_whitening" and m.get("band_fraction",1.)<.2:
        rule=("length_mm",3.)
    if category=="corner_fray" and "notch_mm" in m:
        rule=("notch_mm",.5)
    if rule and rule[0] in bounds and finding["severity"] in ("minor","moderate"):
        b=bounds[rule[0]]
        threshold=rule[1]
        if b["lower"]<threshold<=b["upper"]:
            finding["severity_interval"]=["minor","moderate"]
    return finding
