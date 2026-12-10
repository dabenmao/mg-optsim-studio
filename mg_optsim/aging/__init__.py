"""Battery aging modules."""

from mg_optsim.aging.degradation import evaluate_multi_year_degradation
from mg_optsim.aging.rainflow import extract_turning_points, rainflow_count

__all__ = ["extract_turning_points", "rainflow_count", "evaluate_multi_year_degradation"]
