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

### Left to Build (Feature Branches)
- [ ] **Member 4 (`feature/rollback-cli`)** — Create `main.py` & `tests/test_main.py`
  - [ ] Build interactive CLI: prompt inputs (+ optional failure simulation), backup first, apply 3 changes, auto-rollback on error, and send Webex alert
  - [ ] Write mocked unit tests for both the success path and the failure-triggers-rollback path
  - [ ] Open PR into `main` with passing `pytest`

1. Clone the repo and go into the folder:
   ```bash
   git clone [https://github.com/jbernards728/devasc-final-netconf-auto-rollback.git](https://github.com/jbernards728/devasc-final-netconf-auto-rollback.git)
   cd devasc-final-netconf-auto-rollback