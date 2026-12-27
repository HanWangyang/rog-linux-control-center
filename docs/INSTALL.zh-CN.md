# 安装 ROG 控制中心

[项目首页](../README.md) · [English](INSTALL.md) / 简体中文 · [升级](#upgrade) · [卸载](#uninstall)

**实机测试范围**　开发期间在 ROG Strix SCAR 18 **G835LW** 上验证过灯控、点阵轮播和合盖唤醒，系统为 Ubuntu 24.04 LTS（amd64）和 GNOME。其他主板或无法识别的机型仅可预览。

<a id="package" name="package"></a>

## 下载并安装

**[下载 1.25.0 正式版 DEB](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/rog-linux-control-center-1.25.0.deb)** · [发布说明](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.25.0)

在下载目录中右键选择「在终端打开」，运行下面这条命令。APT 会一并安装缺少的依赖。

```bash
sudo apt install ./rog-linux-control-center-1.25.0.deb
```

<details>
<summary>可选 · 安装前校验下载文件</summary>

将同一版本的 [SHA256SUMS](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/SHA256SUMS) 保存到 DEB 所在文件夹，运行以下命令。

```bash
sha256sum --check --strict --ignore-missing SHA256SUMS
```

找到 DEB 文件名，确认后面显示 `OK` 或「成功」。如果校验失败或结果里没有该文件，请暂停安装并重新下载。

</details>

<details>
<summary>怎么查看主板型号和系统架构？</summary>

```bash
cat /sys/class/dmi/id/board_name
dpkg --print-architecture
```

实测机型依次显示 `G835LW` 和 `amd64`。如果主板型号不匹配或无法识别，应用不会访问灯控设备或接管合盖。

</details>

<a id="first-run" name="first-run"></a>

## 首次使用

从应用菜单打开 **ROG 控制中心**，或以普通账户运行 `rogcc`。只想看看效果，可以运行 `rogcc --preview` 打开独立离线预览窗口，预设仅在该窗口内临时保留。

1. 在正常窗口中选择灯区和灯效。授权前就能预览和保存预设。
2. 点右下角的「应用」，核对灯区。默认勾选「为当前账户记住灯控授权」。只想本次使用就取消勾选，退出托盘后授权结束。
3. 点「授权并应用」，只在 Ubuntu 系统弹窗中输入密码。软件安装和灯控授权分别确认。

记住授权后，同一账户在本机活动桌面运行的其他程序也能调用这个受限的灯控助手。控制中心不保存密码。要撤销，进入 **设置 → 管理授权 → 撤销授权**，按系统提示认证。已保存的预设会保留。

**登录后自动恢复**　记住授权并应用一次灯效后，在 **设置 → 启动设置** 中同时打开「登录时启动托盘」和「恢复上次灯效」。全新安装时两项默认关闭。

<a id="upgrade" name="upgrade"></a>

## 升级

先从 **设置 → 备份与恢复** 导出设置。保存草稿后，在托盘菜单选择「退出控制中心」。只关闭窗口，托盘仍会运行。

直接安装新版 DEB，保留预设、合盖配置和灯控授权。请留好旧安装包，方便回退。旧版独立授权助手和迁移步骤见[打包说明](../packaging/README.md)。

<a id="uninstall" name="uninstall"></a>

## 卸载

先在启动设置里关闭「登录时启动托盘」并保存，以移除个人登录入口。从托盘退出控制中心，再执行以下命令。

```bash
sudo apt purge rog-linux-control-center
```

卸载会移除应用、专用 AppArmor 规则和应用内创建的灯控授权。个人设置、预设和自定义图标会保留。若之前单独安装过旧授权包 `local-rog-lighting-access`，请按[独立授权包说明](../packaging/README.md#灯控授权包)另行处理。

<a id="build" name="build"></a>

## 可选方式 · 从源码构建

在有写入权限的目录打开终端，安装构建工具并下载 1.25.0 源码。也可以用[同版本源码 ZIP](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/rog-linux-control-center-1.25.0.zip) 代替 Git 克隆，解压后进入 `rog-linux-control-center` 目录。

```bash
sudo apt update
sudo apt install git build-essential python3.12-dev apparmor desktop-file-utils
git clone --depth 1 --branch v1.25.0 https://github.com/HanWangyang/rog-linux-control-center.git
cd rog-linux-control-center
```

使用普通账户在本机构建并检查安装包。这两条命令无需 `sudo`。

```bash
/usr/bin/python3 -IB packaging/build.py ../rog-linux-control-center.deb
/usr/bin/python3 -IB packaging/check.py ../rog-linux-control-center.deb ..
```

检查显示 `PASS` 后再安装。

```bash
sudo apt install ../rog-linux-control-center.deb
```

[接下来，打开控制中心 →](#first-run)

<a id="help" name="help"></a>

## 常见问题

| 现象 | 先检查这里 |
| --- | --- |
| 只能预览，或部分灯区不可用 | 确认启动时没有加 `--preview`，再到「设置 → 设备详情」查看型号和已识别的接口。 |
| 找不到托盘图标 | 检查 GNOME 的 Ubuntu AppIndicators 扩展是否启用。运行 `rogcc` 可重新打开窗口。 |
| 安装时提示已有文件，拒绝覆盖 | 先停下，运行 `dpkg-query -S /报错中的文件路径` 核对文件归属，避免强制覆盖。 |

[私下报告安全问题](../SECURITY.md) · [使用手册](GUIDE.md)
