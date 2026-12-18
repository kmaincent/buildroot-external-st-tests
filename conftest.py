import glob
import os
import time

import pytest


BOARD_FEATURES = {
    "stm32mp157d-dk1": {
        "audio",
        "display",
        "optee",
        "ota",
        "qt5-gl",
        "suspend",
        "cortexm-m4",
    },
    "stm32mp157f-dk2": {
        "audio",
        "bluetooth",
        "display",
        "optee",
        "ota",
        "qt5-gl",
        "suspend",
        "wifi",
        "cortexm-m4",
    },
    "stm32mp135f-dk": {
        "bluetooth",
        "camera-gc2145",
        "display",
        "optee",
        "ota",
        "qt5-fbdev",
        "suspend",
        "wifi",
    },
    "stm32mp257f-ev1": {
        "camera-imx335",
        "can",
        "display",
        "optee",
        "ota",
        "qt5-gl",
        "suspend",
        "switch",
        "cortexm-m33",
        "nor-emmc-boot",
    },
    "stm32mp257f-dk": {
        "bluetooth",
        "camera-imx335",
        "display",
        "optee",
        "ota",
        "qt5-gl",
        "suspend",
        "wifi",
        "cortexm-m33",
    },
    "stm32mp235f-dk": {
        "bluetooth",
        "camera-imx335",
        "display",
        "optee",
        "ota",
        "qt5-gl",
        "suspend",
        "wifi",
        "cortexm-m33",
    },
    "stm32mp215f-dk": {
        "camera-imx335",
        "cortexm-m33",
        "display",
        "optee",
        "ota",
        "qt5-fbdev",
        "suspend",
    },
}


class Board:
    def __init__(self, name, features):
        self.name = name
        self.features = set(features)

    def require(self, *features):
        missing = [f for f in features if f not in self.features]
        if missing:
            pytest.skip(
                "board {} does not support: {}".format(self.name, ", ".join(missing))
            )


def _detect_board_name(shell):
    """Identify the board from the running system.

    The devicetree compatible string is matched against the known
    board names first (its first entry is the board specific one,
    e.g. "st,stm32mp257f-dk"), then the model string ("ST
    STM32MP257F-DK Discovery Board") as a fallback.

    Returns the board name or None when nothing matches.
    """
    stdout, stderr, rc = shell.run("cat /proc/device-tree/compatible")
    if rc == 0:
        for token in stdout.replace("\x00", " ").split():
            name = token[3:] if token.startswith("st,") else token
            if name in BOARD_FEATURES:
                return name
    stdout, stderr, rc = shell.run("cat /proc/device-tree/model")
    if rc == 0:
        model = stdout.strip().lower()
        for name in sorted(BOARD_FEATURES):
            if name in model:
                return name
    return None


@pytest.fixture(scope="session")
def board(shell):
    """Board identity and feature set.

    Detected from the board itself (devicetree compatible/model).
    """
    name = _detect_board_name(shell)
    if not name:
        compatible, _, _ = shell.run("cat /proc/device-tree/compatible")
        model, _, _ = shell.run("cat /proc/device-tree/model")
        pytest.exit(
            "could not detect the board type:\n"
            "  compatible: {}\n  model: {}\n"
            "known boards: {}".format(
                compatible.strip() or "<empty>",
                model.strip() or "<empty>",
                ", ".join(sorted(BOARD_FEATURES)),
            )
        )
    if name not in BOARD_FEATURES:
        pytest.exit(
            "unknown board {}, known boards: {}".format(
                name, ", ".join(sorted(BOARD_FEATURES))
            )
        )
    return Board(name, BOARD_FEATURES[name])


def _recover_console(console, login_prompt, timeout=30):
    """Bring the console back to a prompt or a login prompt.

    Used before the ShellDriver logs in and after a suspend/resume or
    a reboot. A corrupted command line (input overrun after a resume)
    leaves ash at a continuation prompt: a Ctrl-C is sent when the
    console stays silent, to abort the corrupted line. The login
    prompt (after a reboot) is detected so Ctrl-C is never sent to it,
    which would kill getty and race the login.

    Returns the matched index (0: shell prompt, 1: login prompt) or
    None if nothing matched within the timeout.
    """
    end = time.time() + timeout
    last_before = None
    while time.time() < end:
        try:
            index, before, _, _ = console.expect([b"\n# ", login_prompt], timeout=3)
            return index
        except Exception:
            before = getattr(console._expect, "before", None)
            if before == last_before:
                # console silent: abort a corrupted command line
                console.write(b"\x03\n")
            last_before = before
            time.sleep(1)
    return None


def _serial_port_users(port):
    """Processes currently holding the serial port open.

    Scans /proc/<pid>/fd for links to the port: Linux allows several
    processes to open a tty at the same time, which interleaves their
    output and breaks the tests.
    """
    users = {}
    for link in glob.glob("/proc/[0-9]*/fd/*"):
        try:
            if os.readlink(link) != port:
                continue
            pid = int(link.split("/")[2])
        except (OSError, ValueError):
            continue
        # Our own pytest process legitimately holds the port (labgrid
        # opened it for us): only other processes are a conflict.
        if pid == os.getpid() or pid in users:
            continue
        try:
            with open("/proc/{}/cmdline".format(pid), "rb") as cmdline:
                command = cmdline.read().replace(b"\0", b" ")
            users[pid] = command.decode(errors="replace").strip() or "<unknown>"
        except OSError:
            users[pid] = "<unknown>"
    return users


@pytest.fixture(scope="session")
def shell(target):
    # Nothing is opened yet: get_driver(activate=False) only fetches
    # the drivers (labgrid activates drivers eagerly otherwise).
    serial = target.get_driver("SerialDriver", activate=False)
    driver = target.get_driver("ShellDriver", activate=False)
    # Refuse to start if another program (tio, minicom, screen, another
    # test run...) already holds the serial port: the two processes
    # would fight over the console and corrupt every test. The device
    # path comes from the bound SerialPort resource.
    port = getattr(serial.port, "port", None)
    if isinstance(port, str) and port.startswith("/dev/"):
        users = _serial_port_users(port)
        if users:
            listing = "\n".join(
                "  pid {}: {}".format(pid, command)
                for pid, command in sorted(users.items())
            )
            pytest.exit(
                "the serial port {} is already in use:\n{}\n"
                "close the other program first.".format(port, listing),
                returncode=1,
            )
    # Recover whatever state the console is in - already logged in,
    # waiting at the login prompt, a corrupted command line or a board
    # still booting - then let the ShellDriver log in if needed.
    target.activate(serial)
    _recover_console(serial, driver.login_prompt.encode(), timeout=60)
    target.activate(driver)

    class Shell:
        """Wrapper over ShellDriver returning stdout/stderr as strings."""

        def run(self, cmd, timeout=30.0):
            stdout, stderr, rc = driver.run(cmd, timeout=timeout)
            return "\n".join(stdout), "\n".join(stderr), rc

        def await_prompt(self, timeout=480):
            """Wait for the shell prompt, recovering the console.

            Two situations are handled (see _recover_console):

            - suspend/resume: the shell is still logged in, but the
              console can come back with a corrupted command line
              (input overrun), leaving ash at a continuation prompt.
            - reboot: the console ends at the login prompt; the driver
              is re-activated so its login runs again.
            """
            end = time.time() + timeout
            # Passive wait: the console may simply be frozen (suspended)
            # or replaying boot logs.
            try:
                driver.console.expect(b"\n# ", timeout=5)
                return
            except Exception:
                pass
            index = _recover_console(
                driver.console,
                driver.login_prompt.encode(),
                timeout=max(0, min(30, end - time.time())),
            )
            if index == 0:
                # Shell prompt back (the shell state, including the
                # injected run() function, survives a suspend).
                return
            # Login prompt (or nothing matched): re-activate the driver,
            # which logs in again and re-injects run().
            while time.time() < end:
                try:
                    target.deactivate(driver)
                    target.activate(driver)
                    return
                except Exception:
                    time.sleep(2)
            raise AssertionError("no shell prompt after {} seconds".format(timeout))

        def sendline(self, cmd):
            """Write a raw command line, without waiting for any reply.

            Needed for commands that freeze the console, such as
            writing to /sys/power/state.
            """
            driver.console.write((cmd + "\n").encode())

        def interrupt(self):
            """Send Ctrl-C to abort a pending or corrupted command line."""
            driver.console.write(b"\x03")

    return Shell()


@pytest.fixture(autouse=True)
def _ensure_login(shell):
    """Make sure the board session is alive before every test.

    The ShellDriver logs in once per session: a logout or reboot
    mid-session - a crashed test, a failed resume, a stray Ctrl-D on
    the console - used to leave every later test failing on console
    timeouts. A cheap command detects the dead session, then
    await_prompt() re-activates the ShellDriver, which logs in again
    if the board is at the login prompt.
    """
    try:
        _, _, rc = shell.run("true", timeout=10)
        if rc == 0:
            return
    except Exception:
        pass
    shell.await_prompt(timeout=120)
    _, _, rc = shell.run("true", timeout=10)
    assert rc == 0, "board shell unresponsive even after re-login"


@pytest.fixture(scope="session")
def get_uptime(shell):
    def _get_uptime():
        # Retry: right after a resume the console can drop characters
        # (input overrun) and a command may need to be sent again.
        last_error = None
        for _ in range(3):
            try:
                stdout, stderr, rc = shell.run("cut -d' ' -f1 /proc/uptime")
                if rc == 0:
                    return float(stdout.strip())
            except Exception as error:
                last_error = error
            time.sleep(2)
        raise AssertionError("could not read /proc/uptime: {}".format(last_error))

    return _get_uptime


@pytest.fixture(scope="session")
def enable_backlight(shell):
    """Enable the display backlight, returning True if a backlight exists."""

    def _enable():
        stdout, stderr, rc = shell.run(
            "for b in /sys/class/backlight/*/; do "
            '[ -d "$b" ] && cat ${b}max_brightness > ${b}brightness; done'
        )
        return rc == 0

    return _enable


@pytest.fixture(scope="session")
def dmesg_clear(shell):
    """Clear the kernel log so console boot messages can be checked later."""

    def _clear():
        shell.run("dmesg -c > /dev/null")

    return _clear


@pytest.fixture(scope="session")
def wifi_credentials():
    ssid = os.environ.get("LG_WIFI_SSID")
    psk = os.environ.get("LG_WIFI_PSK")
    if not ssid or not psk:
        pytest.skip("LG_WIFI_SSID and LG_WIFI_PSK are not set")
    return ssid, psk


@pytest.fixture(scope="session")
def human():
    """Ask the human running the tests for a yes/no confirmation.

    Usage: pytest -m manual -s
    """

    def _confirm(question, default=False):
        suffix = " [Y/n] " if default else " [y/N] "
        try:
            answer = (
                input("\n>>> HUMAN CHECK: {}{}".format(question, suffix))
                .strip()
                .lower()
            )
        except (EOFError, OSError):
            pytest.fail("interactive input unavailable: rerun pytest with -s")
        return answer in ("y", "yes") or (default and answer == "")

    return _confirm


@pytest.fixture
def press_enter():
    """Pause until the human presses Enter (after a bench action).

    Usage: pytest -m manual -s
    """

    def _wait(message):
        try:
            input("\n>>> HUMAN: {}, then press Enter... ".format(message))
        except (EOFError, OSError):
            pytest.fail("interactive input unavailable: rerun pytest with -s")

    return _wait



def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "no_manual: deselect the manual tests (same as -m 'not manual')",
    )
    if config.option.markexpr == "no_manual":
        # Space-free alias for the automated tests only.
        config.option.markexpr = "not manual"


def pytest_collection_modifyitems(config, items):
    # The OTA install test reflashes the board and reboots it: run it
    # last, whatever the collection order is, so it cannot disturb the
    # tests that follow it.
    install = [
        item
        for item in items
        if item.path.name == "test_ota.py" and item.name.startswith("test_rauc_install")
    ]
    if install:
        for item in install:
            items.remove(item)
        items.extend(install)
