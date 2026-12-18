"""Switch tests, following docs/switch.md.

Applicable platform: STM32MP257F-EV1.

The switch_startup.sh script loads the eth-switch Linux modules and
configures the switch. The end-to-end ping through the switch ports
(ETH1/sw0p3 or ETH3/sw0p2) includes the internal sw0ep setup and needs
a human to plug the cable and a peer host at 192.168.5.1.
"""

import pytest
import time


def _switch_startup(shell):
    """Run switch_startup.sh, but only once.

    Running the script a second time breaks the setup (it tries to
    re-create the br0 bridge, and the ping through the ports then
    fails): if sw0ep already exists the switch is configured, so just
    log it and continue.
    """
    stdout, stderr, rc = shell.run("ip link show sw0ep")
    if rc == 0:
        print(
            "switch_startup.sh has already been run once "
            "(sw0ep exists): not running it again"
        )
        return
    stdout, stderr, rc = shell.run("switch_startup.sh")
    assert rc == 0, "switch_startup.sh failed: {}".format(stderr)
    time.sleep(2)
    stdout, stderr, rc = shell.run("ip link show sw0ep")
    assert rc == 0, "sw0ep interface missing after switch_startup.sh: {}".format(stderr)


def test_switch_startup(shell, board):
    """Load the switch modules and configure the switch."""
    board.require("switch")
    _switch_startup(shell)


@pytest.mark.manual
def test_switch_ping_peer(shell, board, human):
    """End-to-end ping through the switch ports.

    The internal sw0ep interface setup (the former
    test_switch_internal_ip) runs here first: the ping depends on it,
    so both belong to one test.
    """
    board.require("switch")
    _switch_startup(shell)
    stdout, stderr, rc = shell.run("ip link show sw0ep")
    assert rc == 0, "sw0ep interface missing: {}".format(stderr)
    # Reruns: "File exists" means the address/route are already set,
    # which is exactly what we want.
    for cmd in (
        "ip addr add 192.168.5.2/24 dev sw0ep",
        "ip route add 192.168.5.0/24 dev sw0ep",
    ):
        stdout, stderr, rc = shell.run("{} 2>&1".format(cmd))
        assert rc == 0 or "File exists" in stdout, "{} failed: {}".format(
            cmd, stdout or stderr
        )
    stdout, stderr, rc = shell.run("ip addr show dev sw0ep")
    assert rc == 0
    assert "192.168.5.2" in stdout, stdout
    ok = human(
        "Connect an Ethernet cable to ETH1 (sw0p3) or ETH3 (sw0p2) on the "
        "board, with the peer host at 192.168.5.1/24 Ready?"
    )
    if not ok:
        pytest.skip("cable not connected")
    stdout, stderr, rc = shell.run("ping -I sw0ep -c 4 192.168.5.1")
    assert rc == 0, "ping through the switch failed: {}".format(stderr)
    # busybox ping: "4 packets transmitted, 4 packets received, 0% packet loss"
    assert "0% packet loss" in stdout, stdout
