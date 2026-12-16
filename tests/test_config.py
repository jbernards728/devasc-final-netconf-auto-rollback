"""Unit tests for config.py (Project Lead baseline)."""

import xml.etree.ElementTree as ET
import pytest
from config import (
    ROUTER,
    get_interface_filter,
    build_change_payloads,
    build_delete_loopback_payload,
)


def test_router_config_structure():
    assert ROUTER["port"] == 830
    assert ROUTER["device_params"] == {"name": "iosxe"}
    assert "host" in ROUTER and "username" in ROUTER and "password" in ROUTER


def test_interface_filter_is_valid_xml():
    xml_str = get_interface_filter()
    root = ET.fromstring(xml_str)
    assert root.tag.endswith("filter")
    assert "GigabitEthernet1" in xml_str
    assert "Loopback100" in xml_str
    assert "Loopback200" in xml_str


def test_build_change_payloads_normal():
    changes = build_change_payloads("Ticket INC-100", "10.255.100.1", "10.255.200.1")
    assert len(changes) == 3
    for change in changes:
        assert "name" in change and "interface" in change and "xml" in change
        ET.fromstring(change["xml"])  # Raises ParseError if malformed
    assert "Ticket INC-100" in changes[0]["xml"]
    assert "10.255.100.1" in changes[1]["xml"]
    assert "10.255.200.1" in changes[2]["xml"]


def test_build_change_payloads_simulate_failure():
    changes = build_change_payloads("Ticket INC-FAIL", simulate_failure=True)
    assert len(changes) == 3
    assert "999.999.999.999" in changes[2]["xml"]


def test_build_delete_loopback_payload_valid():
    payload = build_delete_loopback_payload("Loopback100")
    ET.fromstring(payload)
    assert "Loopback100" in payload
    assert 'nc:operation="delete"' in payload


def test_build_delete_loopback_payload_blocks_physical_interface():
    with pytest.raises(ValueError):
        build_delete_loopback_payload("GigabitEthernet1")