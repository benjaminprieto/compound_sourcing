"""02d — Enamine REAL API integration.

chemprice does not currently expose an Enamine setter, so this module
gracefully reports "skipped" when no direct integration is available.
A future implementation can plug a direct REST client here without changing
the calling contract (returns a DataFrame with VENDOR_RESULT_COLUMNS).
"""

from __future__ import annotations

import logging
from typing import Any, Dict

import pandas as pd

from compound_sourcing.m02_vendors._base import (
    VENDOR_RESULT_COLUMNS,
    empty_vendor_results,
    get_api_key,
)

logger = logging.getLogger(__name__)

VENDOR = "enamine"


class EnamineAPI:
    """Enamine REAL vendor lookup (placeholder — direct REST not yet implemented)."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def check_availability(
        self, analogs: pd.DataFrame, campaign_config: Dict[str, Any]
    ) -> pd.DataFrame:
        api_key = get_api_key(self.config)
        if not api_key:
            env_var = self.config.get("api", {}).get("api_key_env", "ENAMINE_API_KEY")
            logger.warning("%s not set; %s availability check skipped", env_var, VENDOR)
            return empty_vendor_results()

        logger.warning(
            "Enamine direct API client not implemented; returning empty results. "
            "Set up chemprice with Enamine support or add a REST client here."
        )
        return empty_vendor_results()
