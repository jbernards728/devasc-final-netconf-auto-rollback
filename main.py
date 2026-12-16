"""
Member 4: Interactive CLI for NETCONF changes, rollback, and Webex reporting.
"""

import getpass
import sys
from typing import Any

import config
import netconf_manager
from config import build_change_payloads, get_interface_filter
from netconf_manager import apply_change_batch, backup_running_config, rollback_config
from webex_notifier import log_rollback_incident, log_success_event


def _prompt_value(prompt: str, default: str = "") -> str:
    """Prompt for a value, using the supplied default when left blank."""
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def _prompt_secret(prompt: str, default: str = "") -> str:
    """Prompt without echoing the secret; blank input preserves the default."""
    value = getpass.getpass(f"{prompt} (leave blank to keep configured value): ")
    return value or default


def _prompt_yes_no(prompt: str, default: bool = False) -> bool:
    """Prompt for a yes/no choice, repeating until the answer is valid."""
    default_text = "Y/n" if default else "y/N"
    while True:
        answer = input(f"{prompt} [{default_text}]: ").strip().lower()
        if not answer:
            return default
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please answer yes or no.")


def collect_inputs() -> dict[str, Any]:
    """Collect router, change, and Webex settings from the operator."""
    router = dict(config.ROUTER)
    router["device_params"] = dict(config.ROUTER.get("device_params", {}))
    router["host"] = _prompt_value("Router host", str(router["host"]))

    while True:
        port = _prompt_value("NETCONF port", str(router["port"]))
        try:
            router["port"] = int(port)
            break
        except ValueError:
            print("Port must be a number.")

    router["username"] = _prompt_value("Router username", str(router["username"]))
    router["password"] = _prompt_secret("Router password", str(router["password"]))

    webex_token = _prompt_secret("Webex bot token", config.WEBEX_TOKEN)
    webex_room_id = _prompt_value("Webex room ID", config.WEBEX_ROOM_ID)

    ticket_id = _prompt_value("Ticket ID")
    while not ticket_id:
        print("Ticket ID cannot be empty.")
        ticket_id = _prompt_value("Ticket ID")

    description = _prompt_value(
        "GigabitEthernet1 description",
        f"AUTO-CHANGE: {ticket_id}",
    )
    lo100_ip = _prompt_value("Loopback100 IPv4 address", "10.255.100.1")
    lo200_ip = _prompt_value("Loopback200 IPv4 address", "10.255.200.1")
    simulate_failure = _prompt_yes_no("Simulate a failure on the final change?")

    return {
        "router": router,
        "webex_token": webex_token,
        "webex_room_id": webex_room_id,
        "ticket_id": ticket_id,
        "description": description,
        "lo100_ip": lo100_ip,
        "lo200_ip": lo200_ip,
        "simulate_failure": simulate_failure,
    }


def _notify_result(notified: bool) -> None:
    if not notified:
        print("Warning: Webex notification was not delivered.")


def run() -> int:
    """Run the interactive change workflow and return a process exit code."""
    settings = collect_inputs()
    netconf_manager.ROUTER = settings["router"]

    print(f"Backing up router configuration for {settings['ticket_id']}...")
    try:
        backup_data = backup_running_config(
            get_interface_filter(),
            settings["ticket_id"],
        )
    except Exception as exc:
        print(f"Backup failed; no changes were applied: {exc}")
        return 1

    changes = build_change_payloads(
        settings["description"],
        settings["lo100_ip"],
        settings["lo200_ip"],
        simulate_failure=settings["simulate_failure"],
    )

    try:
        result = apply_change_batch(changes)
    except Exception as exc:
        result = {
            "success": False,
            "applied": [],
            "failed_change": "NETCONF change batch",
            "error": str(exc),
        }

    backup_file = backup_data["backup_file"]
    if result["success"]:
        print(f"All {len(result['applied'])} changes applied successfully.")
        _notify_result(
            log_success_event(
                settings["ticket_id"],
                result["applied"],
                backup_file,
                token=settings["webex_token"],
                room_id=settings["webex_room_id"],
            )
        )
        return 0

    print(
        f"Change failed at {result['failed_change']}: {result['error']}\n"
        "Attempting to restore the backed-up configuration..."
    )
    rollback_success = rollback_config(backup_data, result["applied"])
    print("Rollback succeeded." if rollback_success else "Rollback failed.")
    _notify_result(
        log_rollback_incident(
            settings["ticket_id"],
            result["failed_change"],
            result["error"],
            rollback_success,
            backup_file,
            token=settings["webex_token"],
            room_id=settings["webex_room_id"],
        )
    )
    return 1


def main() -> int:
    return run()


if __name__ == "__main__":
    sys.exit(main())
