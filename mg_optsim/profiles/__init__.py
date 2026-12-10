"""Time-series profile modules."""

from mg_optsim.profiles.aggregator import AggregatedBlock, AggregatedProblemData, build_aggregated_blocks
from mg_optsim.profiles.aidc_load import compute_dynamic_pue, synthesize_aidc_profiles
from mg_optsim.profiles.loader import MONTH_DAYS, load_or_synthesize_timeseries
from mg_optsim.profiles.outage import generate_outage_masks

__all__ = [
    "MONTH_DAYS",
    "generate_outage_masks",
    "compute_dynamic_pue",
    "synthesize_aidc_profiles",
    "load_or_synthesize_timeseries",
    "AggregatedBlock",
    "AggregatedProblemData",
    "build_aggregated_blocks",
]
