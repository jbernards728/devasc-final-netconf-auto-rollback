"""
Unit tests for main.py (Member 4 - CLI & Rollback Workflow Orchestrator).
Tests the execute_change_request() function for both success and failure/rollback paths.
"""

from unittest.mock import MagicMock, patch

import pytest

from main import execute_change_request


class TestExecuteChangeRequest:
    """Tests for execute_change_request() orchestration function."""

    @patch("main.backup_running_config")
    @patch("main.apply_change_batch")
    @patch("main.log_success_event")
    def test_execute_change_request_success_path(
        self, mock_log_success, mock_apply_batch, mock_backup
    ):
        """
        Tests the happy path:
        - backup_running_config succeeds
        - apply_change_batch succeeds (all 3 changes)
        - log_success_event is called with correct args
        - Returns success=True with proper summary dict
        """
        # Setup mocks
        mock_backup.return_value = {
            "backup_file": "backups/INC-100_20240101_120000.xml",
            "restore_xml": "<config>...</config>",
            "existing_interfaces": ["GigabitEthernet1"],
        }
        mock_apply_batch.return_value = {
            "success": True,
            "applied": [
                "Update GigabitEthernet1 description",
                "Configure Loopback100 (10.255.100.1/32)",
                "Configure Loopback200 (10.255.200.1/32)",
            ],
            "failed_change": None,
            "error": None,
        }
        mock_log_success.return_value = True

        # Execute
        result = execute_change_request(
            ticket_id="INC-100",
            gi1_desc="Test description",
            lo100_ip="10.255.100.1",
            lo200_ip="10.255.200.1",
            simulate_failure=False,
            webex_token="test-token",
            webex_room_id="test-room",
        )

        # Verify backup called
        mock_backup.assert_called_once()

        # Verify apply_change_batch called with 3 changes
        mock_apply_batch.assert_called_once()
        changes_arg = mock_apply_batch.call_args[0][0]
        assert len(changes_arg) == 3

        # Verify log_success_event called with correct params
        mock_log_success.assert_called_once_with(
            ticket_id="INC-100",
            applied_changes=[
                "Update GigabitEthernet1 description",
                "Configure Loopback100 (10.255.100.1/32)",
                "Configure Loopback200 (10.255.200.1/32)",
            ],
            backup_file="backups/INC-100_20240101_120000.xml",
            token="test-token",
            room_id="test-room",
        )

        # Verify result structure
        assert result["success"] is True
        assert result["ticket_id"] == "INC-100"
        assert result["backup_file"] == "backups/INC-100_20240101_120000.xml"
        assert len(result["applied"]) == 3
        assert result["failed_change"] is None
        assert result["error"] is None
        assert result["rollback_ok"] is None

    @patch("main.backup_running_config")
    @patch("main.apply_change_batch")
    @patch("main.rollback_config")
    @patch("main.log_rollback_incident")
    def test_execute_change_request_failure_triggers_rollback(
        self, mock_log_rollback, mock_rollback, mock_apply_batch, mock_backup
    ):
        """
        Tests the failure path:
        - backup_running_config succeeds
        - apply_change_batch fails on Change 3 (simulated invalid IP)
        - rollback_config is called with backup_data and applied changes
        - log_rollback_incident is called with correct args
        - Returns success=False with rollback_ok status
        """
        # Setup mocks
        mock_backup.return_value = {
            "backup_file": "backups/INC-FAIL_20240101_120000.xml",
            "restore_xml": "<config>...</config>",
            "existing_interfaces": ["GigabitEthernet1"],
        }
        mock_apply_batch.return_value = {
            "success": False,
            "applied": [
                "Update GigabitEthernet1 description",
                "Configure Loopback100 (10.255.100.1/32)",
            ],
            "failed_change": "Configure Loopback200 (999.999.999.999/32)",
            "error": "Invalid IP address: 999.999.999.999",
        }
        mock_rollback.return_value = True
        mock_log_rollback.return_value = True

        # Execute
        result = execute_change_request(
            ticket_id="INC-FAIL",
            gi1_desc="Test description",
            lo100_ip="10.255.100.1",
            lo200_ip="10.255.200.1",
            simulate_failure=True,
            webex_token="test-token",
            webex_room_id="test-room",
        )

        # Verify backup called
        mock_backup.assert_called_once()

        # Verify apply_change_batch called
        mock_apply_batch.assert_called_once()

        # Verify rollback_config called with backup_data and applied changes
        mock_rollback.assert_called_once()
        rollback_args = mock_rollback.call_args
        assert rollback_args[0][0] == mock_backup.return_value  # backup_data
        assert rollback_args[0][1] == [
            "Update GigabitEthernet1 description",
            "Configure Loopback100 (10.255.100.1/32)",
        ]  # applied_changes

        # Verify log_rollback_incident called with correct params
        mock_log_rollback.assert_called_once_with(
            ticket_id="INC-FAIL",
            failed_change="Configure Loopback200 (999.999.999.999/32)",
            error="Invalid IP address: 999.999.999.999",
            rollback_success=True,
            backup_file="backups/INC-FAIL_20240101_120000.xml",
            token="test-token",
            room_id="test-room",
        )

        # Verify result structure
        assert result["success"] is False
        assert result["ticket_id"] == "INC-FAIL"
        assert result["backup_file"] == "backups/INC-FAIL_20240101_120000.xml"
        assert len(result["applied"]) == 2
        assert result["failed_change"] == "Configure Loopback200 (999.999.999.999/32)"
        assert result["error"] == "Invalid IP address: 999.999.999.999"
        assert result["rollback_ok"] is True

    @patch("main.backup_running_config")
    @patch("main.apply_change_batch")
    @patch("main.rollback_config")
    @patch("main.log_rollback_incident")
    def test_execute_change_request_rollback_fails(
        self, mock_log_rollback, mock_rollback, mock_apply_batch, mock_backup
    ):
        """
        Tests the failure path where rollback itself fails:
        - rollback_config returns False
        - log_rollback_incident called with rollback_success=False
        - Returns rollback_ok=False
        """
        mock_backup.return_value = {
            "backup_file": "backups/INC-FAIL2_20240101_120000.xml",
            "restore_xml": "<config>...</config>",
            "existing_interfaces": ["GigabitEthernet1"],
        }
        mock_apply_batch.return_value = {
            "success": False,
            "applied": ["Update GigabitEthernet1 description"],
            "failed_change": "Configure Loopback100 (10.255.100.1/32)",
            "error": "Connection lost",
        }
        mock_rollback.return_value = False
        mock_log_rollback.return_value = True

        result = execute_change_request(
            ticket_id="INC-FAIL2",
            gi1_desc="Test",
            lo100_ip="10.255.100.1",
            lo200_ip="10.255.200.1",
            simulate_failure=False,
            webex_token="test-token",
            webex_room_id="test-room",
        )

        assert result["success"] is False
        assert result["rollback_ok"] is False
        mock_log_rollback.assert_called_once()
        # Verify rollback_success=False was passed
        assert mock_log_rollback.call_args.kwargs["rollback_success"] is False

    @patch("main.backup_running_config")
    def test_execute_change_request_backup_failure_aborts_early(
        self, mock_backup
    ):
        """
        Tests that backup failure aborts immediately:
        - backup_running_config raises exception
        - apply_change_batch is NEVER called
        - Returns success=False with error from backup
        """
        mock_backup.side_effect = Exception("Authentication failed")

        result = execute_change_request(
            ticket_id="INC-BACKUP-FAIL",
            gi1_desc="Test",
            lo100_ip="10.255.100.1",
            lo200_ip="10.255.200.1",
            simulate_failure=False,
            webex_token="test-token",
            webex_room_id="test-room",
        )

        assert result["success"] is False
        assert result["backup_file"] is None
        assert result["applied"] == []
        assert result["failed_change"] is None
        assert "Authentication failed" in result["error"]
        assert result["rollback_ok"] is None
        # apply_change_batch should not be called when backup fails
        # (we don't mock it, so if it were called the test would error)