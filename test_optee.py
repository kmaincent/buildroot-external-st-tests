"""OP-TEE tests, following docs/optee.md.

Supported on all platforms with the *demo* configuration.

Expected outputs follow the GP11 optee-examples version shipped by the
current demo images.
"""


def test_optee_hello_world(shell, board):
    """Simple Trusted Application answering hello and incrementing a value."""
    board.require("optee")
    stdout, stderr, rc = shell.run(
        "optee_example_hello_world > /tmp/optee-hw.log 2>&1; cat /tmp/optee-hw.log"
    )
    assert rc == 0, stderr
    assert "Hello World!" in stdout, stdout
    assert "TA incremented value to 43" in stdout, stdout


def test_optee_random(shell, board):
    """Generate a random UUID using the TEE API."""
    board.require("optee")
    stdout, stderr, rc = shell.run("optee_example_random")
    assert rc == 0, stderr
    assert "TA generated UUID value" in stdout, stdout


def test_optee_aes(shell, board):
    """AES encrypt/decrypt through a TA using the GP TEE Internal Core API."""
    board.require("optee")
    stdout, stderr, rc = shell.run("optee_example_aes")
    assert rc == 0, stderr
    assert "Clear text and decoded text match" in stdout, stdout
