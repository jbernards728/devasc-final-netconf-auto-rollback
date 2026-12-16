"""
Unit tests for netconf_manager.py (Member 2 — NETCONF Backup & Rollback Engine).
All tests use unittest.mock.patch to avoid live SSH connections.
"""

import os
import xml.etree.ElementTree as ET
from unittest.mock import MagicMock, patch

import pytest

from config import build_change_payloads, build_delete_loopback_payload, get_interface_filter
from netconf_manager import (
    apply_change_batch,
    backup_running_config,
    format_xml,
    rollback_config,
)


# Sample RPC reply XML for testing backup_running_config
SAMPLE_RPC_REPLY = """<?xml version="1.0" encoding="UTF-8"?>
<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="1">
  <data>
    <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
      <interface>
        <name>GigabitEthernet1</name>
        <description>Management Interface</description>
        <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:ethernetCsmacd</type>
        <enabled>true</enabled>
      </interface>
    </interfaces>
  </data>
</rpc-reply>"""


class TestFormatXml:
    """Tests for format_xml() function."""

    def test_format_xml_pretty_prints(self):
        """Verifies indentation and removal of empty lines."""
        raw = "<config><interfaces><interface><name>GigabitEthernet1</name></interface></interfaces></config>"
        result = format_xml(raw)

        # Should have proper indentation
        assert "  <config>" in result or "<config>" in result
        assert "    <interfaces>" in result or "  <interfaces>" in result
        # Should not have blank lines
        lines = result.splitlines()
        assert all(line.strip() for line in lines), "No blank/whitespace-only lines allowed"
        # Should be valid XML
        ET.fromstring(result)


class TestBackupRunningConfig:
    """Tests for backup_running_config() function."""

    @patch("netconf_manager.manager.connect")
    def test_backup_running_config_saves_file_and_parses_interfaces(
        self, mock_connect, tmp_path
    ):
        """
        Uses tmp_path (monkeypatching BACKUP_DIR), mocks ncclient.manager.connect
        returning a sample <rpc-reply> with GigabitEthernet1, verifies the backup
        file is written, checks all 5 return dictionary keys, and ensures
        restore_xml preserves the ietf-interfaces namespace without ns0:.
        """
        # Setup mock connection
        mock_conn = MagicMock()
        mock_reply = MagicMock()
        mock_reply.xml = SAMPLE_RPC_REPLY
        mock_conn.get_config.return_value = mock_reply
        mock_connect.return_value.__enter__.return_value = mock_conn

        # Monkeypatch BACKUP_DIR to tmp_path
        import netconf_manager
        original_backup_dir = netconf_manager.BACKUP_DIR
        netconf_manager.BACKUP_DIR = str(tmp_path)

        try:
            xml_filter = get_interface_filter()
            result = backup_running_config(xml_filter, "INC-100")

            # Verify all 5 return keys exist
            assert set(result.keys()) == {
                "raw_xml",
                "pretty_xml",
                "backup_file",
                "restore_xml",
                "existing_interfaces",
            }

            # Verify backup file was created
            assert os.path.exists(result["backup_file"])
            with open(result["backup_file"], "r") as f:
                content = f.read()
            assert "GigabitEthernet1" in content

            # Verify existing_interfaces parsed correctly
            assert result["existing_interfaces"] == ["GigabitEthernet1"]

            # Verify restore_xml has correct namespace without ns0: and preserves ianaift
            assert 'xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"' in result["restore_xml"]
            assert 'xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces"' in result["restore_xml"]
            assert 'xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type"' in result["restore_xml"]
            assert "ns0:" not in result["restore_xml"]
            assert "GigabitEthernet1" in result["restore_xml"]

            # Verify pretty_xml is formatted (no blank lines)
            assert all(line.strip() for line in result["pretty_xml"].splitlines())

        finally:
            netconf_manager.BACKUP_DIR = original_backup_dir


class TestApplyChangeBatch:
    """Tests for apply_change_batch() function."""

    @patch("netconf_manager.manager.connect")
    def test_apply_change_batch_all_success(self, mock_connect):
        """
        Mocks edit_config succeeding for all 3 payloads from build_change_payloads()
        and verifies success=True, len(applied) == 3, and failed_change is None.
        """
        mock_conn = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn

        changes = build_change_payloads("Ticket INC-100")
        result = apply_change_batch(changes)

        assert result["success"] is True
        assert len(result["applied"]) == 3
        assert result["failed_change"] is None
        assert result["error"] is None
        assert mock_conn.edit_config.call_count == 3

        # Verify applied change names match
        expected_names = [c["name"] for c in changes]
        assert result["applied"] == expected_names

    @patch("netconf_manager.manager.connect")
    def test_apply_change_batch_stops_on_rpc_error(self, mock_connect):
        """
        Mocks edit_config succeeding on Changes 1 & 2 and raising an error on
        Change 3, verifying success=False, applied has the first 2 changes,
        failed_change equals Change 3's name, and error is populated.
        """
        mock_conn = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn

        # First two succeed, third raises an exception (code catches both RPCError and Exception)
        mock_conn.edit_config.side_effect = [None, None, Exception("Invalid IP address")]

        changes = build_change_payloads("Ticket INC-FAIL", simulate_failure=True)
        result = apply_change_batch(changes)

        assert result["success"] is False
        assert len(result["applied"]) == 2
        assert result["failed_change"] == changes[2]["name"]
        assert "Invalid IP address" in result["error"]
        assert mock_conn.edit_config.call_count == 3


class TestRollbackConfig:
    """Tests for rollback_config() function."""

    @patch("netconf_manager.manager.connect")
    def test_rollback_config_restores_and_deletes_new_loopbacks(self, mock_connect):
        """
        Verifies edit_config is called once with restore_xml and once with
        nc:operation="delete" for Loopback100 (while skipping Loopback200 if
        Change 3 failed before creating it).
        """
        mock_conn = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn

        # Backup data simulating only GigabitEthernet1 existed originally
        backup_data = {
            "restore_xml": """<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
    <interface>
      <name>GigabitEthernet1</name>
    </interface>
  </interfaces>
</config>""",
            "existing_interfaces": ["GigabitEthernet1"],
        }

        # Only Changes 1 & 2 applied (Change 3 failed)
        applied_changes = [
            "Update GigabitEthernet1 description",
            "Configure Loopback100 (10.255.100.1/32)",
        ]

        result = rollback_config(backup_data, applied_changes)

        assert result is True
        # Should be called twice: once for restore, once for Loopback100 delete
        assert mock_conn.edit_config.call_count == 2

        # First call: restore_xml
        first_call_config = mock_conn.edit_config.call_args_list[0][1]["config"]
        assert "GigabitEthernet1" in first_call_config
        assert 'xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"' in first_call_config

        # Second call: delete Loopback100
        second_call_config = mock_conn.edit_config.call_args_list[1][1]["config"]
        assert "Loopback100" in second_call_config
        assert 'nc:operation="delete"' in second_call_config

        # Loopback200 should NOT be deleted (not in applied_changes)
        all_configs = [call[1]["config"] for call in mock_conn.edit_config.call_args_list]
        loopback200_deleted = any("Loopback200" in cfg for cfg in all_configs)
        assert not loopback200_deleted, "Loopback200 should not be deleted when Change 3 failed"

    @patch("netconf_manager.manager.connect")
    def test_rollback_config_returns_false_on_error(self, mock_connect):
        """
        Mocks edit_config raising an exception during rollback and asserts
        rollback_config() returns False.
        """
        mock_conn = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.edit_config.side_effect = Exception("Connection lost")

        backup_data = {
            "restore_xml": "<config></config>",
            "existing_interfaces": [],
        }
        applied_changes = ["Update GigabitEthernet1 description"]

        result = rollback_config(backup_data, applied_changes)

        assert result is False