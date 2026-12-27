<p align="center"><strong>简体中文</strong>　·　<a href="docs/README.en.md">English</a></p>

<h1 align="center">
  <img src="src/rog.svg" width="68" alt="" /><br />
  ROG 控制中心
</h1>

<p align="center">在 Linux 上调键盘和环绕灯带，让背盖播放点阵动画，选择合盖后睡眠或继续运行。</p>

<p align="center">
  <a href="https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1"><img alt="预发布版 1.24.3" src="docs/badges/preview.svg" /></a>
  <a href="docs/INSTALL.zh-CN.md"><img alt="实测主板 G835LW" src="docs/badges/board.svg" /></a>
  <a href="docs/INSTALL.zh-CN.md"><img alt="Ubuntu 24.04 LTS" src="docs/badges/ubuntu.svg" /></a>
  <a href="docs/INSTALL.zh-CN.md"><img alt="GNOME 桌面" src="docs/badges/desktop.svg" /></a>
  <a href="LICENSE"><img alt="GPL-3.0-only" src="docs/badges/license.svg" /></a>
</p>

<p align="center"><a href="https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.24.3-preview.1/rog-linux-control-center-1.24.3.deb"><strong>下载 Ubuntu 安装包 ↓</strong></a>　·　<a href="#功能一览">功能一览</a>　·　<a href="docs/INSTALL.zh-CN.md">安装指南</a>　·　<a href="docs/GUIDE.md">使用手册</a></p>

![霓虹彩虹波扫过键盘和环绕灯带，背盖徽标保持红色，点阵显示 LINUX](docs/images/lighting.gif)

**实测机型**　ROG 枪神 Strix SCAR 18（G835LW） · Ubuntu 24.04 LTS（amd64） · GNOME。其他主板目前仅可预览。

## 快速安装

[下载 1.24.3 预发布版 DEB](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.24.3-preview.1/rog-linux-control-center-1.24.3.deb)，在下载目录中右键选择「在终端打开」，运行一条命令。

```bash
sudo apt install ./rog-linux-control-center-1.24.3.deb
```

从应用菜单打开 **ROG 控制中心**，点机身上的灯区，选好效果再点「应用灯效」。首次控制设备才会申请灯控权限。只想看看界面，可以运行 `rogcc --preview`。

## 功能一览

[RGB 灯光](#rgb-灯光)　·　[AniMe 点阵](#anime-点阵)　·　[预设与托盘](#预设与托盘)　·　[电源与合盖](#电源与合盖)

### RGB 灯光

键盘和灯带可以一起跑彩虹波，背盖徽标单独保持红色。点选[任一灯区](docs/GUIDE.md#在同一页调整三处-rgb-灯光)，就能边调颜色、方向和速度，边看预览。

![RGB 灯光界面，键盘和灯带为彩虹波，背盖徽标为常亮](docs/images/rgb-zh.png)

**双翼开合 · 霓虹**　两束光从左右向中间合拢，再向外展开。调高「上下差速」，下排按键会抢先一步。

<p align="center"><img src="docs/images/wings.gif" width="100%" alt="粉紫色光带从键盘两侧合拢，再变成青蓝色向两侧展开" /></p>

**旋涡 · 落日**　橙红和紫色绕着键盘中心旋转。把中心移到方向键附近，光就会偏向右侧。

<p align="center"><img src="docs/images/vortex.gif" width="100%" alt="橙红、金色与紫色的光在键盘上旋转" /></p>

**星空 · 深海**　蓝绿色光点在不同按键上交替亮起，环绕灯带也会分段闪烁。

<p align="center"><img src="docs/images/stars.gif" width="100%" alt="蓝绿色光点在键盘的不同位置渐亮、淡出" /></p>

### AniMe 点阵

用 810 颗 LED 显示「开会中」、像素画或实时时钟。选个爱心，加上「流沙落下」，就能看到光点一层层堆出图案。

![背盖实物位置与点阵展开视图同步预览爱心流沙成形](docs/images/matrix-sand.gif)

把喜欢的内容加入[轮播列表](docs/GUIDE.md#点阵轮播)，为每项单独设置时长，再选顺序循环或随机播放。

![点阵轮播编辑器，文字、像素爱心、时钟和流沙文字分别设置时长](docs/images/matrix-zh.png)

<details>
<summary>用脚本在背盖显示 30 秒「开会中」</summary>

选择「AniMe 点阵 → 实时接口」并应用。用当前桌面账户运行下面的命令。

```bash
python3 /opt/rog-lighting/live.py text '开会中' --motion sand --ttl 30
```

应用其他点阵模式即可停止接收。更多用法见[实时接口文档](docs/LIVE.md)。

</details>

### 预设与托盘

把「极光 + 音符」和「星空 + 月亮」分别存成预设，固定到托盘后就能直接切换。

![两套预设演示，青柠色极光搭配音符，蓝色星空搭配月亮](docs/images/presets.gif)

[保存预设](docs/GUIDE.md#保存和切换预设)时可以只选部分灯区。比如「编程」只勾键盘和点阵，切换时灯带和徽标保持原样。

![编程预设只选中键盘和点阵，并勾选固定到托盘](docs/images/preset-zh.png)

### 电源与合盖

[接电和电池分开设置](docs/GUIDE.md#电源与合盖)。例如，接电时合盖自动锁屏，任务继续跑，背盖间歇显示「Zzz…」。用电池时，合盖就睡眠。

![浅色模式下，接电时合盖继续运行，使用电池时合盖睡眠](docs/images/power-zh.png)

> 合盖继续运行会耗电发热，请保持通风，装包前先挂起或关机。睡眠期间软件动画暂停，点阵可熄灭或播放设备自带动画。

*动图和截图来自桌面程序的预览界面，使用模拟设备数据。*

## 项目资料

[发布说明与源码](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1) · [源码构建](docs/INSTALL.zh-CN.md#build) · [升级](docs/INSTALL.zh-CN.md#upgrade) · [卸载](docs/INSTALL.zh-CN.md#uninstall) · [参与开发](CONTRIBUTING.md) · [私下报告安全问题](SECURITY.md)

ROG Linux Control Center 由社区独立开发，与华硕无隶属关系，未获官方背书。原创代码采用 [GPL-3.0-only](LICENSE)。设备示意图和点阵字库保留各自的许可声明，商标归相应权利人所有。[版权与许可](docs/COPYRIGHT.md) · [第三方来源](docs/THIRD_PARTY.md)
