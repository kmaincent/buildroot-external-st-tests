"""Camera tests, following docs/camera.md.

Applicable platforms: STM32MP257F-EV1, STM32MP135F-DK, STM32MP257F-DK,
STM32MP235F-DK, STM32MP215F-DK.
"""

import re
import pytest
import time

IMX335_MEDIA = "platform:48030000.dcmipp"
IMX335_CAPTURE_ENTITY = "dcmipp_main_capture"

GC2145_MEDIA = "/dev/media0"
GC2145_CAPTURE_ENTITY = "dcmipp_dump_capture"


def _imx335_sensor(shell):
    """Sensor entity name and its format (bayer code, width, height)
    from the media topology.

    The sensor name differs between boards: the I2C bus is 1 on the
    STM32MP257F-EV1 and 0 on the STM32MP215F-DK, and the bayer format
    is 10-bit on the EV1 and 12-bit on the MP215F-DK. Reading both
    from the topology keeps the pipeline board independent.
    """
    stdout, stderr, rc = shell.run("media-ctl -d {} -p".format(IMX335_MEDIA))
    assert rc == 0, "media-ctl -p failed: {}".format(stderr)
    match = re.search(r"- entity \d+: (imx335 \S+) ", stdout)
    assert match, "imx335 sensor not found in the media topology:\n{}".format(stdout)
    sensor = match.group(1)
    index = stdout.index(sensor)
    match = re.search(
        r"pad0: SOURCE\s*\[stream:0 fmt:(\S+)/(\d+)x(\d+)", stdout[index:]
    )
    assert match, "no format on {} pad0:\n{}".format(sensor, stdout[index:])
    return sensor, match.group(1), int(match.group(2)), int(match.group(3))


def _imx335_pipeline(shell, width, height):
    """Media pipeline setup for the IMX335, scaled to width x height."""
    sensor, bayer, sensor_width, sensor_height = _imx335_sensor(shell)
    return [
        'media-ctl -d {m} -l \'"48020000.csi":1->"dcmipp_input":0[1]\''.format(
            m=IMX335_MEDIA
        ),
        "media-ctl -d {m} -l \"'dcmipp_input':2->'dcmipp_main_isp':0[1]\"".format(
            m=IMX335_MEDIA
        ),
        "media-ctl -d {m} --set-v4l2 \"'{s}':0[fmt:{b}/{w}x{h}]\"".format(
            m=IMX335_MEDIA, s=sensor, b=bayer, w=sensor_width, h=sensor_height
        ),
        "media-ctl -d {m} --set-v4l2 \"'48020000.csi':1[fmt:{b}/{w}x{h}]\"".format(
            m=IMX335_MEDIA, b=bayer, w=sensor_width, h=sensor_height
        ),
        "media-ctl -d {m} --set-v4l2 \"'dcmipp_input':2[fmt:{b}/{w}x{h} field:none]\"".format(
            m=IMX335_MEDIA, b=bayer, w=sensor_width, h=sensor_height
        ),
        "media-ctl -d {m} --set-v4l2 \"'dcmipp_main_isp':1[fmt:RGB888_1X24/{w}x{h} field:none]\"".format(
            m=IMX335_MEDIA, w=sensor_width, h=sensor_height
        ),
        "media-ctl -d {m} --set-v4l2 \"'dcmipp_main_postproc':0[compose:(0,0)/{w}x{h}]\"".format(
            m=IMX335_MEDIA, w=width, h=height
        ),
        "media-ctl -d {m} --set-v4l2 \"'dcmipp_main_postproc':1[fmt:RGB888_1X24/{w}x{h}]\"".format(
            m=IMX335_MEDIA, w=width, h=height
        ),
        'export main_capture_dev=$(media-ctl -d {m} -e "{e}")'.format(
            m=IMX335_MEDIA, e=IMX335_CAPTURE_ENTITY
        ),
    ]


def _capture_device(shell, media_dev, entity):
    """Resolve the capture device node of a media pipeline entity."""
    stdout, stderr, rc = shell.run('media-ctl -d {} -e "{}"'.format(media_dev, entity))
    assert rc == 0, "media-ctl -e {} failed: {}".format(entity, stderr)
    dev = stdout.strip()
    assert dev.startswith("/dev/video"), "unexpected capture device: {}".format(dev)
    return dev


GC2145_PIPELINE = [
    "media-ctl -d /dev/media0 --set-v4l2 "
    "\"'gc2145 1-003c':0[fmt:RGB565_1X16/640x480 field:none]\"",
    "media-ctl -d /dev/media0 --set-v4l2 "
    "\"'st-mipid02 1-0014':2[fmt:RGB565_1X16/640x480]\"",
    "media-ctl -d /dev/media0 --set-v4l2 "
    "\"'dcmipp_input':1[fmt:RGB565_2X8_LE/640x480]\"",
    "media-ctl -d /dev/media0 --set-v4l2 "
    "\"'dcmipp_dump_postproc':1[fmt:RGB565_2X8_LE/640x480]\"",
    'export main_capture_dev=$(media-ctl -d /dev/media0 -e "dcmipp_dump_capture")',
]


def _run_pipeline(shell, commands):
    shell.run("rm -f /tmp/frame-*.bin")
    for command in commands:
        stdout, stderr, rc = shell.run(command)
        assert rc == 0, "{} failed: {}".format(command, stderr)


def _capture_frames(shell, dev, width, height, fmt, count=10):
    """Capture frames, setting the capture format explicitly."""
    stdout, stderr, rc = shell.run(
        "cd /tmp && yavta -F -s {}x{} -f {} {} --capture={}".format(
            width, height, fmt, dev, count
        )
    )
    assert rc == 0, "yavta capture failed: {} {}".format(stdout, stderr)
    assert "Captured {} frames".format(count) in stdout, (
        "yavta did not capture {} frames: {} {}".format(count, stdout, stderr)
    )
    stdout, stderr, rc = shell.run("ls /tmp/frame-*.bin | wc -l")
    assert rc == 0
    frames = int(stdout.strip())
    assert frames == count, "expected {} frames, got {}".format(count, frames)
    shell.run("rm -f /tmp/frame-*.bin")


def _display_mode(shell):
    """Return (connector_id, width, height) of the connected DSI or LVDS
    panel, from modetest. DSI is preferred over LVDS."""
    stdout, stderr, rc = shell.run("modetest -c")
    assert rc == 0, "modetest -c failed: {}".format(stderr)
    connector_id = {}
    size = {}
    connector = None
    for line in stdout.splitlines():
        match = re.match(r"\s*(\d+)\s+\d+\s+connected\s+(\S+)\s+", line)
        if match:
            connector = match.group(2)
            connector_id[connector] = int(match.group(1))
            continue
        # e.g. "  #0 1024x600 60.01 1024 1174 ... 600 624 645 669 54000 flags:"
        match = re.match(r"\s*#\d+\s+(\d+)x(\d+)\s+", line)
        if match and connector is not None:
            size.setdefault(connector, (int(match.group(1)), int(match.group(2))))
    for name in ("DSI-1", "LVDS-1", "DPI-1"):
        if name in size:
            return connector_id[name], size[name][0], size[name][1]
    pytest.skip("no connected DSI or LVDS display connector")


def _live_display(shell, human, connector_id, width, height, dev, gst_format):
    # Detached so it survives the run() call and its output does not
    # corrupt the console parsing. The format must match the native
    # capture format of the pipeline: GC2145 runs in RGB565 (GStreamer
    # RGB16), IMX335 in RGB888 (GStreamer RGB, the 24-bit packed
    # format). A mismatching format makes v4l2src fail to allocate
    # buffers ("Buffer pool activation failed"). mmap avoids the
    # dmabuf export path, which also fails on this capture device.
    shell.run(
        "setsid gst-launch-1.0 v4l2src io-mode=mmap device={} ! "
        "video/x-raw,format={},width={},height={} ! "
        "kmssink connector-id={} >/tmp/gst-camera.log 2>&1 &".format(
            dev, gst_format, width, height, connector_id
        )
    )
    time.sleep(5)
    ok = human("Do you see the live camera on the display?")
    shell.run("killall gst-launch-1.0")
    assert ok, "the human did not confirm the live display"


def test_camera_frame_imx335(shell, board):
    """MB1854 camera board (IMX335 sensor) frame capture."""
    board.require("camera-imx335")
    dev = _capture_device(shell, IMX335_MEDIA, IMX335_CAPTURE_ENTITY)
    _, width, height = _display_mode(shell)
    _run_pipeline(shell, _imx335_pipeline(shell, width, height))
    _capture_frames(shell, dev, width, height, "RGB24")


def test_camera_frame_gc2145(shell, board):
    """MB1897 camera board (GC2145 sensor) frame capture."""
    board.require("camera-gc2145")
    dev = _capture_device(shell, GC2145_MEDIA, GC2145_CAPTURE_ENTITY)
    _run_pipeline(shell, GC2145_PIPELINE)
    _capture_frames(shell, dev, 640, 480, "RGB565")


@pytest.mark.manual
def test_camera_live_imx335(shell, board, human):
    """MB1854 camera board (IMX335 sensor) live display preview."""
    board.require("camera-imx335")
    dev = _capture_device(shell, IMX335_MEDIA, IMX335_CAPTURE_ENTITY)
    connector_id, width, height = _display_mode(shell)
    _run_pipeline(shell, _imx335_pipeline(shell, width, height))
    _live_display(shell, human, connector_id, width, height, dev, "RGB")


@pytest.mark.manual
def test_camera_live_gc2145(shell, board, human):
    """MB1897 camera board (GC2145 sensor) live display preview."""
    board.require("camera-gc2145")
    dev = _capture_device(shell, GC2145_MEDIA, GC2145_CAPTURE_ENTITY)
    connector_id, _, _ = _display_mode(shell)
    _run_pipeline(shell, GC2145_PIPELINE)
    _live_display(shell, human, connector_id, 640, 480, dev, "RGB16")
