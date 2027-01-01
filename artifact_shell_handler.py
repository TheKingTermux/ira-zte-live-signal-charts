"""Windows Explorer integration is intentionally disabled for .tkt archives.

TKT metadata remains embedded in metadata.json / the encrypted public metadata
header and is consumed by the application's preview, signature verifier, and
restore pipeline. Registering a Windows Property System handler for .tkt
requires a machine-wide HKLM association, which triggers UAC and cannot be
reliably installed by a standard user. We therefore do not prompt for elevation
or claim that Explorer's Details tab is supported for .tkt files.
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger("artifact_metadata.shell_handler")


def register_tkt_property_handler() -> dict:
    """Return an explicit no-op status; never request UAC or modify the registry."""
    result = {
        "attempted": False,
        "registered": False,
        "reason": "disabled_internal_metadata_only",
        "registration_scope": "none",
        "elevation_attempted": False,
        "explorer_details_supported": False,
        "metadata_storage": "embedded",
    }
    if os.name != "nt":
        result["reason"] = "not_windows"
    log.info(
        "TKT Explorer property handler disabled; embedded metadata and Ed25519 "
        "verification remain available (reason=%s).",
        result["reason"],
    )
    return result
