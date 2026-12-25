"""h5-ship-preflight: Multi-portal HTML5 build & promo media preflight validator."""

__version__ = "0.1.0"

from .build_checker import check_build
from .media_checker import check_media
from .models import CheckReport, Finding, Severity

__all__ = [
    "__version__",
    "CheckReport",
    "Finding",
    "Severity",
    "check_build",
    "check_media",
]
