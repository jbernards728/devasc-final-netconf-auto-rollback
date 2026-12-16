"""
Unit tests for webex_notifier.py (Member 3 - Webex incident logging).
"""

from unittest.mock import MagicMock, patch

import requests

from webex_notifier import (
    WEBEX_MESSAGES_URL,
    log_rollback_incident,
    log_success_event,
    send_webex_message,
)


class TestSendWebexMessage:
    @patch("webex_notifier.requests.post")
    def test_success_payload_and_auth_headers(self, mock_post):
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        result = send_webex_message("Test message", token="bot-token", room_id="room-123")

        assert result is True
        mock_post.assert_called_once_with(
            WEBEX_MESSAGES_URL,
            headers={
                "Authorization": "Bearer bot-token",
                "Content-Type": "application/json",
            },
            json={
                "roomId": "room-123",
                "markdown": "Test message",
            },
            timeout=10,
        )

    @patch("webex_notifier.requests.post")
    def test_http_error_returns_false(self, mock_post):
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("401 Unauthorized")
        mock_post.return_value = mock_response

        result = send_webex_message("Test message", token="bad-token", room_id="room-123")

        assert result is False

    @patch("webex_notifier.requests.post")
    def test_connection_error_returns_false(self, mock_post):
        mock_post.side_effect = requests.ConnectionError("Network unavailable")

        result = send_webex_message("Test message", token="bot-token", room_id="room-123")

        assert result is False


@patch("webex_notifier.send_webex_message")
def test_log_success_event_payload(mock_send):
    mock_send.return_value = True

    result = log_success_event(
        "INC-100",
        ["Configure Loopback100", "Configure Loopback200"],
        "backups/INC-100.xml",
        token="bot-token",
        room_id="room-123",
    )

    assert result is True
    markdown = mock_send.call_args.kwargs
    assert markdown["token"] == "bot-token"
    assert markdown["room_id"] == "room-123"
    message = mock_send.call_args.args[0]
    assert "NETCONF Change Successful" in message
    assert "INC-100" in message
    assert "Configure Loopback100" in message
    assert "backups/INC-100.xml" in message


@patch("webex_notifier.send_webex_message")
def test_log_rollback_incident_payload(mock_send):
    mock_send.return_value = True

    result = log_rollback_incident(
        "INC-FAIL",
        "Configure Loopback200",
        "Invalid IP address",
        True,
        "backups/INC-FAIL.xml",
        token="bot-token",
        room_id="room-123",
    )

    assert result is True
    message = mock_send.call_args.args[0]
    assert "NETCONF Rollback Incident" in message
    assert "INC-FAIL" in message
    assert "Configure Loopback200" in message
    assert "Invalid IP address" in message
    assert "Rollback: Successful" in message
    assert "backups/INC-FAIL.xml" in message
