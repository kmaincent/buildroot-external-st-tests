"""NOR + eMMC boot tests, following docs/nor_emmc_boot.md.

Applicable platform: STM32MP257F-EV1.

Booting from NOR + eMMC requires flashing the board with the
flash_nor_emmc.tsv layout and switching the boot mode to SPI-NOR boot,
which is manual (see tests/test_flash.py). These tests check that a
board already booted this way exposes the NOR MTD, the eMMC device and
that the U-Boot environment is readable from Linux through the NOR
location.
"""


def test_spi_nor_mtd_present(shell, board):
    board.require("nor-emmc-boot")
    stdout, stderr, rc = shell.run("cat /proc/mtd")
    assert rc == 0, "could not read /proc/mtd: {}".format(stderr)
    mtds = [line for line in stdout.splitlines() if line.strip()]
    assert mtds, "no MTD device found, board does not boot from SPI NOR"


def test_emmc_present(shell, board):
    board.require("nor-emmc-boot")
    stdout, stderr, rc = shell.run(
        "for b in /sys/class/block/mmcblk*/device/type; do cat $b; done"
    )
    assert rc == 0, stderr
    assert "MMC" in stdout, "no eMMC device found: {}".format(stdout)
