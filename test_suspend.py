"""Suspend-to-RAM tests, following docs/suspend-to-ram.md.

Supported on all platforms.

The board suspends to RAM and resumes on an RTC alarm 20 seconds later.
Pushing the WAKE UP button also resumes the board, and is manual.

After a suspend-to-RAM, the Bluetooth hci_uart module must be reloaded
on boards having Bluetooth.
"""

import time

import pytest

SUSPEND_TIMEOUT = 120
MIN_SUSPEND_SECONDS = 5
# For the button wake test, the human may press the button quickly.
MIN_BUTTON_SUSPEND_SECONDS = 2


def test_suspend_to_ram(shell, board, get_uptime):
    board.require("suspend")
    # Clear any pending alarm first: the STM32 RTC refuses a new alarm
    # with "Device or resource busy" while one is still armed.
    shell.run("echo 0 > /sys/class/rtc/rtc0/wakealarm")
    stdout, stderr, rc = shell.run("echo +10 > /sys/class/rtc/rtc0/wakealarm")
    assert rc == 0, "could not set the RTC wake alarm: {}".format(stderr)

    uptime_before = get_uptime()
    stdout, stderr, rc = shell.run(
        "echo mem > /sys/power/state", timeout=SUSPEND_TIMEOUT
    )
    assert rc == 0, "suspend failed: {}".format(stderr)
    uptime_after = get_uptime()
    time.sleep(2)

    elapsed = uptime_after - uptime_before
    assert elapsed >= MIN_SUSPEND_SECONDS, "board resumed too early: {} seconds".format(
        elapsed
    )


@pytest.mark.manual
def test_suspend_wake_button(shell, board, get_uptime):
    """Suspend, then wake up by pressing the WAKE UP button."""
    board.require("suspend")
    # Safety alarm: the board resumes even if the human does nothing.
    # Clear any pending alarm first (see test_suspend_to_ram).
    shell.run("echo 0 > /sys/class/rtc/rtc0/wakealarm")
    shell.run("echo +600 > /sys/class/rtc/rtc0/wakealarm")

    uptime_before = get_uptime()
    stdout, stderr, rc = shell.run("dmesg | grep -c 'PM: suspend entry'")
    suspend_count_before = int(stdout.strip() or 0)
    # Raw send: the console dies during suspend, so shell.run() cannot
    # wait for a reply here (it would time out). The echo write blocks
    # on the board until the board resumes.
    shell.sendline("echo mem > /sys/power/state")
    input(">>> Press the WAKE UP button on the board now, then press Enter here...")
    shell.await_prompt()
    uptime_after = get_uptime()
    shell.run("echo 0 > /sys/class/rtc/rtc0/wakealarm")

    stdout, stderr, rc = shell.run("dmesg | grep -c 'PM: suspend entry'")
    suspend_count_after = int(stdout.strip() or 0)

    elapsed = uptime_after - uptime_before
    assert suspend_count_after > suspend_count_before, (
        "no suspend happened: press the button only after the board "
        "suspends (console goes silent)"
    )
    assert elapsed >= MIN_BUTTON_SUSPEND_SECONDS, (
        "board did not stay suspended: {} seconds".format(elapsed)
    )


def test_bluetooth_after_resume(shell, board):
    board.require("bluetooth")
    shell.run("modprobe -r hci_uart")
    stdout, stderr, rc = shell.run("modprobe hci_uart")
    assert rc == 0, "hci_uart reload failed: {}".format(stderr)
