"""
Part 1 (Project Lead): Shared Configuration, YANG Templates, & Rollback Helpers
YANG Models:
  - urn:ietf:params:xml:ns:yang:ietf-interfaces
  - urn:ietf:params:xml:ns:yang:ietf-ip
"""

import os

# 1. Router Connection Details (CSR1000v VM)
ROUTER = {
    "host": os.getenv("ROUTER_HOST", "192.168.56.102"),
    "port": int(os.getenv("ROUTER_PORT", "830")),
    "username": os.getenv("ROUTER_USER", "cisco"),
    "password": os.getenv("ROUTER_PASS", "cisco123!"),
    "hostkey_verify": False,
    "allow_agent": False,
    "look_for_keys": False,
    "device_params": {"name": "iosxe"},
}

# 2. Webex Configuration (4ITG Space)
WEBEX_TOKEN = os.getenv("WEBEX_TOKEN", "")
WEBEX_ROOM_ID = os.getenv(
    "WEBEX_ROOM_ID",
    "Y2lzY29zcGFyazovL3VybjpURUFNOnVzLXdlc3QtMl9yL1JPT00vNzk4YWFhMjAtYTBlZC0xMWYxLTg5OTUtMjliOTA5MjkyNDJj",
)

# 3. Local Backup Directory (ignored by Git)
BACKUP_DIR = os.getenv("BACKUP_DIR", "backups")


# 4. NETCONF Read Filter (Backup & Verification)
def get_interface_filter() -> str:
    """Returns a NETCONF subtree filter for GigabitEthernet1, Loopback100, and Loopback200."""
    return """
    <filter xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
      <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
        <interface><name>GigabitEthernet1</name></interface>
        <interface><name>Loopback100</name></interface>
        <interface><name>Loopback200</name></interface>
      </interfaces>
    </filter>
    """


# 5. Three Sequential NETCONF Edit Payloads (Supports Failure Simulation)
def build_change_payloads(
    gi1_description: str,
    lo100_ip: str = "10.255.100.1",
    lo200_ip: str = "10.255.200.1",
    simulate_failure: bool = False,
) -> list[dict]:
    """
    Returns 3 sequential YANG XML payloads so partial failures can trigger
    a real automated rollback:
      1. Update GigabitEthernet1 description (management IP untouched)
      2. Configure Loopback100 (/32 diagnostic interface)
      3. Configure Loopback200 (/32 monitoring interface)
         - If simulate_failure=True, injects an invalid IPv4 address on Change 3
           so CSR1000v raises an RPCError after Changes 1 and 2 are already applied.
    """
    change_1 = {
        "name": "Update GigabitEthernet1 description",
        "interface": "GigabitEthernet1",
        "xml": f"""
        <config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
          <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
            <interface>
              <name>GigabitEthernet1</name>
              <description>{gi1_description}</description>
            </interface>
          </interfaces>
        </config>
        """,
    }

    change_2 = {
        "name": f"Configure Loopback100 ({lo100_ip}/32)",
        "interface": "Loopback100",
        "xml": f"""
        <config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
          <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
            <interface>
              <name>Loopback100</name>
              <description>AUTO-CHANGE: Diagnostic Loopback 100</description>
              <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:softwareLoopback</type>
              <enabled>true</enabled>
              <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">
                <address>
                  <ip>{lo100_ip}</ip>
                  <netmask>255.255.255.255</netmask>
                </address>
              </ipv4>
            </interface>
          </interfaces>
        </config>
        """,
    }

    target_lo200_ip = "999.999.999.999" if simulate_failure else lo200_ip
    change_3 = {
        "name": f"Configure Loopback200 ({target_lo200_ip}/32)",
        "interface": "Loopback200",
        "xml": f"""
        <config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
          <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
            <interface>
              <name>Loopback200</name>
              <description>AUTO-CHANGE: Monitoring Loopback 200</description>
              <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:softwareLoopback</type>
              <enabled>true</enabled>
              <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">
                <address>
                  <ip>{target_lo200_ip}</ip>
                  <netmask>255.255.255.255</netmask>
                </address>
              </ipv4>
            </interface>
          </interfaces>
        </config>
        """,
    }

    return [change_1, change_2, change_3]


# 6. Rollback Delete Helper for Newly Created Loopbacks
def build_delete_loopback_payload(interface_name: str) -> str:
    """Returns a NETCONF delete payload to cleanly remove a Loopback during rollback."""
    if not interface_name.startswith("Loopback"):
        raise ValueError("Rollback deletion is restricted to Loopback interfaces only.")

    return f"""
    <config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"
            xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
      <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
        <interface nc:operation="delete">
          <name>{interface_name}</name>
        </interface>
      </interfaces>
    </config>
    """