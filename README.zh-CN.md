<p align="center"><a href="README.md">English</a>　·　<strong>简体中文</strong></p>

<h1 align="center">
  <img src="src/rog.svg" width="72" alt="" /><br />
  ROG 控制中心
</h1>

<p align="center">在 Linux 上调整键盘和灯带、编排背盖点阵，决定合盖后电脑怎么运行。</p>

<p align="center">
  <a href="https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1"><img alt="Preview 1.24.3" src="https://img.shields.io/badge/Preview-1.24.3-dc3450?style=flat" /></a>
  <a href="docs/INSTALL.zh-CN.md"><img alt="Board G835LW" src="https://img.shields.io/badge/Board-G835LW-6256ba?style=flat" /></a>
  <a href="docs/INSTALL.zh-CN.md"><img alt="Ubuntu 24.04 LTS" src="https://img.shields.io/badge/Ubuntu-24.04_LTS-d3542b?style=flat" /></a>
  <a href="docs/INSTALL.zh-CN.md"><img alt="Desktop GNOME" src="https://img.shields.io/badge/Desktop-GNOME-306cb4?style=flat" /></a>
  <a href="LICENSE"><img alt="License GPLv3 only" src="https://img.shields.io/badge/License-GPLv3_only-167967?style=flat" /></a>
</p>

<p align="center"><a href="https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1"><strong>下载预发布版</strong></a>　·　<a href="docs/INSTALL.zh-CN.md"><strong>安装指南</strong></a>　·　<a href="docs/GUIDE.md"><strong>使用手册</strong></a>　·　<a href="CHANGELOG.md"><strong>更新记录</strong></a></p>

![键盘和灯带上的霓虹彩虹波，背盖徽标为红色，点阵显示 LINUX](docs/images/lighting.gif)

**实测机型**　ROG 枪神 Strix SCAR 18 **G835LW**，Ubuntu 24.04 LTS（amd64），GNOME 桌面。其他主板型号目前仅可预览。本项目由社区独立开发，与华硕无隶属关系，未获官方背书。

## 快速开始

1. 打开 [1.24.3 预发布版](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1)，在 **Assets** 里把 `.deb` 和 `SHA256SUMS` 下载到同一个文件夹。
2. 按[安装指南](docs/INSTALL.zh-CN.md#package)校验并安装。从应用菜单打开「ROG 控制中心」，或运行 `rogcc`。
3. 直接点机身上的灯区，选一个效果，满意后点「应用灯效」。首次写入设备时才申请灯控权限，授权前也可以预览和保存预设。

只想试试界面？安装后运行 `rogcc --preview`，不会改动硬件，预设也只在本次预览中有效。

## 功能一览

| RGB 灯光 | AniMe 点阵 |
| :--- | :--- |
| [![键盘与环绕灯带播放霓虹彩虹波，背盖徽标保持红色常亮](docs/images/rgb-zh.png)](docs/images/rgb-zh.png) | [![810 颗灯珠组成像素爱心，轮播列表中四项内容分别计时](docs/images/matrix-zh.png)](docs/images/matrix-zh.png) |
| [分别设置键盘、环绕灯带和背盖徽标](docs/GUIDE.md#在同一页调整三处-rgb-灯光)，实时预览颜色、方向和速度。 | 把文字、像素画和时钟排进[轮播列表](docs/GUIDE.md#点阵轮播)，每项单独计时，顺序或随机播放。 |
| **预设与托盘** | **电源与合盖** |
| [![编程预设仅保存键盘和点阵，并固定到托盘](docs/images/preset-zh.png)](docs/images/preset-zh.png) | [![浅色界面分别设置接通电源和使用电池时的合盖动作](docs/images/power-zh.png)](docs/images/power-zh.png) |
| 只勾选键盘和点阵，保存为「编程」并[固定到托盘](docs/GUIDE.md#保存和切换预设)。切换时，灯带和徽标保持原样。 | 接电时合盖继续跑任务，用电池时合盖睡眠。[两套配置](docs/GUIDE.md#电源与合盖)独立保存。 |

*点击截图可看大图。动图和截图取自实际桌面界面，使用模拟设备数据。*

> **合盖提醒**　「合盖继续运行」会锁屏，电脑仍会耗电发热。请保持通风，装包前先挂起或关机。真正挂起后软件动画暂停，点阵可熄灭或播放设备自带动画。

<details>
<summary><strong>用脚本向背盖发送一条状态</strong></summary>

在「AniMe 点阵」选择「实时接口」并应用。用当前桌面账户运行下面的命令，背盖会显示 30 秒「开会中」。

```bash
python3 /opt/rog-lighting/live.py text '开会中' --motion sand --ttl 30
```

切换到其他点阵模式并应用，即可停止接收。更多示例见[实时接口文档](docs/LIVE.md)。

</details>

## 项目资料

[源码构建](docs/INSTALL.zh-CN.md#build) · [升级](docs/INSTALL.zh-CN.md#upgrade) · [卸载](docs/INSTALL.zh-CN.md#uninstall) · [参与开发](CONTRIBUTING.md) · [私下报告安全问题](SECURITY.md)

项目原创代码采用 [GPL-3.0-only](LICENSE)。设备示意图和点阵字库保留各自的许可声明，商标归相应权利人所有。[版权与许可](docs/COPYRIGHT.md) · [第三方来源](docs/THIRD_PARTY.md)
