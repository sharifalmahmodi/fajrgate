"""FajrGate - dawn low-visibility cause triage (dust vs fog vs rain)."""
from .features import CAUSES, FEATURES
from .model import load_model, predict_causes
from .triage import COSTS, mafraq_decide

__version__ = "0.1.0"
__all__ = ["CAUSES", "FEATURES", "COSTS", "load_model", "predict_causes", "mafraq_decide", "__version__"]
