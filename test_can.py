"""CAN bus tests, following docs/can.md.

Applicable platform: STM32MP257-EV1.

The loopback test needs no external CAN peer: frames sent with cansend
are received by candump on the same interface.
"""

import time


def test_can_loopback(shell, board):
    board.require("can")
    shell.run("ip link set can0 down")
    stdout, stderr, rc = shell.run(
        "ip link set can0 up type can bitrate 1000000 "
        "dbitrate 2000000 fd on loopback on"
    )
    assert rc == 0, "could not configure can0: {}".format(stderr)

    shell.run("rm -f /tmp/candump.log")
    shell.run("candump can0 -L > /tmp/candump.log &")
    time.sleep(1)

    stdout, stderr, rc = shell.run("cansend can0 116#CA.FE.DE.CA.00.01.02.03")
    assert rc == 0, "cansend failed: {}".format(stderr)
    time.sleep(1)

    shell.run("killall candump")
    time.sleep(0.5)

    stdout, stderr, rc = shell.run("cat /tmp/candump.log")
    assert rc == 0
    assert "116#CAFEDECA00010203" in stdout, stdout
