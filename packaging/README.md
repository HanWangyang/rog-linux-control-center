# ROG Linux Control Center · 打包与迁移

首次安装请看[简体中文指南](../docs/INSTALL.zh-CN.md)或 [English guide](../docs/INSTALL.md)。下文介绍 1.24.3 版 Ubuntu 24.04 amd64 桌面包的构建、校验和旧版迁移。所有命令从仓库根目录执行，示例将本地构建的安装包放在仓库上一级目录。

**从旧版升级时，请勿先卸载旧包。** 直接[安装桌面包](#安装更新和卸载)。新包通过 `Replaces` 接管 `local-rog-lighting` 的原有文件，避免卸载时清除应用内授权。保留预设、图钉、合盖设置、登录恢复和已安装的独立免密助手。

应用沿用 `/opt/rog-lighting`、`$XDG_CONFIG_HOME/rog-lighting`（默认 `~/.config/rog-lighting`）、D-Bus 标识、[实时接口](../docs/LIVE.md)路径和备份格式 `rog-lighting.settings`。无需移动配置文件。

## 应用内授权

安装时的系统认证只用于安装程序。没有现成授权时，可以先预览并保存预设。首次点「应用灯效」时，默认勾选「为当前账户记住灯控授权」。取消勾选则只授权本次会话，从托盘退出即结束。点「授权并应用」，在 Ubuntu 系统窗口中认证。首次授权仅应用确认的范围，不触发其他灯效的恢复。

持久授权只允许本机活动桌面上的当前账户调用固定灯控助手。同一账户下的其他程序也可以调用它。助手以管理员权限打开匹配设备后降权，控制中心不保存密码，不授予任意命令的管理员权限。要撤销，请点「免密已连接」或从「设备详情 → 管理授权」进入，点击「撤销授权」并在 Ubuntu 认证。源码运行和旧浏览器模式不提供持久授权管理。

## 灯控授权包

独立授权包 `local-rog-lighting-access`（文件名 `rog-lighting-access.deb`）绑定构建者的账户名和用户编号，**请勿随通用桌面包分发**。使用应用内授权或已安装 0.9.6 或 0.9.7 助手的用户只需更新桌面包。0.9.7 为本机构建补齐许可文件。早于 0.9.6 的独立授权包需同步更新，以原桌面账户执行 `/usr/bin/python3 -I -B packaging/build_access.py ../rog-lighting-access.deb` 后将两个包一起安装。既有授权范围保持不变。

旧授权由包管理器管理。若要撤销，请保存草稿，从托盘退出控制中心，单独移除旧授权包。若要改用应用内授权，重新打开后在首次应用时选择记住授权。

```bash
/usr/bin/pkexec --disable-internal-agent /usr/bin/dpkg --remove local-rog-lighting-access
```

## 独立桌面包

桌面包包含 GTK 4 独立窗口和 WebKitGTK 6 内嵌界面。关闭窗口后后台继续播放，打开窗口时才需要加载界面。系统菜单和源码中的 `src/启动控制中心.sh` 只启动已安装的桌面应用。应用沿用当前用户的预设、上次应用的灯效和登录设置。整机预设、托盘快捷操作和临时熄灯复用已有的灯控授权。

[构建脚本](build.py)收集 `src/` 中的应用代码、专用启动程序、桌面菜单、图标、灯控助手、Polkit 操作定义和一条 AppArmor 规则。启动程序在普通用户权限下运行，只接受无参数启动或 `--preview`。它嵌入系统 Python 3.12，以隔离模式执行固定的 `/opt/rog-lighting/app.py`。

[Ubuntu 对非特权用户命名空间的说明](https://documentation.ubuntu.com/release-notes/24.04/#unprivileged-user-namespace-restrictions)解释了部分桌面应用需要专用权限的原因。安装包在 `/etc/apparmor.d/local.rog.Lighting` 中仅匹配 `/opt/rog-lighting/roglighting`，允许 WebKitGTK 为应用创建沙箱。安装过程保留全局设置，不改系统 Python 的配置，不添加常驻系统服务。只有用户选择记住并认证后，助手才会写入该账户的免密规则。

### 启动与恢复

桌面版在 **设置 → 启动设置** 分别管理「登录时启动托盘」和「恢复上次灯效」。只启用托盘时，合盖管理照常运行，登录不申请灯控授权。两项同时启用时，通过已有免密授权在后台恢复灯效。只启用恢复时，在打开应用时恢复。新安装默认两项都关闭。实时接口须手动开启。

升级前可从 **设置 → 备份与恢复** 导出 JSON。若启用了仅托盘模式，回退到 1.17.0 或更早版本之前，请先关闭「登录时启动托盘」或同时打开两个开关。旧版本无法识别新的 `tray` 值。原有三种配置继续兼容。

托盘图标依赖 GNOME 的 Ubuntu AppIndicators 扩展和 D-Bus 用户会话。X11 下新窗口在主屏可用区域中间略偏上，原生 Wayland 下由桌面决定位置。详见[使用说明](../docs/GUIDE.md)和[本机点阵接口](../docs/LIVE.md)。

### 构建和检查

依赖 Ubuntu 24.04 amd64 的系统 Python、Python 3.12 开发头文件、GCC、dpkg、desktop-file-utils 和 AppArmor。以普通用户执行以下命令。检查过程在指定临时目录解包，模拟安装脚本，不加载内核规则、不启动桌面窗口、不访问灯控设备。

```bash
/usr/bin/python3 -I -B packaging/build.py ../rog-linux-control-center.deb
/usr/bin/python3 -I -B packaging/check.py ../rog-linux-control-center.deb ..
/usr/bin/python3 -IB packaging/check_lifecycle.py ../rog-linux-control-center.deb
```

最后一项检查在临时目录使用独立 dpkg 数据库，只重建并安装数据文件，不执行包内程序或维护脚本。请另外按[验收清单](../docs/RELEASE.md)验证真实桌面。

安装后可在 `/usr/share/doc/rog-linux-control-center/copyright` 查看版权说明。完整许可和第三方来源位于 `/opt/rog-lighting/`。对外提供下载时请使用[成对构建的安装包和对应源码](../docs/RELEASE.md)。

如需验证改名升级，将以下命令的第一个参数换成 `local-rog-lighting` 1.18.0 的原始 DEB 文件路径。脚本从两份安装包读取文件清单和包关系，在临时目录用模拟文件和独立的 dpkg 数据库验证升级、重复安装、菜单唯一性及旧助手和授权规则的保留情况。

```bash
/usr/bin/python3 -IB packaging/check_rename.py ../rog-lighting.deb ../rog-linux-control-center.deb
```

### 安装、更新和卸载

保存草稿，关闭旧版窗口，从托盘退出。核对安装包的来源和内容，在普通桌面终端选择以下一种安装方式，根据系统提示认证。升级时保留已有授权、预设和启动记录。

推荐使用 APT 安装上一步构建的包，以便一并安装缺少的依赖。使用预发布的 DEB 时，请按[下载与校验步骤](../docs/INSTALL.zh-CN.md#package)操作。

```bash
sudo apt install ../rog-linux-control-center.deb
```

系统已具备全部依赖时，也可以在带认证代理的桌面会话中使用系统弹窗安装。

```bash
/usr/bin/pkexec --disable-internal-agent /usr/bin/dpkg --install "$(realpath ../rog-linux-control-center.deb)"
```

旧桌面版的自启动入口在下次登录时自动更名。希望立即更新时，以普通用户运行 `/usr/bin/python3 -IB /opt/rog-lighting/startup.py --migrate`。

从旧浏览器版升级时，请先保留旧源码与入口备份，安装新版桌面包，再将对应源码解压到原仓库路径。以普通用户执行以下命令，迁移菜单和登录入口。脚本只处理匹配的旧入口。若提示路径不符或同名入口被占用，请保留原文件，核对其中的 `Exec` 和 `Icon` 路径。

```bash
/usr/bin/python3 -I -B src/menu.py add
/usr/bin/python3 -I -B src/startup.py --migrate
```

应用菜单中选择「ROG 控制中心」，或运行 `/usr/bin/rogcc`。仅查看预览可运行 `rogcc --preview`。如需自动恢复灯效，请启用免密授权，并在「启动设置」中打开「登录时启动托盘」和「恢复上次灯效」。

更新时可用对应版本的完整安装包重复执行安装命令。安装脚本会拒绝覆盖非本软件的同名目录、配置或被修改的安装文件。

卸载会移除应用创建的账户授权、系统菜单和专用 AppArmor 规则。个人预设、自定义应用图标和合盖偏好保留，下次重装仍需重新授权。单独安装的旧授权包由包管理器独立管理，不随桌面包卸载。

如要一并移除本账户的登录入口，先在「启动设置」中关闭「登录时启动托盘」并保存。1.21.1 起新保存的入口包含 `TryExec`，卸载后桌面会跳过不存在的启动器。旧的同名入口会保留原内容，首次重新保存或显式迁移后生效。关闭窗口并从托盘退出，再运行以下命令。

```bash
/usr/bin/pkexec --disable-internal-agent /usr/bin/dpkg --purge rog-linux-control-center
```

### 旧版本兼容性

1.12.2 及更早版本不识别带图标或手绘的合盖配置。若要降级，请先备份 power.json，并恢复与旧版本兼容的副本。1.11.0 及更早版本不识别带逐项秒数的新轮播，若需降级，请保留升级前的 presets.json 和 startup.json。1.10.0 及更早版本无法读取含局部 RGB 预设的预设库。若需回退，请先备份当前预设库，再恢复与旧版本兼容的备份。1.9.0 最多支持固定 3 个预设。

### 重复构建

可用 `/usr/bin/python3 -IB packaging/check_reproducible.py --compare ../rog-linux-control-center.deb` 核对同一源码在不同目录的构建结果。省略 `--compare` 时只比较两次新构建。默认固定构建时间为 1767225600，若指定 `SOURCE_DATE_EPOCH`，比较时请使用相同值。跨 GCC、dpkg 或系统库版本的结果可能不同。

包含源码扫描和所有回归的完整步骤见[候选版本检查](../docs/RELEASE.md)。
