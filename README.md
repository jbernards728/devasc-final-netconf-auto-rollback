# Automated Network Change Rollback Tool

A Python NETCONF/YANG automation tool for Cisco CSR1000v that backs up the device's `running-config` before applying three proposed interface changes. If any change fails or triggers an RPC/connection error, the tool automatically rolls the router back to its original backed-up state and logs an incident report in Webex Teams.

## Project Status & Remaining Tasks

### Completed (Project Lead — Member 1)
- [x] Repository initialized on `main` with `.gitignore` and pinned `requirements.txt` (`paramiko>=4,<5`)
- [x] `config.py` implemented (router connection dict, Webex config, XML filter, 3 sequential change payloads, failure simulation toggle, and loopback delete helper)
- [x] `Jenkinsfile` configured to run `pytest` automatically on commits/PRs
- [x] `pytest.ini` configured and `tests/test_config.py` passing locally

### Left to Build (Feature Branches)
- [ ] **Member 2 (`feature/netconf-rollback`)** — Create `netconf_manager.py` & `tests/test_netconf_manager.py`
  - [ ] Implement `format_xml()`, `backup_running_config()`, `apply_change_batch()`, and `rollback_config()`
  - [ ] Write mocked unit tests covering backup, sequential apply, partial failure, and rollback
  - [ ] Open PR into `main` with passing `pytest`
- [ ] **Member 3 (`feature/webex-incident-logger`)** — Create `webex_notifier.py` & `tests/test_webex_notifier.py`
  - [ ] Implement `log_success_event()` and `log_rollback_incident()`
  - [ ] Write mocked unit tests verifying payload structure, auth headers, and HTTP error handling
  - [ ] Open PR into `main` with passing `pytest`
- [ ] **Member 4 (`feature/rollback-cli`)** — Create `main.py` & `tests/test_main.py`
  - [ ] Build interactive CLI: prompt inputs (+ optional failure simulation), backup first, apply 3 changes, auto-rollback on error, and send Webex alert
  - [ ] Write mocked unit tests for both the success path and the failure-triggers-rollback path
  - [ ] Open PR into `main` with passing `pytest`

### Final Integration, CI/CD & Documentation (Whole Team)
- [ ] Merge all 3 feature PRs into `main` after peer code review
- [ ] Verify Jenkins CI pipeline passes `pytest` on `main`
- [ ] Run end-to-end live test (both **Success Run** and **Failure + Rollback Run**) against CSR1000v + Webex
- [ ] Compile Formal Report (Objectives, Scopes/Limitations, 15+ RRLs, Implementation, Conclusion/Recommendations) and record video pitch

---

## 1. Local Setup (Everyone Does This First)

1. Clone the repository and open the folder:
   ```bash
   git clone https://github.com/jbernards728/devasc-final-netconf-auto-rollback.git
   cd devasc-final-netconf-auto-rollback
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS/Linux:
   source .venv/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Run the unit tests to confirm the baseline:
   ```bash
   pytest
   ```

---

## 2. Configuration (Project Lead Maintains)

Edit `config.py` with your environment details before running or merging:

```python
# Router (CSR1000v) NETCONF connection
ROUTER = {
    "host": "192.168.1.10",
    "port": 830,
    "username": "cisco",
    "password": "cisco123!",
    "hostkey_verify": False,
}

# Webex Teams Bot
WEBEX_BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"
WEBEX_ROOM_ID = "YOUR_ROOM_ID_HERE"

# Toggle to simulate a failure on the 2nd change payload (for testing rollback)
SIMULATE_FAILURE_ON_PAYLOAD_INDEX = 1  # 0-based; set to -1 to disable
```

---

## 3. Project Structure

```
devasc-final-netconf-auto-rollback/
├── config.py                    # Central configuration (Project Lead)
├── netconf_manager.py           # Member 2 — NETCONF ops (backup, apply, rollback)
├── webex_notifier.py            # Member 3 — Webex incident logging
├── main.py                      # Member 4 — Interactive CLI orchestration
├── tests/
│   ├── test_config.py           # Project Lead — config unit tests
│   ├── test_netconf_manager.py  # Member 2 — netconf unit tests
│   ├── test_webex_notifier.py   # Member 3 — webex unit tests
│   └── test_main.py             # Member 4 — CLI unit tests
├── requirements.txt             # Pinned deps
├── pytest.ini                   # pytest pythonpath
├── Jenkinsfile                  # CI pipeline
└── README.md                    # This file
```

---

## 4. Running the Tool (After All Merges)

```bash
python main.py
```

The CLI will:
1. Prompt for router details (or use `config.py` defaults)
2. Prompt for Webex bot token & room ID
3. Ask whether to simulate a failure (for demo)
4. Back up `running-config` via NETCONF
5. Apply three sequential interface changes
6. On **any** error → automatic rollback to backup + Webex incident log
7. On **success** → Webex success notification

---

## 5. Team Workflow (4-Way Split)

| Member | Branch | Deliverables |
|--------|--------|--------------|
| **1 — Project Lead** | `main` (this branch) | `config.py`, `Jenkinsfile`, `pytest.ini`, `tests/test_config.py`, `README.md` |
| **2 — NETCONF** | `feature/netconf-rollback` | `netconf_manager.py`, `tests/test_netconf_manager.py` |
| **3 — Webex** | `feature/webex-incident-logger` | `webex_notifier.py`, `tests/test_webex_notifier.py` |
| **4 — CLI** | `feature/rollback-cli` | `main.py`, `tests/test_main.py` |

**Rules:**
- Each member works **only** on their branch & files
- Open PR → peer review → `pytest` passes → merge to `main`
- No direct commits to `main` after initialization

---

## 6. CI/CD (Jenkins)

The `Jenkinsfile` runs:
```groovy
pipeline {
    agent any
    stages {
        stage('Test') {
            steps {
                sh 'python -m pytest'
            }
        }
    }
}
```
Triggered on every push & PR. All merges to `main` must pass.

---

## 7. Deliverables Checklist (Final Submission)

- [ ] All 3 feature PRs merged to `main`
- [ ] Jenkins `pytest` green on `main`
- [ ] **Success Run** video: 3 changes applied, no rollback, Webex success message
- [ ] **Failure + Rollback Run** video: 2nd change fails, auto-rollback executes, Webex incident logged
- [ ] Formal Report (PDF): Objectives, Scopes/Limitations, 15+ RRLs, Implementation, Conclusion/Recommendations
- [ ] Pitch video (≤5 min) recorded and linked in repo