# NETCONF Auto-Rollback Tool (DEVASC Final Project)

A Python automation script for Cisco CSR1000v that backs up the router's `running-config` via NETCONF before applying interface changes. If any step fails or hits an RPC error, it automatically rolls back the router to its previous state and sends an alert to our Webex Teams space.

## Group 4 Roles & Branches
- **Member 1 (Joaquim Bernardo)** - `main` (`config.py`, `Jenkinsfile`, `pytest.ini`, baseline tests)
- **Member 2** - `feature/netconf-rollback` (`netconf_manager.py` - NETCONF backup, batch edit, and rollback)
- **Member 3** - `feature/webex-incident-logger` (`webex_notifier.py` - Webex Teams success and rollback alerts)
- **Member 4** - `feature/rollback-cli` (`main.py` - CLI prompts and main workflow)

## Project Files
- `config.py` - Router credentials, Webex settings, XML filters, and change payloads
- `netconf_manager.py` - Connects to CSR1000v using `ncclient` to backup, push changes, and rollback
- `webex_notifier.py` - Posts audit and incident messages to Webex Teams via REST API
- `main.py` - Main CLI entry point
- `tests/` - Unit tests using `pytest` and `unittest.mock`

### Completed
- [x] **Member 2 (`feature/netconf-rollback`)** — Implemented `netconf_manager.py` and mocked NETCONF unit tests
- [x] **Member 3 (`feature/webex-incident-logger`)** — Implemented `webex_notifier.py` and mocked Webex unit tests
- [x] **Member 4 (`feature/rollback-cli`)** — Implemented the interactive CLI and mocked success, failure/rollback, and backup-failure tests

### Left to Build (Feature Branches)
- No member implementation work remains. Open and review/merge the Member 4 feature PR as part of whole-team integration.

1. Clone the repo and go into the folder:
   ```bash
   git clone [https://github.com/jbernards728/devasc-final-netconf-auto-rollback.git](https://github.com/jbernards728/devasc-final-netconf-auto-rollback.git)
   cd devasc-final-netconf-auto-rollback