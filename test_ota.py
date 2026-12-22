"""RAUC OTA tests, following docs/ota.md.

Enabled on all boards in the *demo* configurations.

The bundle is located automatically (see _rauc_bundle): from /tmp for
the boards without a USB host port (the human copies it there), or
from a plugged USB key holding a rootfs-st_<board>_demo.raucb
(mounted, copied to /tmp, then the key is unmounted) or from the
manual /mnt/rootfs.raucb path of the doc. When no bundle is found, the
human is asked and the search runs again (run with -s).

`rauc install` rewrites the inactive slots and reboots the board: the
human is asked for confirmation before it runs.
"""

import re
import time

import pytest


def _file_exists(shell, path):
    stdout, stderr, rc = shell.run("test -f {}".format(path))
    return rc == 0


def _system_compatible(shell):
    """Compatible string of the running system (rauc system.conf)."""
    stdout, stderr, rc = shell.run("grep '^compatible=' /etc/rauc/system.conf")
    assert rc == 0, "no compatible= line in /etc/rauc/system.conf"
    return stdout.strip().split("=", 1)[1]


def _bundle_compatible(shell, bundle):
    """Compatible string announced by a RAUC bundle."""
    # 2>&1: labgrid's ShellDriver returns stderr always empty, rauc
    # reports errors on stderr.
    stdout, stderr, rc = shell.run("rauc info {} 2>&1".format(bundle))
    assert rc == 0, "rauc info failed: {}".format(stdout or stderr)
    match = re.search(r"Compatible:\s+'([^']+)'", stdout)
    assert match, "no Compatible line in rauc info output:\n{}".format(stdout)
    return match.group(1)


def _ask_human_to_copy_bundle(shell, board, manual):
    """Bundle path for boards without a USB host port."""
    name = "rootfs-st_{}_demo.raucb".format(board.name.replace("-", "_"))
    stdout, stderr, rc = shell.run("ip addr add 192.168.5.2/24 dev eth0 2>&1")
    assert rc == 0 or "File exists" in stdout, "ip addr add failed: {}".format(
        stdout or stderr
    )
    shell.run("ip link set eth0 up")
    stdout, stderr, rc = shell.run("ip -4 addr show dev eth0")
    assert rc == 0 and "192.168.5.2" in stdout, stdout
    try:
        input(
            "\n>>> HUMAN: this board has no USB host port. Send {} to /tmp "
            "on the board through Ethernet, e.g.:\n"
            "    scp {} root@192.168.5.2:/tmp/\n"
            "then press Enter...".format(name, name)
        )
    except (EOFError, OSError):
        if manual:
            pytest.fail("interactive input unavailable: rerun pytest with -s")
        pytest.skip(
            "no bundle for {}: rerun with -s to be asked to send {} "
            "to /tmp on the board".format(board.name, name)
        )
    if _file_exists(shell, "/tmp/" + name):
        return "/tmp/" + name
    pytest.skip(
        "no bundle for {}: /tmp on the board does not hold {}".format(board.name, name)
    )


def _bundle_from_usb_key(shell, board, name):
    """Search a matching bundle on a plugged USB key (or the manual
    /mnt path of the doc), copying it to /tmp when found."""
    stdout, stderr, rc = shell.run("ls /dev/sd*")
    if rc == 0:
        devices = [d.strip() for d in stdout.split() if d.startswith("/dev/")]
        # Partitions (sda1) first, then whole devices without a table.
        partitions = [d for d in devices if d[-1].isdigit()]
        whole = [d for d in devices if d not in partitions]
        # /mnt is read-only on the ST demo images: mount under /tmp.
        shell.run("mkdir -p /tmp/usb")
        for device in partitions + whole:
            stdout, stderr, rc = shell.run("mount {} /tmp/usb".format(device))
            if rc != 0:
                continue
            if _file_exists(shell, "/tmp/usb/" + name):
                stdout, stderr, rc = shell.run("cp /tmp/usb/{} /tmp/".format(name))
                shell.run("umount /tmp/usb")
                if rc == 0:
                    return "/tmp/" + name
                pytest.skip("could not copy {} to /tmp: {}".format(name, stderr))
            shell.run("umount /tmp/usb")
    if _file_exists(shell, "/mnt/rootfs.raucb"):
        return "/mnt/rootfs.raucb"
    return None


def _rauc_bundle(shell, board, manual):
    """Find a RAUC bundle usable on the board (docs/ota.md).

    STM32MP215F-DK has no USB host port: the bundle is looked up only
    in /tmp on the board. Other boards look for a matching
    rootfs-st_<board>_demo.raucb on a plugged USB key.
    """
    name = "rootfs-st_{}_demo.raucb".format(board.name.replace("-", "_"))
    if board.name == "stm32mp215f-dk":
        # No USB host port: only /tmp on the board.
        if _file_exists(shell, "/tmp/" + name):
            return "/tmp/" + name
        return _ask_human_to_copy_bundle(shell, board, manual)
    path = _bundle_from_usb_key(shell, board, name)
    if path:
        return path
    # Nothing on the board yet: ask the human to plug the USB key,
    # then search again.
    try:
        input(
            "\n>>> HUMAN: plug the USB key holding {} on the "
            "board, then press Enter...".format(name)
        )
    except (EOFError, OSError):
        if manual:
            pytest.fail("interactive input unavailable: rerun pytest with -s")
        pytest.skip(
            "no RAUC bundle for {}: rerun with -s to be asked for the USB key".format(
                board.name
            )
        )
    path = _bundle_from_usb_key(shell, board, name)
    if path:
        return path
    pytest.skip(
        "no RAUC bundle for {}: the USB key does not hold {} (FAT or ext4)".format(
            board.name, name
        )
    )


def test_fw_printenv(shell, board):
    board.require("ota")
    stdout, stderr, rc = shell.run("fw_printenv")
    assert rc == 0, "fw_printenv failed, check the fw_env.config file"
    assert "bootcmd" in stdout, stdout


def test_rauc_status(shell, board):
    board.require("ota")
    stdout, stderr, rc = shell.run("rauc status 2>&1")
    assert rc == 0, "rauc status failed: {}".format(stdout or stderr)
    assert "Slot States" in stdout, stdout
    match = re.search(r"Booted from: (\S+)", stdout)
    assert match, "no 'Booted from' in rauc status output"
    assert match.group(1).startswith(("fip.", "rootfs.")), match.group(1)


def test_rauc_info_bundle(shell, board):
    board.require("ota")
    rauc_bundle = _rauc_bundle(shell, board, manual=False)
    stdout, stderr, rc = shell.run("test -f {}".format(rauc_bundle))
    if rc != 0:
        pytest.skip("bundle {} not found on the board".format(rauc_bundle))
    stdout, stderr, rc = shell.run("rauc info {} 2>&1".format(rauc_bundle))
    if rc != 0 and "Invalid bundle format" in stdout:
        pytest.fail(
            "rauc rejects {}: {} - the bundle file is corrupt "
            "(truncated or an interrupted build): rebuild it and copy it "
            "again".format(rauc_bundle, stdout.strip().splitlines()[-1])
        )
    assert rc == 0, "rauc info failed: {}".format(stdout or stderr)
    assert "Compatible:" in stdout, stdout
    assert "Filename:" in stdout, stdout
    assert _bundle_compatible(shell, rauc_bundle) == _system_compatible(shell), (
        "the bundle does not target the system running on the board: "
        "the flashed image was probably built for another board"
    )


@pytest.mark.manual
def test_rauc_install(shell, board, human):
    """Install the bundle, reboot twice and check the switched boot slot."""
    board.require("ota")
    rauc_bundle = _rauc_bundle(shell, board, manual=True)
    ok = human(
        "Do you want to install the RAUC bundle? It rewrites the "
        "inactive slots and reboots the board"
    )
    if not ok:
        pytest.skip("install declined by the human")
    stdout, stderr, rc = shell.run("test -f {}".format(rauc_bundle))
    if rc != 0:
        pytest.skip("bundle {} not found on the board".format(rauc_bundle))

    stdout, stderr, rc = shell.run("rauc status 2>&1")
    booted_before = re.search(r"Booted from: (\S+)", stdout)
    assert booted_before, stdout
    print("\n>>> BEFORE UPDATE: 'Booted from: {}'".format(booted_before.group(1)))

    # Pre-flight: rauc refuses bundles built for another board. Fail
    # here with an actionable message instead of rebooting pointlessly.
    system = _system_compatible(shell)
    bundle = _bundle_compatible(shell, rauc_bundle)
    assert bundle == system, (
        "bundle compatible '{}' does not match the running system "
        "'{}': the flashed image was probably built for another board "
        "- reflash the {} image".format(bundle, system, board.name)
    )

    stdout, stderr, rc = shell.run(
        "rauc install {} 2>&1".format(rauc_bundle), timeout=600
    )
    assert rc == 0, "rauc install failed:\n{}".format(stdout or stderr)
    stdout, stderr, rc = shell.run("rauc status 2>&1")
    assert "Installing" not in stdout, stdout

    shell.run("reboot", timeout=10)
    # Give the board time to get through early boot; await_prompt()
    # then recovers the shell (it waits up to 8 minutes).
    time.sleep(12)
    shell.await_prompt()

    stdout, stderr, rc = shell.run("rauc status 2>&1")
    assert rc == 0, "rauc status failed after reboot: {}".format(stdout or stderr)
    booted_after = re.search(r"Booted from: (\S+)", stdout)
    assert booted_after, stdout
    print("\n>>> AFTER UPDATE: 'Booted from: {}'".format(booted_after.group(1)))
    assert booted_after.group(1) != booted_before.group(1), (
        "boot slot did not switch: {} still booted".format(booted_after.group(1))
    )

    shell.run("reboot", timeout=10)
    time.sleep(12)
    shell.await_prompt()

    stdout, stderr, rc = shell.run("rauc status 2>&1")
    assert rc == 0, "rauc status failed after second reboot: {}".format(
        stdout or stderr
    )
    booted_second = re.search(r"Booted from: (\S+)", stdout)
    assert booted_second, stdout
    print("\n>>> AFTER SECOND REBOOT: 'Booted from: {}'".format(booted_second.group(1)))
    assert booted_second.group(1) == booted_after.group(1), (
        "the board did not boot again from {} after the second reboot: "
        "it fell back to {}".format(booted_after.group(1), booted_second.group(1))
    )
