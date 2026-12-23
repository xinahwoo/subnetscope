"""SubnetScope — subnet health & emission analytics for Bittensor.

Zero-dependency Python. Library use::

    from subnetscope import load_source, analyse, render_markdown
    print(render_markdown(analyse(load_source("data/sample_metagraph.json"))))
"""
from .analysis import analyse, anomalies, concentration, health, weight_copying
from .ingest import BittensorSdkSource, JsonFileSource, load_source, parse_metagraph
from .models import Metagraph, Neuron
from .report import analysis_to_dict, render_json, render_markdown
from .simulate import run_scenario
from .testing_framework import run_mechanism_suite, run_synthetic_suite, synthetic_metagraph

__version__ = "0.1.0"

__all__ = [
    "Metagraph", "Neuron", "analyse", "anomalies", "concentration", "health",
    "weight_copying", "load_source", "parse_metagraph", "JsonFileSource",
    "BittensorSdkSource", "render_markdown", "render_json", "analysis_to_dict",
    "run_scenario", "synthetic_metagraph", "run_mechanism_suite",
    "run_synthetic_suite", "__version__",
]
