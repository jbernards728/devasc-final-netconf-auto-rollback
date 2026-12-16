"""Unit tests for Member 4's CLI orchestration."""

import main
import pytest


def _mock_prompts(monkeypatch, *, simulate_failure=False):
    answers = iter(
        [
            "",  # Router host
            "",  # NETCONF port
            "",  # Router username
            "",  # Webex room ID
            "INC-TEST",  # Ticket ID
            "CLI integration test",  # Interface description
            "10.255.100.10",  # Loopback100 IP
            "10.255.200.10",  # Loopback200 IP
            "yes" if simulate_failure else "no",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    secrets = iter(["", ""])
    monkeypatch.setattr(main.getpass, "getpass", lambda _prompt: next(secrets))


def test_run_success_applies_changes_and_sends_success_notification(monkeypatch):
    _mock_prompts(monkeypatch)
    backup = {"backup_file": "backups/INC-TEST.xml", "restore_xml": "<config />"}
    monkeypatch.setattr(main, "backup_running_config", lambda *_args: backup)
    applied_changes = [
        "Update GigabitEthernet1 description",
        "Configure Loopback100",
        "Configure Loopback200",
    ]
    apply = {"success": True, "applied": applied_changes, "failed_change": None, "error": None}
    monkeypatch.setattr(main, "apply_change_batch", lambda _changes: apply)
    notification_calls = []
    monkeypatch.setattr(
        main,
        "log_success_event",
        lambda *args, **kwargs: notification_calls.append((args, kwargs)) or True,
    )
    rollback_calls = []
    monkeypatch.setattr(
        main,
        "rollback_config",
        lambda *_args: rollback_calls.append(True),
    )

    assert main.run() == 0
    assert notification_calls[0][0] == (
        "INC-TEST",
        applied_changes,
        backup["backup_file"],
    )
    assert rollback_calls == []


def test_run_failure_rolls_back_applied_changes_and_reports_incident(monkeypatch):
    _mock_prompts(monkeypatch, simulate_failure=True)
    backup = {"backup_file": "backups/INC-TEST.xml", "restore_xml": "<config />"}
    monkeypatch.setattr(main, "backup_running_config", lambda *_args: backup)
    applied_changes = ["Update GigabitEthernet1 description", "Configure Loopback100"]
    failure = {
        "success": False,
        "applied": applied_changes,
        "failed_change": "Configure Loopback200",
        "error": "Invalid IP address",
    }
    def apply_with_simulated_failure(changes):
        assert "999.999.999.999" in changes[-1]["xml"]
        return failure

    monkeypatch.setattr(main, "apply_change_batch", apply_with_simulated_failure)
    rollback_calls = []
    monkeypatch.setattr(
        main,
        "rollback_config",
        lambda backup_data, applied: rollback_calls.append((backup_data, applied)) or True,
    )
    notification_calls = []
    monkeypatch.setattr(
        main,
        "log_rollback_incident",
        lambda *args, **kwargs: notification_calls.append((args, kwargs)) or True,
    )

    assert main.run() == 1
    assert rollback_calls == [(backup, applied_changes)]
    assert notification_calls[0][0] == (
        "INC-TEST",
        "Configure Loopback200",
        "Invalid IP address",
        True,
        backup["backup_file"],
    )


def test_run_backup_failure_does_not_apply_or_rollback(monkeypatch):
    _mock_prompts(monkeypatch)
    monkeypatch.setattr(
        main,
        "backup_running_config",
        lambda *_args: (_ for _ in ()).throw(ConnectionError("Router unavailable")),
    )
    monkeypatch.setattr(
        main,
        "apply_change_batch",
        lambda *_args: pytest.fail("Changes must not run if the backup fails"),
    )
    monkeypatch.setattr(
        main,
        "rollback_config",
        lambda *_args: pytest.fail("Rollback cannot run without a backup"),
    )

    assert main.run() == 1
