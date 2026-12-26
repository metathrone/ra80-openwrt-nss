#!/usr/bin/env python3
"""Verify generated OpenWrt .config, full-WPA package selection, and RA80 dual-slot + auto-ECC tree invariants."""
from pathlib import Path
import re
import sys


def parse_config(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        m_set = re.match(r"^(CONFIG_[A-Za-z0-9_-]+)=(.+)$", line)
        if m_set:
            values[m_set.group(1)] = m_set.group(2)
            continue
        m_unset = re.match(r"^# (CONFIG_[A-Za-z0-9_-]+) is not set$", line)
        if m_unset:
            values[m_unset.group(1)] = "n"
    return values


def verify_build_tree(build_dir: Path, errors: list[str]) -> None:
    dts_path = build_dir / "target/linux/qualcommax/dts/ipq5018-xiaomi-ra80.dts"
    if not dts_path.is_file():
        errors.append(f"MISSING RA80 DTS: {dts_path}")
    else:
        dts = dts_path.read_text(encoding="utf-8")
        for token in ('"xiaomi,ra80"', "ipq5018-cr880x.dtsi", "Xiaomi-AX3000"):
            if token not in dts:
                errors.append(f"DTS {dts_path.name} missing '{token}'")

    dtsi_path = build_dir / "target/linux/qualcommax/dts/ipq5018-cr880x.dtsi"
    if not dtsi_path.is_file():
        errors.append(f"MISSING shared CR880x DTSI: {dtsi_path}")
    else:
        dtsi = dtsi_path.read_text(encoding="utf-8")
        if "nand-ecc-strength" in dtsi:
            errors.append(
                f"DTSI {dtsi_path.name} still hardcodes nand-ecc-strength (missing upstream PR #114 auto-ECC fix for 64B OOB NAND)"
            )

    platform_sh = build_dir / "target/linux/qualcommax/ipq50xx/base-files/lib/upgrade/platform.sh"
    if not platform_sh.is_file():
        errors.append(f"MISSING upgrade script: {platform_sh}")
    else:
        plat = platform_sh.read_text(encoding="utf-8")
        for token in ("xiaomi,ra80", "ubi.mtd=rootfs_1", "flag_last_success"):
            if token not in plat:
                errors.append(f"platform.sh missing dual-boot token '{token}'")

    bdf_dir = build_dir / "package/firmware/ipq-wifi/files"
    for bdf in ("board-xiaomi_ra80.ipq5018", "board-xiaomi_ra80.qcn6122"):
        if not (bdf_dir / bdf).is_file():
            errors.append(f"MISSING RA80 BDF file: {bdf_dir / bdf}")


def main() -> None:
    if len(sys.argv) not in (4, 5):
        sys.exit("Usage: verify_config.py <config_seed> <.config> <build_dir> [wpad_variant]")

    seed_path = Path(sys.argv[1])
    actual_path = Path(sys.argv[2])
    build_dir = Path(sys.argv[3])
    wpad_variant = sys.argv[4] if len(sys.argv) == 5 else "wpad-openssl"

    seed = parse_config(seed_path)
    actual = parse_config(actual_path)

    if wpad_variant == "wpad-mbedtls":
        seed["CONFIG_PACKAGE_wpad-openssl"] = "n"
        seed["CONFIG_PACKAGE_wpad-mbedtls"] = "y"
        seed.pop("CONFIG_PACKAGE_luci-ssl-openssl", None)
        seed.pop("CONFIG_PACKAGE_openssl-util", None)
        seed["CONFIG_PACKAGE_luci-ssl"] = "y"
    else:
        seed["CONFIG_PACKAGE_wpad-mbedtls"] = "n"

    errors: list[str] = []
    for key, expected in seed.items():
        got = actual.get(key, "n")
        if expected == "n":
            if got not in ("n", None):
                errors.append(f"FORBIDDEN enabled: {key}={got} (expected not set)")
        else:
            if got != expected:
                errors.append(f"MISMATCH: {key} expected={expected}, actual={got}")

    # Enforce RA80 NSS 256MB + full WPA invariants
    invariants = (
        ("CONFIG_TARGET_MULTI_PROFILE", "n"),
        ("CONFIG_TARGET_qualcommax_ipq50xx_DEVICE_xiaomi_ra80", "y"),
        ("CONFIG_NSS_MEM_PROFILE_LOW", "y"),
        ("CONFIG_NSS_FIRMWARE_VERSION_12_2", "y"),
        ("CONFIG_ATH11K_NSS_SUPPORT", "y"),
        ("CONFIG_PACKAGE_nss-tools-dwmac", "y"),
        (f"CONFIG_PACKAGE_{wpad_variant}", "y"),
        ("CONFIG_PACKAGE_wpad-basic-mbedtls", "n"),
        ("CONFIG_PACKAGE_wpad-mesh-mbedtls", "n"),
    )
    for key, expected in invariants:
        got = actual.get(key, "n")
        if got != expected:
            errors.append(f"INVARIANT MISMATCH: {key} expected={expected}, actual={got}")

    verify_build_tree(build_dir, errors)

    if errors:
        print("[verify_config] FAILED:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    print(
        f"[verify_config] PASSED: all {len(seed)} seed assertions, full-WPA ({wpad_variant}), "
        "NSS 256m profile, dual-boot layout, and auto-ECC checks verified."
    )


if __name__ == "__main__":
    main()
