# Labgrid tests

Hardware-in-the-loop tests for the boards supported by this
BR2_EXTERNAL tree. Each test file implements the manual checks
described in the matching document in `docs/`.

## Requirements

Use the labgrid virtual environment:

```
$ source ~/venv/labgrid-venv/bin/activate
```

## Labgrid setup

Labgrid connects to the board through a serial console and drives it
with the `ShellDriver`. Two setups are possible.

### 1. Direct serial port (simplest)

Edit `tests/labgrid.yaml` and use a local serial device:

```yaml
targets:
  board:
    resources:
      RawSerialPort:
        port: '/dev/ttyUSB0'
        speed: 115200
```

### 2. Labgrid coordinator and exporter (remote or shared boards)

On the machine connected to the board, run:

```
$ labgrid-exporter tests/labgrid.yaml
```

On a central server, run the coordinator:

```
$ labgrid-coordinator
```

Then, on your PC, bind the exported resource to a *place*:

```
$ labgrid-client -p stm32mp157f-dk2 add stm32mp157f-dk2
$ labgrid-client -p stm32mp157f-dk2 add-remote stm32mp157f-dk2 NetworkSerialPort exporter-host/0
$ labgrid-client -p stm32mp157f-dk2 acquire
```

And reference the place in `tests/labgrid.yaml`:

```yaml
targets:
  board:
    resources:
      RemotePlace:
        name: stm32mp157f-dk2
```

To watch the board console manually:

```
$ labgrid-client -p stm32mp157f-dk2 console
```

## Running the tests

The board is detected from the board itself (devicetree
compatible/model). Run pytest with the labgrid environment file:

```
$ pytest --lg-env tests/labgrid.yaml tests/test_wifi.py
$ pytest --lg-env tests/labgrid.yaml tests/test_wifi.py -k scan -v
```

Run the full suite with:

```
$ pytest --lg-env tests/labgrid.yaml tests/
```

### Automated tests vs tests needing a human

The suite is split in two groups through the `manual` marker:

* **Automated** (`pytest -m no_manual`): fully unattended tests.
  They check return codes, command output, kernel state, frame
  captures and network links. Nobody at the bench is needed.

* **Manual** (`pytest -m manual -s`): tests where a human confirms the
  result by ear or eye. They run interactively: the test performs the
  action on the board (play a sound, draw a picture, start an
  animation), then asks a yes/no question on the terminal and the test
  result follows the answer. Run them with `-s` so pytest does not
  capture the terminal input:
  * `test_aplay`: hear the wav through the headphones
  * `test_modetest_display`: see the modetest picture on the display
  * `test_qt_eglfs_example` / `test_qt_linuxfb_example`: see the Qt
    example animation on the screen
  * `test_cm4_gpio_exti_button`: press USER1, see LED7 toggle
  * `test_suspend_wake_button`: press the WAKE UP button
  * `test_bluetoothctl_scan`: turn on a bluetooth device, confirm the
    board discovers it
  * `test_switch_ping_peer`: plug the Ethernet cable, watch pings

```
$ pytest --lg-env tests/labgrid.yaml tests/                 # everything
$ pytest --lg-env tests/labgrid.yaml tests/ -m manual -s    # manual only, interactive
$ pytest --lg-env tests/labgrid.yaml tests/ -m no_manual    # automated only
```

The OTA install test always runs last: it reflashes the board and
reboots it, so it must not disturb the tests that follow.

The tests refuse to start if another program (tio, minicom, screen, a
second test run...) already holds the serial console: two processes
sharing the port corrupt every test.

Boards select which tests run through the feature table in
`tests/conftest.py`; tests for unsupported features skip
automatically.

| Board name        | Features tested                                      |
|-------------------|------------------------------------------------------|
| stm32mp157d-dk1   | audio, display, optee, ota, qt5-gl, suspend, cortexm-m4 |
| stm32mp157f-dk2   | audio, bluetooth, display, optee, ota, qt5-gl, suspend, wifi, cortexm-m4 |
| stm32mp135f-dk    | bluetooth, camera (GC2145), display, optee, ota, qt5-fbdev, suspend, wifi |
| stm32mp215f-dk    | camera (IMX335), display, optee, ota, qt5-fbdev, suspend, cortexm-m33 |
| stm32mp235f-dk    | bluetooth, camera (IMX335), display, optee, ota, qt5-gl, suspend, wifi, cortexm-m33 |
| stm32mp257f-dk    | bluetooth, camera (IMX335), display, optee, ota, qt5-gl, suspend, wifi, cortexm-m33 |
| stm32mp257f-ev1   | camera (IMX335), can, display, optee, ota, qt5-gl, suspend, switch, cortexm-m33, NOR+eMMC boot |

## Optional environment variables

Some tests need parameters from the test host:

| Variable           | Test              | Meaning                                        |
|--------------------|-------------------|------------------------------------------------|
| `LG_WIFI_SSID`     | test_wifi.py      | Access point name for the connect test         |
| `LG_WIFI_PSK`      | test_wifi.py      | Access point passphrase                        |
| `LG_SWITCH_PEER`   | test_switch.py    | Host IP (192.168.5.1) to ping through the switch |

Example:

```
$ LG_WIFI_SSSID=myssid LG_WIFI_PSK=secret \
  pytest --lg-env tests/labgrid.yaml tests/test_wifi.py
```

## Manual steps

Some documented procedures cannot run unattended and are marked
`manual`:

* `test_ota.py::test_rauc_install`: destructive, the human is asked
  before the install. The bundle tests (info and install) mount the
  USB key automatically; when no bundle is found they ask the human to
  plug it, then search again (run with `-s`).
* `test_switch.py::test_switch_ping_peer`: needs an Ethernet peer host.
* `test_flash.py`: STM32 Cube Programmer flashing, needs the boot mode
  switch in USB boot position (see `docs/stm32cubeprogrammer.md`).
* `docs/stm32cubemx.md`: build-time workflow, covered by
  `test_stm32cubemx.py` which only checks the repository, no board.
