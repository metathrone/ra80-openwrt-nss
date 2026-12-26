# Xiaomi Router AX3000 (RA80) OpenWrt + Qualcomm NSS (Full WPA) 云编译项目

基于上游 [`kuncy7/openwrt-nss-edma`](https://github.com/kuncy7/openwrt-nss-edma)（`c3po-tag-8021q` 分支，Linux 6.18 内核 + 主线 `stmmac`/DSA 驱动 + 轻量 NSS 卸载）与 [`kuncy7/nss-packages`](https://github.com/kuncy7/nss-packages)（`ipq50xx-rebase`）的 **小米路由器 AX3000（RA80 黑色立柱）** GitHub Actions 云编译方案。

## 特性与硬件适配

- **严格适配机型**：仅适用于 **小米路由器 AX3000（型号 RA80，黑色立柱内置天线，高通 IPQ5018 + QCA8337 + QCN6102/QCN6122 + 256MB RAM + 128MB SPI-NAND）**。
  - **不可刷入**：红米 AX3000（RA81/M81）、运营商版 CR8806/CR8808/CR8809、小米 AX3000T v1（MT7981）、红米 AX6000（MT7986）。
- **保留原厂双系统（Dual-Slot）**：不修改原厂分区表，首次安装写入空闲槽位（`rootfs` 或 `rootfs_1`），另一槽位完整保留小米原厂固件，随时可切回；后续 `sysupgrade` 仅升级当前 OpenWrt 槽位。
- **自动兼容 64B / 128B OOB 闪存**：继承上游 `49e4a706` 自动 ECC 选择修复，同时兼容不同批次的 SPI-NAND 闪存颗粒（4-bit / 8-bit ECC），构建阶段由 `scripts/verify_config.py` 强制校验。
- **256MB 低内存 NSS 配置**：使用上游 `256m` 组配置（`NSS_MEM_PROFILE_LOW` + NSS 固件 `12.2-156`），支持 NAT、PPPoE、VLAN、SQM 与 `ath11k` Wi-Fi 硬件卸载。
- **内置完整 WPA / 802.1X 企业认证**：默认内置 **`wpad-openssl`**（可在触发工作流时切换 `wpad-mbedtls`），完整支持 **WPA2/WPA3-Enterprise、PEAPv0/v1、EAP-GTC、EAP-MSCHAPv2、EAP-TLS、EAP-TTLS、802.11s Mesh 与有线 802.1X**。
- **精简稳定选包**：内置 LuCI 中文界面（HTTPS）、`luci-app-nss`、`sqm-scripts-nss` + `luci-app-sqm`、WireGuard、`uboot-envtools`、`openssh-sftp-server`、`ip-full`、`iperf3`、`ethtool`、`curl`，不塞入易导致 256MB 内存 OOM 的大型 Go 服务。

---

## 触发云编译

工作流位于 [`.github/workflows/build-ra80.yml`](.github/workflows/build-ra80.yml)，**仅支持手动触发（`workflow_dispatch`）**，每次发布新 Release 自动删除旧 Release 与旧 Tag（仅保留最新一版）。

```bash
# 仅校验依赖、feeds 与 .config（约 3-5 分钟）
gh workflow run build-ra80.yml -f operation=configure

# 完整编译并发布到 GitHub Releases
gh workflow run build-ra80.yml -f operation=build -f wpad_variant=wpad-openssl -f publish_release=true
```

编译产物说明：
- `openwrt-qualcommax-ipq50xx-xiaomi_ra80-squashfs-factory.ubi`：首次从小米原厂固件通过 SSH 刷入空闲分区
- `openwrt-qualcommax-ipq50xx-xiaomi_ra80-squashfs-sysupgrade.bin`：已在 OpenWrt 系统中通过 LuCI 或 `sysupgrade` 升级
- `openwrt-qualcommax-ipq50xx-xiaomi_ra80-initramfs-uImage.itb`：UART 串口 + TFTP 内存临时启动救砖

---

## 刷入流程（保留原厂双系统）

### 第一步：开启原厂 SSH 并核对硬件与分区

1. 使用 [`openwrt-xiaomi/xmir-patcher`](https://github.com/openwrt-xiaomi/xmir-patcher) 开启小米原厂固件 SSH。
2. SSH 登录路由器，核对型号、闪存 OOB、交换机与当前启动槽位：

```sh
# 确认机型与当前槽位（flag_boot_rootfs / flag_last_success）
nvram show | grep -iE 'model|hw|flag_boot|flag_last'

# 查看分区表与闪存页/OOB大小
cat /proc/mtd
cat /sys/class/mtd/mtd0/writesize /sys/class/mtd/mtd0/oobsize 2>/dev/null

# 核对当前挂载的是 rootfs（槽 0）还是 rootfs_1（槽 1）
cat /proc/cmdline
```

3. **强烈建议先备份原厂校准与关键分区**到本地电脑（如 `0:ART`、`bdata`、`crash`、`nvram`）：

```sh
# 示例：根据 cat /proc/mtd 中实际编号替换 mtdX
dd if=/dev/mtd0 of=/tmp/0_art.bin
dd if=/dev/mtd1 of=/tmp/bdata.bin
```

### 第二步：将 `factory.ubi` 刷入空闲槽位

假设 `cat /proc/mtd` 中：
- `rootfs` 对应 `/dev/mtd12`（槽位 `0`）
- `rootfs_1` 对应 `/dev/mtd13`（槽位 `1`）

> 请务必根据你机子实际的 `cat /proc/mtd` 与 `nvram get flag_boot_rootfs` 判断**当前正在运行的槽位**，将镜像写入**另一个空闲槽位**！

1. 从本仓库 Releases 下载 `openwrt-qualcommax-ipq50xx-xiaomi_ra80-squashfs-factory.ubi` 与 `sha256sums.txt`，校验 SHA256 后上传至路由器 `/tmp/`：

```sh
scp -O openwrt-qualcommax-ipq50xx-xiaomi_ra80-squashfs-factory.ubi root@192.168.31.1:/tmp/
```

2. 在路由器 SSH 中刷入空闲槽位并切换下次启动目标（示例：假设当前在槽 `0` `rootfs`，目标刷入空闲槽 `1` `rootfs_1`，请按实际槽位替换 `N` 和 `mtdX`）：

```sh
# 目标槽位号：刷 rootfs 则 N=0，刷 rootfs_1 则 N=1
N=1
MTD_DEV=/dev/mtd13   # 替换为 cat /proc/mtd 中 rootfs_1（或 rootfs）对应的真实设备号

ubiformat "$MTD_DEV" -y -f /tmp/openwrt-qualcommax-ipq50xx-xiaomi_ra80-squashfs-factory.ubi

nvram set flag_ota_reboot=0
nvram set flag_boot_success=1
nvram set flag_last_success=$N
nvram set flag_try_sys1_failed=0
nvram set flag_try_sys2_failed=0
nvram set flag_boot_rootfs=$N
nvram commit

reboot
```

3. 重启后电脑接 LAN 口获取 IP，访问 `http://192.168.1.1`（或 `https://192.168.1.1`），默认用户 `root` 无密码。

### 第三步：后续升级与切回原厂

- **升级 OpenWrt**：在 LuCI「系统 → 备份与升级」上传 `*-squashfs-sysupgrade.bin`，或 SSH 执行 `sysupgrade -v /tmp/openwrt-qualcommax-ipq50xx-xiaomi_ra80-squashfs-sysupgrade.bin`。升级只会覆盖当前运行的 OpenWrt 槽位，不会动原厂槽位。
- **切回小米原厂系统**（假设原厂保留在槽 `0`）：

```sh
fw_setenv flag_ota_reboot 0
fw_setenv flag_boot_success 1
fw_setenv flag_last_success 0
fw_setenv flag_try_sys1_failed 0
fw_setenv flag_try_sys2_failed 0
fw_setenv flag_boot_rootfs 0
reboot
```

- **UART 救砖**：J1 焊盘为 **1.8V TTL**（`115200 8N1`，Pin 1 1.8V VDD 勿接、Pin 2 RX、Pin 3 GND、Pin 4 TX），在 U-Boot 中断启动后 TFTP 加载 `*-initramfs-uImage.itb` 并执行 `bootm 0x44000000#config@mp02.1` 进入内存系统修复。

---

## 常用企业 802.1X（PEAP + EAP-GTC）配置示例

由于已内置完整 `wpad-openssl`，直接在 `/etc/config/wireless` 配置 STA 即可接入企业 802.1X Wi-Fi（示例为 5GHz `radio1`）：

```uci
config wifi-iface 'corp_sta'
	option device 'radio1'
	option network 'wwan'
	option mode 'sta'
	option ssid 'office-gx'
	option encryption 'wpa2'
	option eap_type 'peap'
	option auth 'GTC'
	option identity '你的账号'
	option password '你的密码'
	option scan_ssid '1'
```

> 如需校验服务器证书，补充 `option ca_cert '/etc/ssl/certs/corp-ca.pem'`；如需指定 PEAP 版本，可补充 `option peapver '0'` 或 `'1'`；如遇到老旧企业 RADIUS 仅支持旧版 TLS，可通过 `openssl` 配置或检查 `logread -e wpa_supplicant` 排查握手日志。

### 验证 NSS 硬件加速生效

```sh
# 查看 NSS 驱动与运行统计
nssinfo -a
# 查看可用内存
free -m
# 确认完整 wpad-openssl 已安装
apk info | grep wpad
```
