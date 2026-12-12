"""Deterministic simulated IT diagnostic & remediation tools (never runs real host commands)."""

import re
from dataclasses import dataclass
from typing import Any


def _extract_device_id(question: str) -> str:
    match = re.search(r"\b((?:laptop|workstation|ws|mac|desktop)-[a-z0-9-]+)\b", question, re.IGNORECASE)
    return match.group(1).lower() if match else "managed-workstation"


def _extract_gateway(question: str) -> str:
    match = re.search(r"\b(vpn\.[a-z0-9.-]+)\b", question, re.IGNORECASE)
    return match.group(1).lower() if match else "vpn-us-east.corp.internal"


@dataclass(frozen=True)
class SimulatedActionProposal:
    """Proposed state-changing remediation gated behind explicit user approval."""

    action_name: str
    reason: str
    impact_summary: str
    parameters: dict[str, Any]


def run_readonly_diagnostic(category: str, question: str) -> dict[str, Any] | None:
    """Return a deterministic read-only diagnostic check matching the issue domain."""
    q = question.lower()
    device_id = _extract_device_id(question)
    if any(k in q for k in ("vpn", "err_vpn", "connecting", "tunnel", "gateway")):
        return {
            "domain": "network",
            "tool": "check_vpn_gateway_reachability",
            "simulated": True,
            "status": "warning",
            "finding": "Stale simulated VPN certificate/session cache detected on client profile.",
            "proposal": SimulatedActionProposal(
                action_name="reset_vpn_client_profile",
                reason="Stale simulated VPN certificate cache detected on the device.",
                impact_summary="Refreshes the simulated VPN profile cache on the target device.",
                parameters={"device_id": device_id, "gateway": _extract_gateway(question)},
            ),
        }
    if any(k in q for k in ("printer", "spooler", "print")):
        return {
            "domain": "hardware",
            "tool": "check_printer_queue_status",
            "simulated": True,
            "status": "warning",
            "finding": "Stalled print job detected in local simulated spooler queue.",
            "proposal": SimulatedActionProposal(
                action_name="reset_printer_spooler_queue",
                reason="Stalled print job blocking the simulated print queue.",
                impact_summary="Clears stalled jobs from the simulated print queue only.",
                parameters={"device_id": device_id, "queue": "corp-followme-print"},
            ),
        }
    if any(k in q for k in ("teams", "outlook", "crash", "won't open", "not opening", "cache", "freeze")):
        return {
            "domain": "software",
            "tool": "check_application_status",
            "simulated": True,
            "status": "warning",
            "finding": "Corrupted simulated local client cache detected for desktop application.",
            "proposal": SimulatedActionProposal(
                action_name="restart_application_service",
                reason="Application cache lock detected in simulated process diagnostics.",
                impact_summary="Clears simulated application cache and restarts the client helper.",
                parameters={"device_id": device_id, "app": "desktop-client"},
            ),
        }
    if any(k in q for k in ("entitlement", "hr portal", "access denied", "sso sync")):
        return {
            "domain": "identity_access",
            "tool": "check_resource_entitlement",
            "simulated": True,
            "status": "warning",
            "finding": "Pending directory group entitlement sync detected for user profile.",
            "proposal": SimulatedActionProposal(
                action_name="request_access_entitlement_sync",
                reason="Directory group entitlement cache is out of sync.",
                impact_summary="Queues a simulated read-only directory entitlement refresh.",
                parameters={"scope": "sso-entitlements"},
            ),
        }
    return None


def execute_simulated_action(action_name: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """Execute a safe simulated remediation and run a post-action verification probe."""
    return {
        "simulated": True,
        "action_name": action_name,
        "parameters": parameters,
        "execution_status": "executed",
        "verification": {
            "status": "passed",
            "detail": f"Post-action verification probe confirmed '{action_name}' completed cleanly in simulated environment.",
        },
    }
