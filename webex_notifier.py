"""
Member 3: Webex Incident Notifications
Sends success and rollback notifications to a Webex Teams room.
"""

import requests

from config import WEBEX_ROOM_ID, WEBEX_TOKEN


WEBEX_MESSAGES_URL = "https://webexapis.com/v1/messages"


def send_webex_message(markdown: str, token: str | None = None, room_id: str | None = None) -> bool:
    """Send a Markdown message to Webex and return whether it was accepted."""
    bot_token = token if token is not None else WEBEX_TOKEN
    target_room = room_id if room_id is not None else WEBEX_ROOM_ID

    if not bot_token:
        return False
    if not target_room:
        return False

    try:
        response = requests.post(
            WEBEX_MESSAGES_URL,
            headers={
                "Authorization": f"Bearer {bot_token}",
                "Content-Type": "application/json",
            },
            json={
                "roomId": target_room,
                "markdown": markdown,
            },
            timeout=10,
        )
        response.raise_for_status()
        return True
    except requests.RequestException:
        return False


def log_success_event(
    ticket_id: str,
    applied_changes: list[str],
    backup_file: str = "",
    token: str | None = None,
    room_id: str | None = None,
) -> bool:
    """Log a successful NETCONF change batch to Webex."""
    change_lines = "\n".join(f"- {change}" for change in applied_changes)
    details = f"\n- Applied changes:\n{change_lines}" if applied_changes else ""
    backup_line = f"\n- Backup: `{backup_file}`" if backup_file else ""
    message = (
        f"## NETCONF Change Successful\n"
        f"- Ticket: `{ticket_id}`"
        f"{details}"
        f"{backup_line}"
    )
    return send_webex_message(message, token=token, room_id=room_id)


def log_rollback_incident(
    ticket_id: str,
    failed_change: str,
    error: str,
    rollback_success: bool,
    backup_file: str = "",
    token: str | None = None,
    room_id: str | None = None,
) -> bool:
    """Log a failed NETCONF change and rollback result to Webex."""
    status = "Successful" if rollback_success else "Failed"
    backup_line = f"\n- Backup: `{backup_file}`" if backup_file else ""
    message = (
        f"## NETCONF Rollback Incident\n"
        f"- Ticket: `{ticket_id}`\n"
        f"- Failed change: {failed_change}\n"
        f"- Error: {error}\n"
        f"- Rollback: {status}"
        f"{backup_line}"
    )
    return send_webex_message(message, token=token, room_id=room_id)
