"""Cortex-M firmware example tests, following docs/cortexm.md.

Applicable platforms: STM32MP157D-DK1, STM32MP157F-DK2, STM32MP257F-EV1,
STM32MP257F-DK, STM32MP235F-DK, STM32MP215F-DK.

The M4 GPIO_EXTI application toggles the LED7 on the USER1 button
press: this is checked in a manual interactive test.
"""

import os
import pytest
import time

M4_SCRIPT = "/usr/lib/Cube-M4-examples/GPIO_EXTI/fw_cortex_m4.sh"
M33_SCRIPT = "/usr/lib/Cube-M33-examples/OpenAMP_TTY_echo/fw_cortex_m33.sh"
RPROC_STATE = "/sys/class/remoteproc/remoteproc0/state"


def _coprocessor_state(shell):
    stdout, stderr, rc = shell.run("cat {}".format(RPROC_STATE))
    return stdout.strip(), rc


def _start_firmware(shell, script):
    stdout, stderr, rc = shell.run("{} start".format(script))
    assert rc == 0, "{} start failed: {}".format(script, stderr)


def _stop_firmware(shell, script):
    stdout, stderr, rc = shell.run("{} stop".format(script))
    assert rc == 0, "{} stop failed: {}".format(script, stderr)


def test_cm4_gpio_exti_start_stop(shell, board):
    """Load and stop the GPIO_EXTI firmware on the Cortex-M4."""
    board.require("cortexm-m4")
    _stop_firmware(shell, M4_SCRIPT)
    _start_firmware(shell, M4_SCRIPT)
    state, _ = _coprocessor_state(shell)
    assert state == "running", "M4 state: {}".format(state)
    _stop_firmware(shell, M4_SCRIPT)
    state, _ = _coprocessor_state(shell)
    assert state != "running", "M4 still running after stop: {}".format(state)


def test_cm33_openamp_tty_start_stop(shell, board):
    """Load and stop the OpenAMP_TTY_echo firmware on the Cortex-M33."""
    board.require("cortexm-m33")
    _stop_firmware(shell, M33_SCRIPT)
    _start_firmware(shell, M33_SCRIPT)
    state, _ = _coprocessor_state(shell)
    assert state == "running", "M33 state: {}".format(state)
    _stop_firmware(shell, M33_SCRIPT)
    state, _ = _coprocessor_state(shell)
    assert state != "running", "M33 still running after stop: {}".format(state)


@pytest.mark.manual
def test_cm4_gpio_exti_button(shell, board, human):
    """GPIO_EXTI: pressing USER1 toggles LED7, checked by a human."""
    board.require("cortexm-m4")
    _stop_firmware(shell, M4_SCRIPT)
    _start_firmware(shell, M4_SCRIPT)
    ok = human(
        "Press the USER1 button a few times. Does the LED7 toggle each "
        "time you press it?"
    )
    _stop_firmware(shell, M4_SCRIPT)
    assert ok, "the human did not confirm the USER1/LED7 behavior"


def _wait_for_dev(shell, dev, timeout=30):
    """Wait for a device node to appear, e.g. the rpmsg tty channels."""
    end = time.time() + timeout
    while time.time() < end:
        _, _, rc = shell.run("test -e {}".format(dev))
        if rc == 0:
            return
        time.sleep(1)
    raise AssertionError("{} did not appear within {} s".format(dev, timeout))


def test_cm33_openamp_tty_echo(shell, board):
    """Check the virtual UARTs echoed back by the OpenAMP_TTY_echo example."""
    board.require("cortexm-m33")
    _stop_firmware(shell, M33_SCRIPT)
    _start_firmware(shell, M33_SCRIPT)
    state, _ = _coprocessor_state(shell)
    assert state == "running", "M33 state: {}".format(state)

    _wait_for_dev(shell, "/dev/ttyRPMSG0")
    _wait_for_dev(shell, "/dev/ttyRPMSG1")
    for tty in ("/dev/ttyRPMSG0", "/dev/ttyRPMSG1"):
        shell.run("stty -onlcr -echo -F {}".format(tty))
        shell.run("cat {} > /tmp/{}.log &".format(tty, os.path.basename(tty)))

    shell.run('echo "Hello Virtual UART0" > /dev/ttyRPMSG0')
    shell.run('echo "Hello Virtual UART1" > /dev/ttyRPMSG1')
    time.sleep(2)

    stdout0, _, _ = shell.run("cat /tmp/ttyRPMSG0.log")
    assert "Hello Virtual UART0" in stdout0, "no echo on ttyRPMSG0: {}".format(stdout0)
    stdout1, _, _ = shell.run("cat /tmp/ttyRPMSG1.log")
    assert "Hello Virtual UART1" in stdout1, "no echo on ttyRPMSG1: {}".format(stdout1)
    shell.run("killall cat")

    _stop_firmware(shell, M33_SCRIPT)
    state, _ = _coprocessor_state(shell)
    assert state != "running", "M33 still running after stop: {}".format(state)
