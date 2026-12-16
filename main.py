"""
Member 4: CLI & Rollback Workflow Orchestrator
Handles interactive prompts, input validation, pre-change backup gating,
batch execution, automated rollback branching, and isolated Webex alerting.
"""

import getpass
import sys

import config
from config import ROUTER, get_interface_filter, build_change_payloads
from netconf_manager import backup_running_config, apply_change_batch, rollback_config
from webex_notifier import log_success_event, log_rollback_incident


# ---------------------------------------------------------------------------
# CLI helper prompts
# ---------------------------------------------------------------------------

def _prompt_value(prompt: str, default: str = "") -> str:
    """Prompt for a value, using the supplied default when left blank."""
    suffix = f" [{default}]" if default else ""
    value = input(f"[?] {prompt}{suffix}: ").strip()
    return value or default


def _prompt_secret(prompt: str, default: str = "") -> str:
    """Prompt without echoing; blank input preserves the default."""
    display_default = "***" if default else "none"
    value = getpass.getpass(f"[?] {prompt} (default: {display_default}): ").strip()
    return value or default


def _prompt_yes_no(prompt: str, default: bool = False) -> bool:
    """Prompt for a yes/no choice, repeating until the answer is valid."""
    default_text = "Y/n" if default else "y/N"
    while True:
        answer = input(f"[?] {prompt} [{default_text}]: ").strip().lower()
        if not answer:
            return default
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("    Please answer yes or no.")


# ---------------------------------------------------------------------------
# Testable core orchestration function
# ---------------------------------------------------------------------------

def execute_change_request(
    ticket_id: str,
    gi1_desc: str,
    lo100_ip: str,
    lo200_ip: str,
    simulate_failure: bool = False,
    webex_token: str = "",
    webex_room_id: str = "",
) -> dict:
    """
    Orchestrate one complete change request:
      1. Pre-change backup (abort immediately on failure)
      2. Apply 3-change batch
      3. On success  → Webex audit log
         On failure  → auto-rollback then Webex incident report
    Returns a summary dict with keys: success, ticket_id, backup_file,
    applied, failed_change, error, rollback_ok.

    webex_token / webex_room_id override the values from config.py when
    supplied; pass empty strings to fall back to the configured defaults.
    """

    # Resolve Webex credentials (runtime overrides take priority)
    wx_token  = webex_token  or config.WEBEX_TOKEN
    wx_room   = webex_room_id or config.WEBEX_ROOM_ID

    # --- 1. Pre-change backup ------------------------------------------------
    print(f"\n[~] Backing up running config for ticket {ticket_id!r} ...")
    try:
        backup_data = backup_running_config(get_interface_filter(), ticket_id)
    except Exception as exc:
        print(f"[!] Backup failed — aborting before any change is applied.\n    {exc}")
        return {
            "success": False,
            "ticket_id": ticket_id,
            "backup_file": None,
            "applied": [],
            "failed_change": None,
            "error": str(exc),
            "rollback_ok": None,
        }

    print(f"[+] Backup saved → {backup_data['backup_file']}")

    # --- 2. Apply batch -------------------------------------------------------
    print("[~] Applying configuration changes ...")
    changes = build_change_payloads(gi1_desc, lo100_ip, lo200_ip,
                                    simulate_failure=simulate_failure)
    batch_result = apply_change_batch(changes)

    # --- 3. Branch on result --------------------------------------------------
    if batch_result["success"]:
        print(f"[+] All {len(batch_result['applied'])} changes applied successfully.")
        for name in batch_result["applied"]:
            print(f"    ✓ {name}")

        # --- 3a. Success path: log to Webex ---
        log_success_event(
            ticket_id=ticket_id,
            applied_changes=batch_result["applied"],
            backup_file=backup_data["backup_file"],
            token=wx_token,
            room_id=wx_room,
        )

        return {
            "success": True,
            "ticket_id": ticket_id,
            "backup_file": backup_data["backup_file"],
            "applied": batch_result["applied"],
            "failed_change": None,
            "error": None,
            "rollback_ok": None,
        }

    else:
        print(f"[!] Change failed: {batch_result['failed_change']}")
        print(f"    Error: {batch_result['error']}")
        print(f"    Changes applied before failure: {batch_result['applied']}")

        print("[~] Initiating automated rollback ...")
        rollback_ok = rollback_config(backup_data, batch_result["applied"])

        print(f"[~] Rollback {'succeeded' if rollback_ok else 'FAILED'}.")

        # --- 3b. Failure path: log rollback incident to Webex ---
        log_rollback_incident(
            ticket_id=ticket_id,
            failed_change=batch_result["failed_change"],
            error=batch_result["error"],
            rollback_success=rollback_ok,
            backup_file=backup_data["backup_file"],
            token=wx_token,
            room_id=wx_room,
        )

        return {
            "success": False,
            "ticket_id": ticket_id,
            "backup_file": backup_data["backup_file"],
            "applied": batch_result["applied"],
            "failed_change": batch_result["failed_change"],
            "error": batch_result["error"],
            "rollback_ok": rollback_ok,
        }


# ---------------------------------------------------------------------------
# Interactive CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Interactive CLI orchestrator for the Automated Network Change Rollback Tool."""

    print("=" * 50)
    print("  Automated Network Change Rollback Tool")
    print("=" * 50)

    # -------------------------------------------------------------------------
    # Section 1: Router connection
    # -------------------------------------------------------------------------
    print("\n[#] ROUTER CONNECTION")

    router_host = _prompt_value("Router host", ROUTER["host"])
    while not router_host:
        print("[!] Router host is required.")
        router_host = _prompt_value("Router host", ROUTER["host"])

    while True:
        router_port = _prompt_value("NETCONF port", str(ROUTER["port"]))
        try:
            router_port = int(router_port)
            break
        except ValueError:
            print("[!] Port must be a number.")

    router_user = _prompt_value("Username", ROUTER["username"])
    while not router_user:
        print("[!] Username is required.")
        router_user = _prompt_value("Username", ROUTER["username"])

    router_pass = _prompt_secret("Password", ROUTER["password"])
    while not router_pass:
        print("[!] Password is required.")
        router_pass = _prompt_secret("Password", ROUTER["password"])

    # Patch config.ROUTER in-place so netconf_manager picks up the new values
    config.ROUTER["host"]     = router_host
    config.ROUTER["port"]     = router_port
    config.ROUTER["username"] = router_user
    config.ROUTER["password"] = router_pass

    # -------------------------------------------------------------------------
    # Section 2: Webex settings
    # -------------------------------------------------------------------------
    print("\n[#] WEBEX NOTIFICATION")

    webex_token   = _prompt_secret("Webex bot token", config.WEBEX_TOKEN)
    webex_room_id = _prompt_value("Webex room ID",   config.WEBEX_ROOM_ID)

    if not webex_token:
        print("[!] No Webex token supplied — notifications will be skipped.")
    if not webex_room_id:
        print("[!] No Webex room ID supplied — notifications will be skipped.")

    # -------------------------------------------------------------------------
    # Section 3: Change request details
    # -------------------------------------------------------------------------
    print("\n[#] CHANGE REQUEST DETAILS")

    ticket_id = _prompt_value("Change Ticket ID")
    while not ticket_id:
        print("[!] Ticket ID is required.")
        ticket_id = _prompt_value("Change Ticket ID")

    gi1_desc = _prompt_value(
        "GigabitEthernet1 description",
        f"AUTO-CHANGE: ticket {ticket_id}",
    )
    while not gi1_desc:
        print("[!] Description is required.")
        gi1_desc = _prompt_value("GigabitEthernet1 description")

    lo100_ip = _prompt_value("Loopback100 IPv4 address", "10.255.100.1")
    lo200_ip = _prompt_value("Loopback200 IPv4 address", "10.255.200.1")
    simulate_failure = _prompt_yes_no("Simulate failure on Change 3?", default=False)

    # -------------------------------------------------------------------------
    # Confirmation summary
    # -------------------------------------------------------------------------
    print("\n[#] SUMMARY")
    print(f"    Router   : {router_host}:{router_port}  (user: {router_user})")
    print(f"    Ticket   : {ticket_id}")
    print(f"    Webex    : {'configured' if webex_token and webex_room_id else 'NOT configured — notifications will be skipped'}")
    print()
    print(f"    Change 1 — GigabitEthernet1 description → \"{gi1_desc}\"")
    print(f"    Change 2 — Loopback100 IPv4             → {lo100_ip}/32")
    if simulate_failure:
        print(f"    Change 3 — Loopback200 IPv4             → 999.999.999.999/32  ⚠ SIMULATED FAILURE")
    else:
        print(f"    Change 3 — Loopback200 IPv4             → {lo200_ip}/32")

    if not _prompt_yes_no("\nProceed with these changes?", default=False):
        print("[~] Aborted by operator — no changes applied.")
        return

    # -------------------------------------------------------------------------
    # Execute
    # -------------------------------------------------------------------------
    execute_change_request(
        ticket_id=ticket_id,
        gi1_desc=gi1_desc,
        lo100_ip=lo100_ip,
        lo200_ip=lo200_ip,
        simulate_failure=simulate_failure,
        webex_token=webex_token,
        webex_room_id=webex_room_id,
    )


if __name__ == "__main__":
    main()
