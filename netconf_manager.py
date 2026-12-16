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
from ncclient.operations.errors import TimeoutExpiredError
from ncclient.transport.errors import (
    AuthenticationError,
    SessionCloseError,
    SSHError,
    TransportError,
)

from config import ROUTER, BACKUP_DIR, build_delete_loopback_payload

# All transport/session exceptions that mean "could not reach the device"
_TRANSPORT_ERRORS = (
    TimeoutExpiredError,
    TransportError,
    SessionCloseError,
    SSHError,
    AuthenticationError,
)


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

    Raises:
        TimeoutExpiredError  – router did not reply within the session timeout.
        AuthenticationError  – wrong credentials.
        SSHError / TransportError / SessionCloseError – low-level SSH or
            framing failure.
        RPCError             – device rejected the <get-config> RPC.
    """
    try:
        conn_ctx = manager.connect(**ROUTER)
    except AuthenticationError as exc:
        raise AuthenticationError(
            f"Authentication failed for {ROUTER['host']}:{ROUTER['port']} "
            f"(user: {ROUTER['username']}). Check credentials."
        ) from exc
    except TimeoutExpiredError as exc:
        raise TimeoutExpiredError(
            f"Connection to {ROUTER['host']}:{ROUTER['port']} timed out. "
            "Verify the router is reachable and NETCONF is enabled."
        ) from exc
    except _TRANSPORT_ERRORS as exc:
        raise type(exc)(
            f"Transport error while connecting to "
            f"{ROUTER['host']}:{ROUTER['port']}: {exc}"
        ) from exc

    with conn_ctx as conn:
        try:
            reply = conn.get_config(source="running", filter=xml_filter)
        except TimeoutExpiredError as exc:
            raise TimeoutExpiredError(
                f"<get-config> RPC timed out on {ROUTER['host']}. "
                "The router connected but did not return a reply."
            ) from exc
        except RPCError:
            raise
        except _TRANSPORT_ERRORS as exc:
            raise type(exc)(
                f"Session dropped during <get-config> on {ROUTER['host']}: {exc}"
            ) from exc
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

    # Build restore_xml using minidom so text-value YANG namespaces
    # (such as xmlns:ianaift on <type>) and child namespaces (ietf-ip)
    # are preserved verbatim instead of being stripped by ElementTree.
    dom = xml.dom.minidom.parseString(raw_xml)
    interfaces_nodes = [
        node
        for node in dom.getElementsByTagName("interfaces")
        if node.getAttribute("xmlns") == "urn:ietf:params:xml:ns:yang:ietf-interfaces"
        or node.namespaceURI == "urn:ietf:params:xml:ns:yang:ietf-interfaces"
    ]
    if interfaces_nodes:
        restore_inner = interfaces_nodes[0].toxml()
        restore_xml = (
            '<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"\n'
            '        xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">\n'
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
    failure details. Distinguishes transport failures from RPC rejections.
    """
    applied: list[str] = []

    try:
        conn_ctx = manager.connect(**ROUTER)
    except AuthenticationError as exc:
        return {
            "success": False,
            "applied": applied,
            "failed_change": None,
            "error": (
                f"Authentication failed for {ROUTER['host']} "
                f"(user: {ROUTER['username']}): {exc}"
            ),
        }
    except TimeoutExpiredError as exc:
        return {
            "success": False,
            "applied": applied,
            "failed_change": None,
            "error": (
                f"Connection to {ROUTER['host']}:{ROUTER['port']} timed out "
                f"before any change was applied: {exc}"
            ),
        }
    except _TRANSPORT_ERRORS as exc:
        return {
            "success": False,
            "applied": applied,
            "failed_change": None,
            "error": f"Transport error connecting to {ROUTER['host']}: {exc}",
        }

    with conn_ctx as conn:
        for change in changes:
            try:
                conn.edit_config(target="running", config=change["xml"])
                applied.append(change["name"])
            except TimeoutExpiredError as exc:
                return {
                    "success": False,
                    "applied": applied,
                    "failed_change": change["name"],
                    "error": (
                        f"RPC timed out on '{change['name']}' — "
                        f"router did not reply: {exc}"
                    ),
                }
            except RPCError as exc:
                return {
                    "success": False,
                    "applied": applied,
                    "failed_change": change["name"],
                    "error": str(exc),
                }
            except _TRANSPORT_ERRORS as exc:
                return {
                    "success": False,
                    "applied": applied,
                    "failed_change": change["name"],
                    "error": (
                        f"Session dropped during '{change['name']}': {exc}"
                    ),
                }
            except Exception as exc:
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
        conn_ctx = manager.connect(**ROUTER)
    except TimeoutExpiredError as exc:
        print(f"[!] Rollback aborted — connection timed out: {exc}")
        return False
    except _TRANSPORT_ERRORS as exc:
        print(f"[!] Rollback aborted — could not connect to router: {exc}")
        return False

    try:
        with conn_ctx as conn:
            restore_xml = backup_data.get("restore_xml", "")
            if restore_xml:
                try:
                    conn.edit_config(target="running", config=restore_xml)
                except TimeoutExpiredError as exc:
                    print(f"[!] Rollback timed out while restoring interfaces: {exc}")
                    return False
                except _TRANSPORT_ERRORS as exc:
                    print(f"[!] Session dropped during rollback restore: {exc}")
                    return False

            existing_interfaces = backup_data.get("existing_interfaces", [])
            for loopback in ("Loopback100", "Loopback200"):
                if loopback not in existing_interfaces:
                    created = any(loopback in change for change in applied_changes)
                    if created:
                        delete_xml = build_delete_loopback_payload(loopback)
                        try:
                            conn.edit_config(target="running", config=delete_xml)
                        except TimeoutExpiredError as exc:
                            print(
                                f"[!] Rollback timed out while deleting "
                                f"{loopback}: {exc}"
                            )
                            return False
                        except _TRANSPORT_ERRORS as exc:
                            print(
                                f"[!] Session dropped while deleting "
                                f"{loopback}: {exc}"
                            )
                            return False

        return True
    except Exception as exc:
        print(f"[!] Unexpected error during rollback: {exc}")
        return False