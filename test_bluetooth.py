"""Bluetooth tests, following docs/bluetooth.md.

Applicable platforms: STM32MP157F-DK2, STM32MP135F-DK, STM32MP257F-DK,
STM32MP235F-DK.

test_bluetoothctl_power_on is automated. test_bluetoothctl_scan asks the
human to turn on a nearby bluetooth device, then discovers devices
automatically (like the WiFi scan): it passes when at least one device
is found and shows the first 5 devices found.
"""

import pytest


def test_bluetoothctl_power_on(shell, board):
    board.require("bluetooth")
    stdout, stderr, rc = shell.run("bluetoothctl power on")
    assert rc == 0, "bluetoothctl power on failed: {}".format(stderr)
    assert "Changing power on succeeded" in stdout, stdout


def test_bluetoothctl_scan(shell, board, press_enter):
    """Discover nearby devices: the human turns one on, the check itself
    is automated and passes when at least one device is found."""
    board.require("bluetooth")
    shell.run("bluetoothctl power on")
    press_enter("turn on a bluetooth device (phone, headset...) near the board")
    stdout, stderr, rc = shell.run(
        '( echo "scan on"; sleep 5; echo "scan off"; echo quit ) | bluetoothctl'
    )
    assert rc == 0, "bluetoothctl scan failed: {}".format(stderr)
    assert "Discovery started" in stdout, stdout
    stdout, stderr, rc = shell.run("bluetoothctl devices")
    assert rc == 0, "bluetoothctl devices failed: {}".format(stderr)
    devices = [line for line in stdout.splitlines() if line.strip()]
    assert devices, "no bluetooth device discovered in the scan"
    # Show the first 5 devices found, for the test log.
    print("Bluetooth devices discovered (max 5):")
    for device in devices[:5]:
        print("  - {}".format(device))
