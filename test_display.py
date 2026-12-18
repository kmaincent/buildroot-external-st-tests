"""Display tests, following docs/display.md.

Supported on all platforms with the *demo* configuration.

Display modes are checked by name from the `modetest -c` connector list:
  - STM32MP157D-DK1: HDMI-A-1
  - STM32MP157F-DK2: HDMI-A-1 and DSI-1
  - STM32MP135F-DK: DPI-1
  - STM32MP257F-EV1: LVDS-1
  - STM32MP257F-DK / STM32MP235F-DK: LVDS-1 and HDMI-A-1
  - STM32MP215F-DK: DPI-1

Running the modetest picture is only a visual check on a real display, so
it is started in the background and killed with `killall` once the human
has answered. labgrid runs every command through `sh -c`, and a
background job of a non-interactive shell has its stdin set to
/dev/null: modetest waits on stdin and exits at once at EOF, so its
stdin is kept open by piping an endless sleep into it.
"""

import re
import pytest

CONNECTORS_BY_BOARD = {
    "stm32mp157d-dk1": ["HDMI-A-1"],
    "stm32mp157f-dk2": ["HDMI-A-1", "DSI-1"],
    "stm32mp135f-dk": ["DPI-1"],
    "stm32mp257f-ev1": ["LVDS-1"],
    "stm32mp257f-dk": ["LVDS-1", "HDMI-A-1"],
    "stm32mp235f-dk": ["LVDS-1", "HDMI-A-1"],
    "stm32mp215f-dk": ["DPI-1"],
}


def _list_connectors(shell):
    """Return {name: id} of connectors, keyed by name."""
    stdout, stderr, rc = shell.run("modetest -c")
    assert rc == 0, "modetest -c failed: {}".format(stderr)
    connectors = {}
    for line in stdout.splitlines():
        match = re.match(r"\s*(\d+)\s+\d+\s+(connected|disconnected)\s+(\S+)\s+", line)
        if match:
            connectors[match.group(3)] = int(match.group(1))
    return connectors


def _list_connected_connectors(shell):
    stdout, stderr, rc = shell.run("modetest -c")
    assert rc == 0, "modetest -c failed: {}".format(stderr)
    connected = {}
    for line in stdout.splitlines():
        match = re.match(r"\s*(\d+)\s+\d+\s+connected\s+(\S+)\s+", line)
        if match:
            connected[match.group(2)] = int(match.group(1))
    return connected


def test_modetest_connectors(shell, board):
    board.require("display")
    connectors = _list_connectors(shell)
    assert connectors, "no DRM connector found"


@pytest.mark.manual
@pytest.mark.parametrize("connector", ["first", "second"])
def test_modetest_display(shell, board, human, connector):
    """Draw the modetest picture: a human must see it on the display."""
    board.require("display")
    expected = CONNECTORS_BY_BOARD[board.name]
    if connector == "second":
        if len(expected) < 2:
            pytest.skip("board {} has a single display".format(board.name))
        expected = expected[1:]
    connectors = _list_connected_connectors(shell)
    found = None
    for name in expected:
        if name in connectors:
            found = connectors[name]
            break
    if found is None:
        pytest.skip(
            "no connected {} connector on {} (is a monitor plugged in?)".format(
                "/".join(expected), board.name
            )
        )
    # Keep modetest's stdin open (see the module docstring): without it,
    # modetest exits as soon as it has set the mode and the pattern only
    # flashes on the display. `sleep 86400` stays behind as an harmless
    # orphan writer. HDMI uses mode #1, LVDS and DSI mode #0.
    mode = "#1" if name == "HDMI-A-1" else "#0"
    shell.run(
        "sleep 86400 | modetest -M stm -s {}:{} >/dev/null 2>&1 &".format(found, mode)
    )
    ok = human("Do you see the modetest color pattern on the {} display?".format(name))
    shell.run("killall modetest")
    assert ok, "the human did not confirm the picture on {}".format(name)


def test_backlight_dk2(shell, board):
    """STM32MP157F-DK2 DSI panel backlight, 0..max_brightness."""
    board.require("display")
    if board.name != "stm32mp157f-dk2":
        pytest.skip("only for STM32MP157F-DK2")
    stdout, stderr, rc = shell.run(
        "cat /sys/class/backlight/5a000000.dsi.0/max_brightness"
    )
    assert rc == 0, "no DSI backlight: {}".format(stderr)
    max_brightness = int(stdout.strip())
    assert max_brightness > 0
    stdout, stderr, rc = shell.run(
        "echo 10 > /sys/class/backlight/5a000000.dsi.0/brightness"
    )
    assert rc == 0, stderr


def test_backlight_panel(shell, board):
    """Panel backlight of the STM32MP135-DK, MP257/MP235 DK and EV1."""
    board.require("display")
    if board.name not in (
        "stm32mp135f-dk",
        "stm32mp257f-ev1",
        "stm32mp257f-dk",
        "stm32mp235f-dk",
    ):
        pytest.skip("no panel backlight on this board")
    stdout, stderr, rc = shell.run(
        "echo 1 > $(realpath /sys/class/backlight/panel-*)/brightness"
    )
    assert rc == 0, "panel backlight missing: {}".format(stderr)
