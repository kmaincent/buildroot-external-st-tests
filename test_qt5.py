"""Qt5 example tests, following docs/qt5.md.

Supported on all platforms with the *demo* configuration.

STM32MP157, STM32MP257 and STM32MP235 have a GPU: Qt5 uses the eglfs
backend and the galcore kernel module.
STM32MP135 and STM32MP215 have no GPU: Qt5 uses the linuxfb backend.

The example applications run forever: they are started in the background
and killed with `killall` once the human has answered. `timeout` is not
used: the busybox on the ST demo images has no `timeout` applet, so the
command would exit at once. Visual verification of the picture on the
display remains manual.
"""

import pytest

GL_EXAMPLE = "/usr/lib/qt/examples/opengl/hellogl2/hellogl2"
FB_EXAMPLE = "/usr/lib/qt/examples/gui/analogclock/analogclock"


def _run_example(shell, human, path, question):
    stdout, stderr, rc = shell.run("test -x {}".format(path))
    if rc != 0:
        raise Exception("{} is not installed".format(path))
    binary = path.rsplit("/", 1)[1]
    shell.run("{} > /dev/null 2>&1 &".format(path))
    ok = human(question)
    shell.run("killall {}".format(binary))
    assert ok, "the human did not confirm {}".format(binary)


def test_gpu_module(shell, board):
    """galcore kernel module must be loaded on GPU platforms."""
    board.require("qt5-gl")
    stdout, stderr, rc = shell.run("lsmod | grep galcore")
    assert rc == 0, "galcore module not loaded"


@pytest.mark.manual
def test_qt_eglfs_example(shell, board, human, enable_backlight):
    """hellogl2 draws a rotating cube: a human must see it on screen."""
    board.require("qt5-gl")
    enable_backlight()
    _run_example(
        shell,
        human,
        GL_EXAMPLE,
        "Do you see the qt5 hellogl2 example on the display?",
    )


@pytest.mark.manual
def test_qt_linuxfb_example(shell, board, human, enable_backlight):
    """analogclock draws a clock: a human must see it on screen."""
    board.require("qt5-fbdev")
    enable_backlight()
    _run_example(
        shell, human, FB_EXAMPLE, "Do you see the analog clock drawing on the display?"
    )
