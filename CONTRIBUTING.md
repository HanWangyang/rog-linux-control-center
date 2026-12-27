# 参与开发 ROG Linux Control Center

仓库和桌面包使用 `rog-linux-control-center`，中文界面使用「ROG 控制中心」。命令入口为 `rogcc`。

## 目录

- `src/` 包含 GTK 程序、WebKitGTK 界面、灯效引擎和硬件接口。
- `docs/` 包含安装与使用指南、实时接口、许可说明和预发布检查表。
- `packaging/` 构建桌面包和独立权限助手。安装后运行文件仍在 `/opt/rog-lighting` 下。
- `tests/` 包含独立回归测试。`tools/` 提供测试、字库重建、隐私扫描和发布工具。

## 贡献许可

提交原创代码、测试或文档前，请确认你有权按 [GPL-3.0-only](docs/COPYRIGHT.md) 提供这些内容。引入外部素材时，保留原版权声明和许可，记录来源、版本与修改，并核实分发条件。

[REUSE.toml](REUSE.toml) 记录文件许可。请在干净的源码目录运行 `/usr/bin/python3 -IB packaging/licenses.py`。新文件需有唯一匹配项。新增第三方文件时同步维护 [来源清单](docs/THIRD_PARTY.md) 与打包检查。既有助手会核对 `access.py` 列出的文件摘要，给这些文件补注释也会改变摘要。仅更新许可信息时请使用集中声明。

## 本地回归

以普通用户在源码目录执行。测试脚本会自动发现 `tests/*.py`，无需维护测试清单。

```bash
/usr/bin/python3 -IB tools/test.py
```

常用选项

```bash
/usr/bin/python3 -IB tools/test.py --list
/usr/bin/python3 -IB tools/test.py power_login ring
/usr/bin/python3 -IB tools/test.py -j 3
```

默认逐个运行。并行会同时启动多个虚拟桌面，排查超时或资源占用时建议单独重跑该组。每组限时 130 秒，超时或出错会输出该组日志，全部结束后返回非零退出码。

### 环境

在 Ubuntu 24.04 amd64 上准备以下软件包。系统 Python 需要能够加载 GTK 4、WebKitGTK 6 及 D-Bus 绑定。

- 运行和渲染需要 `python3`、`python3-gi`、`python3-dbus`、`gir1.2-gtk-4.0`、`gir1.2-webkit-6.0`、`python3-pil`、`librsvg2-common`、`fonts-noto-cjk`、`fonts-dejavu-core`、`tzdata`。
- 桌面测试需要 `xvfb`、`xauth`、`dbus-daemon`。使用本地解压的 Xvfb 时，请将含有 `xvfb-run` 和 `Xvfb` 的目录加入 `PATH`。
- JavaScript 结果比对需要 `nodejs`，请确认 `node` 在 `PATH` 中。授权助手测试还需要 `build-essential` 和 `dpkg`。

每组测试使用独立的临时主目录、XDG 目录、Xvfb 显示器和 D-Bus 会话。系统总线地址指向不存在的临时套接字。测试可以在没有登录桌面的环境运行。浏览器和实时接口测试会使用本机回环地址或临时套接字。

## 新增测试

- 每份 `tests/*.py` 均为可独立执行的测试，失败时以非零状态退出。模拟设备读写、认证、锁屏和睡眠等操作。上述桌面隔离无法限制测试脚本自身的文件和设备访问。
- 对持久化设置的改动，覆盖旧文件读取、输入异常和写入失败时的数据保留。改变预览或灯效计算时，核对界面与设备输出是否一致。
- 将实机验证单独记录，注明机型、系统、供电状态、操作和结果。请勿在自动化回归中触发真实电源操作。

## 升级兼容性

修改安装路径、桌面入口或设置格式时，先检查现有用户能否直接升级。安装目录 `/opt/rog-lighting`、配置目录 `$XDG_CONFIG_HOME/rog-lighting`、D-Bus 标识、实时接口路径和备份格式 `rog-lighting.settings` 都有旧版调用方。请保留旧版自启动模板的识别测试。

改动桌面包时，用原版和新版 DEB 运行[改名升级检查](packaging/README.md#构建和检查)，确认旧包的文件可由新包接管。

## 提交前

检查改动范围，运行相关回归。发布前运行完整测试和[安装包检查](packaging/README.md)。业务修改与对应测试一起提交，并在用户可见行为改变时同步说明文档。

更新截图前请用隔离账户和演示数据，检查完整画面及图像元数据。只有人工复核的 PNG 和 GIF 才能按完整路径与 SHA-256 加入 `tools/check_public.py` 的 `SCREENSHOTS`，请保留旧哈希以便历史扫描。不要放入真实设备日志或个人授权窗口。

提交前请排除设备标识、个人文件路径、配置备份、固件和绑定个人账户的授权包。报告问题时只附复现所需的最少信息，日志与截图先脱敏。

发现授权绕过、设备误写或个人数据泄露风险时，请先[私下报告安全问题](SECURITY.md#私下报告安全问题)。修复细节与复现用例请在私密报告内与维护者协调后再公开。

## 发布准备

完整验证步骤见[本地候选构建](docs/RELEASE.md)。离线检查使用 Git、Ubuntu 24.04 上的 Python 3.12、开发头文件、AppArmor 工具及 desktop-file-utils。测试套件中的隐私检查会在临时目录创建独立 Git 仓库，无需个人 Git 身份或联网。字库无需每次构建时重新下载，来源核对见[第三方说明](docs/THIRD_PARTY.md)。
