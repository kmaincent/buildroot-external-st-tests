"""Audio tests, following docs/audio.md.

Applicable platforms: STM32MP157-DK1, STM32MP157-DK2.

test_alsactl_restore is automated: it checks that the soundcard
configuration loads. test_aplay is marked manual: the human is first
asked to plug the headphones in the Jack connector, then must confirm
that the sound comes out.
"""

import pytest

WAV = "/usr/share/sounds/alsa/Front_Center.wav"


def test_alsactl_restore(shell, board):
    """The ALSA soundcard configuration must load.

    -U (--no-ucm) skips the UCM probing: the STM32MP15-DK codec has no
    UCM configuration and alsactl >= 1.2.5 fails the UCM path, even
    though the generic init path works fine.

    Exit code 99 is accepted: it is what alsactl returns when the init
    phase completes with the generic init profile ("Hardware is
    initialized using a generic method"). The card state is then
    restored from /var/lib/alsa/asound.state shipped by the demo
    overlay.
    """
    board.require("audio")
    stdout, stderr, rc = shell.run("alsactl -U restore")
    assert rc in (0, 99), "alsactl restore failed: {}".format(stderr)
    assert "Found hardware:" in stdout, "no soundcard detected: {}".format(stdout)


@pytest.mark.manual
def test_aplay(shell, board, human, press_enter):
    """Play a wav: a human must hear it on the Jack output."""
    board.require("audio")
    press_enter("plug the headphones in the Jack connector")
    shell.run("alsactl -U restore")
    stdout, stderr, rc = shell.run("aplay {}".format(WAV))
    assert rc == 0, "aplay failed: {}".format(stderr)
    assert "Playing WAVE" in stdout, stdout
    ok = human("Did you hear Front_Center.wav through the headphones?")
    assert ok, "the human did not hear the wav"
