"""
Member 2: NETCONF Backup & Rollback Engine
Handles NETCONF operations: backup, batch apply, and automated rollback.
"""

import os
import xml.dom.minidom
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from ncclient import manager
from ncclient.operations import RPCError

from config import ROUTER, BACKUP_DIR, build_delete_loopback_payload


# Register the default namespace for clean serialization
ET.register_namespace("", "urn:ietf:params:xml:ns:yang:ietf-interfaces")


def format_xml(raw_xml: str) -> str:
    """
    Parse raw_xml with xml.dom.minidom and return clean, pretty-printed XML
    without blank whitespace-only lines.
    """
    dom = xml.dom.minidom.parseString(raw_xml)
    pretty = dom.toprettyxml(indent="  ")
    # Remove blank lines (whitespace-only lines)
    lines = [line for line in pretty.splitlines() if line.strip()]
    return "\n".join(lines)


def backup_running_config(xml_filter: str, ticket_id: str) -> dict[str, Any]:
    """
    Connect to router, retrieve running config, save backup file, and return
    structured data including restore_xml and existing_interfaces.
    """
    with manager.connect(**ROUTER) as conn:
        reply = conn.get_config(source="running", filter=xml_filter)
        raw_xml = reply.xml

    pretty_xml = format_xml(raw_xml)

    # Create backup directory
    os.makedirs(BACKUP_DIR, exist_ok=True)

    # Sanitize ticket_id for filename
    safe_ticket_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in ticket_id)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = os.path.join(BACKUP_DIR, f"{safe_ticket_id}_{timestamp}.xml")

    with open(backup_file, "w", encoding="utf-8") as f:
        f.write(pretty_xml)

    # Parse XML to extract existing interfaces
    root = ET.fromstring(raw_xml)
    existing_interfaces: list[str] = []

    # Find interfaces in the reply (namespace-aware)
    ns = {"ietf-int": "urn:ietf:params:xml:ns:yang:ietf-interfaces"}
    for interface in root.findall(".//ietf-int:interface", ns):
        name_elem = interface.find("ietf-int:name", ns)
        if name_elem is not None and name_elem.text:
            existing_interfaces.append(name_elem.text)

    # Build restore_xml: wrap the backed-up interfaces in a config element
    # Find the interfaces element in the reply
    interfaces_elem = root.find(".//ietf-int:interfaces", ns)
    if interfaces_elem is not None:
        # Serialize with clean default namespace
        restore_inner = ET.tostring(interfaces_elem, encoding="unicode")
        restore_xml = (
            '<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">\n'
            f"  {restore_inner}\n"
            "</config>"
        )
    else:
        restore_xml = ""

    return {
        "raw_xml": raw_xml,
        "pretty_xml": pretty_xml,
        "backup_file": backup_file,
        "restore_xml": restore_xml,
        "existing_interfaces": existing_interfaces,
    }


def apply_change_batch(changes: list[dict]) -> dict[str, Any]:
    """
    Apply a batch of changes sequentially. Stop on first error and return
    failure details.
    """
    applied: list[str] = []

    with manager.connect(**ROUTER) as conn:
        for change in changes:
            try:
                conn.edit_config(target="running", config=change["xml"])
                applied.append(change["name"])
            except (RPCError, Exception) as exc:
                return {
                    "success": False,
                    "applied": applied,
                    "failed_change": change["name"],
                    "error": str(exc),
                }

    return {
        "success": True,
        "applied": applied,
        "failed_change": None,
        "error": None,
    }


def rollback_config(backup_data: dict, applied_changes: list[str]) -> bool:
    """
    Rollback to backed-up config and delete any newly created loopbacks.
    Returns True on success, False on any exception.
    """
    try:
        with manager.connect(**ROUTER) as conn:
            # Restore original config if restore_xml exists
            restore_xml = backup_data.get("restore_xml", "")
            if restore_xml:
                conn.edit_config(target="running", config=restore_xml)

            # Check each loopback candidate
            existing_interfaces = backup_data.get("existing_interfaces", [])
            for loopback in ("Loopback100", "Loopback200"):
                # Was this loopback NOT in the original backup?
                if loopback not in existing_interfaces:
                    # Was it created during applied_changes?
                    created = any(loopback in change for change in applied_changes)
                    if created:
                        delete_xml = build_delete_loopback_payload(loopback)
                        conn.edit_config(target="running", config=delete_xml)

        return True
    except Exception:
        return False