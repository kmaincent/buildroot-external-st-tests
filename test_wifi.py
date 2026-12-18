"""WiFi tests, following docs/wifi.md.

Applicable platforms: STM32MP157F-DK2, STM32MP135F-DK, STM32MP257F-DK,
STM32MP235F-DK.

The brcmfmac module is autoloaded by udev. Scanning uses iw.
Connecting to an access point needs LG_WIFI_SSID and LG_WIFI_PSK set.
"""

import re
import pytest
import time

WLAN = "wlan0"


def test_brcmfmac_module(shell, board):
    """The brcmfmac module is autoloaded by udev: right after a boot the
    first check can run before the module is fully loaded, so retry
    instead of failing on a timing race."""
    board.require("wifi")
    stdout, stderr, rc = "", "", -1
    for _ in range(5):
        stdout, stderr, rc = shell.run("lsmod | grep brcmfmac")
        if rc == 0:
            return
        time.sleep(2)
    assert rc == 0, "brcmfmac module not loaded"


def test_wlan0_up(shell, board):
    board.require("wifi")
    stdout, stderr, rc = shell.run("ip link set {} up".format(WLAN))
    assert rc == 0, "could not bring {} up: {}".format(WLAN, stderr)
    stdout, stderr, rc = shell.run("ip link show {}".format(WLAN))
    assert rc == 0
    assert "UP" in stdout, stdout


def test_iw_scan(shell, board):
    board.require("wifi")
    shell.run("ip link set {} up".format(WLAN))
    stdout, stderr, rc = shell.run("iw dev {} scan".format(WLAN))
    assert rc == 0, "iw scan failed: {}".format(stderr)
    assert "BSS " in stdout, "no access point found in scan results"
    # Show the first 5 SSIDs found, for the test log.
    ssids = re.findall(r"SSID: (.+)", stdout)
    print("WiFi networks found (max 5):")
    for ssid in ssids[:5]:
        print("  - {}".format(ssid))


def test_wifi_connect(shell, board, wifi_credentials):
    board.require("wifi")
    ssid, psk = wifi_credentials
    shell.run("ip link set {} up".format(WLAN))
    stdout, stderr, rc = shell.run(
        'wpa_passphrase "{}" "{}" > /data/wpa_supplicant.conf'.format(ssid, psk)
    )
    assert rc == 0, "wpa_passphrase failed: {}".format(stderr)
    shell.run("killall wpa_supplicant")
    stdout, stderr, rc = shell.run(
        "wpa_supplicant -i {} -c /data/wpa_supplicant.conf -B".format(WLAN)
    )
    assert rc == 0, "wpa_supplicant failed: {}".format(stderr)
    stdout, stderr, rc = shell.run("udhcpc -i {} -q -n".format(WLAN))
    assert rc == 0, "udhcpc failed: {}".format(stderr)
    stdout, stderr, rc = shell.run("ip -4 addr show {}".format(WLAN))
    assert rc == 0
    assert "inet " in stdout, "no IPv4 address on {}: {}".format(WLAN, stdout)
