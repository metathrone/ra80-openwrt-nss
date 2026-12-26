#!/usr/bin/env python3
"""Generate .config for Xiaomi Router AX3000 (RA80) from upstream kuncy7 IPQ50xx configs + config.seed."""
from pathlib import Path
import sys


def main() -> None:
    if len(sys.argv) not in (3, 4):
        sys.exit("Usage: configure.py <build_dir> <config_seed> [wpad_variant]")

    build_dir = Path(sys.argv[1])
    seed_path = Path(sys.argv[2])
    wpad_variant = sys.argv[3] if len(sys.argv) == 4 else "wpad-openssl"
    if wpad_variant not in ("wpad-openssl", "wpad-mbedtls"):
        sys.exit(f"Unsupported wpad_variant: {wpad_variant} (expected wpad-openssl or wpad-mbedtls)")

    common_cfg = build_dir / ".github/ci/ipq50xx/common.config"
    group_cfg = build_dir / ".github/ci/ipq50xx/256m.config"
    out_cfg = build_dir / ".config"

    if not common_cfg.is_file() or not group_cfg.is_file():
        sys.exit(f"Upstream IPQ50xx CI configs not found under {build_dir}/.github/ci/ipq50xx/")

    drop_prefixes = (
        "CONFIG_TARGET_MULTI_PROFILE",
        "CONFIG_TARGET_PER_DEVICE_ROOTFS",
        "CONFIG_TARGET_DEVICE_",
        "CONFIG_KERNEL_BUILD_",
        "CONFIG_PACKAGE_wpad-",
    )

    kept_lines: list[str] = []
    for src in (common_cfg, group_cfg):
        kept_lines.append(f"# --- from {src.name} ---")
        for line in src.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if any(stripped.startswith(p) or stripped.startswith(f"# {p}") for p in drop_prefixes):
                continue
            kept_lines.append(line)

    seed_lines: list[str] = []
    for line in seed_path.read_text(encoding="utf-8").splitlines():
        if wpad_variant == "wpad-mbedtls":
            if line.strip() == "CONFIG_PACKAGE_wpad-openssl=y":
                seed_lines.append("# CONFIG_PACKAGE_wpad-openssl is not set")
                seed_lines.append("CONFIG_PACKAGE_wpad-mbedtls=y")
                continue
            if line.strip() == "CONFIG_PACKAGE_luci-ssl-openssl=y":
                seed_lines.append("CONFIG_PACKAGE_luci-ssl=y")
                continue
            if line.strip() == "CONFIG_PACKAGE_openssl-util=y":
                continue
        seed_lines.append(line)

    if wpad_variant == "wpad-openssl":
        seed_lines.append("# CONFIG_PACKAGE_wpad-mbedtls is not set")

    combined = (
        "\n".join(kept_lines)
        + f"\n\n# === Custom RA80 full-WPA ({wpad_variant}) seed ===\n"
        + "\n".join(seed_lines)
        + "\n"
    )
    out_cfg.write_text(combined, encoding="utf-8")
    print(f"[configure] Wrote {out_cfg} ({len(kept_lines)} base lines + {len(seed_lines)} seed lines, wpad={wpad_variant})")


if __name__ == "__main__":
    main()
