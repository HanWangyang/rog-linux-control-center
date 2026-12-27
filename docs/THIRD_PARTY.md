# 第三方素材与协议来源

ROG Linux Control Center 是独立社区项目，与华硕没有隶属关系，也未获得华硕官方背书。项目原创部分采用 [GPL-3.0-only](../LICENSE)，[版权说明](COPYRIGHT.md)列明适用范围。以下素材和上游项目各自保留原许可。

## 软件标识与硬件示意

应用菜单、Dock、托盘和标题栏默认使用项目绘制的[弯刃](../src/rog.svg)，项目作者的贡献适用 GPL-3.0-only。用户可选择有权使用的本地图片。软件不提供切换至厂商标志的预置选项，也不会下载图标。

背盖上的[眼形灯位](../src/lid-logo.svg)只用于机身预览。键盘上的 M5 图形、AURA 及设备型号用来对应实机。ASUS、ROG、AniMe Vision 等名称、商标及标志归相应权利人所有。设备标记的出现不表示厂商制作、授权或推荐本软件。本说明不构成对商标或第三方原始图形的权利授予。

[上游的许可和商标声明](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/README.md#license-and-trademarks)说明 asusctl 使用 MPL-2.0，并将品牌引用限定为硬件识别。本项目保留该项目的[许可文本](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/LICENSE)。[MPL 第 2.1、2.3 节](https://www.mozilla.org/en-US/MPL/2.0/)的授权以贡献者有权许可的范围为限，不提供一般性商标授权。未核实华硕对该图形另行授予公开分发权。再分发者应根据具体用途复核权利范围。

## 界面截图与演示

`docs/images/` 中的截图和动图来自本项目的 GTK 和 WebKitGTK 窗口。使用隔离配置、虚拟设备状态与示例文字。RGB 动图并排展示键盘、环绕灯带和背盖，点阵动图同步展示背盖与展开的灯珠视图。预设切换片段由两组预览接续播放。界面的原创部分适用 GPL-3.0-only，截图中的设备标记和第三方图形保留原有权利。截图只随源码和文档提供。

## 随包提供的第三方素材

| 文件 | 来源与改动 | 许可与声明 |
| --- | --- | --- |
| [lid-logo.svg](../src/lid-logo.svg) | 来自 [asusctl 6.5.0 的 rog-logo.svg](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/data/icons/scalable/rog-logo.svg)。宽高由 128pt 改为 128，填色由 #F2F2F2 改为 #FF3F52，补充来源和许可注释。图形路径未改。| 沿用上游项目的 [MPL 2.0](../src/MPL-2.0.txt) 声明。源码与安装包均附可编辑 SVG，安装后位于 /opt/rog-lighting/lid-logo.svg。上游原文件 SHA-256 为 `b3cc4f2f0ba871149afb211862a1a14f72d36a09075fca17ddbe34875db30ed8`。 |
| [pixel-font.js](../src/pixel-font.js) | TakWolf 与相关贡献者的 [Fusion Pixel Font 2026.11.10](https://github.com/TakWolf/fusion-pixel-font/releases/tag/2026.11.10) 简体中文等宽 BDF，转换成 8、10、12 像素定宽单元的位图数据。上游字体名称仅用于标明来源。 | 位图字库沿用 [SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/)。[完整版权与许可声明](../src/PIXEL-FONTS-OFL.txt) 同时内嵌于 JS，包含三个字库压缩包内的上游来源声明。 |

其他文字样式在运行时使用系统提供的 Noto 和 DejaVu 字体。桌面包不包含这些系统字体文件。

## 离线重建点阵字库

日常开发和构建直接使用仓库中的字库。核对字形来源时，从上述字体版本的发布页准备三个原始 ZIP 文件，放到同一目录。脚本使用 Python 标准库，只读取本地文件，按下表校验原始压缩包的 SHA-256。

| 文件 | SHA-256 |
| --- | --- |
| `fusion-pixel-font-8px-monospaced-bdf-v2026.11.10.zip` | `f4eb1511153c43019883bd4402457e52ba8ef2062a1445ad9d7cf8ab0e6c5dd3` |
| `fusion-pixel-font-10px-monospaced-bdf-v2026.11.10.zip` | `a6c58b0d23eb0e0dc011ab11c49974b9fccd069f22a89a49e889d205dbd4a2f3` |
| `fusion-pixel-font-12px-monospaced-bdf-v2026.11.10.zip` | `bbf8efa39f165dee5e52ed1c2ccc21f7d7d32dd6e536190cba55065220b2c0a5` |

在仓库根目录运行 源码包中的 `tools/rebuild_font.py`。以下示例假设原始压缩包在仓库旁的 `font-archives` 目录中。

```sh
python3 -IB tools/rebuild_font.py ../font-archives
```

默认在内存中重建 `pixel-font.js` 和 `PIXEL-FONTS-OFL.txt`，与仓库内容逐字节比较。校验通过后输出两份文件的摘要。要将重建结果单独写出，可加 `--output ../font-rebuilt`，目标目录必须尚不存在。

转换时保留字形的原始前进宽度，以 BDF 基线对齐像素，跳过超出单元的字形。记录按 Unicode 码位排序，表头包含码位和前进宽度，随后是按行排列的位图。对应的完整性测试见 源码包中的 `tests/typefaces.py`。

## 协议与设备布局参考

以下条目记录核对硬件行为时使用的上游版本及本项目中的对应实现。桌面包不包含这些上游项目的可执行程序或设备固件。

- **asusctl 6.5.0** 使用 [MPL 2.0](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/LICENSE)。[bridge.py](../src/bridge.py) 与 [effects.py](../src/effects.py) 参考了 [Aura 模式编号](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/rog-aura/src/builtin_modes.rs)和 [AniMe 数据布局](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/rog-anime/src/diagonal.rs)。[firmware.js](../src/firmware.js) 根据[动画枚举](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/rog-anime/src/usb.rs)与[配置默认值](https://github.com/OpenGamingCollective/asusctl/blob/ec09e7629da3e4081d9c342e7f323e30158cccfd/asusd/src/aura_anime/config.rs)绘制示意。设备实物的图形与节奏可能不同。
- **G-Helper** 使用 [GNU GPL 第 3 版](https://github.com/seerge/g-helper/blob/ddece35f5cb3b19b46ad88db1e06d3db036f511f/LICENSE)。[effects.py](../src/effects.py) 中的 `_key_positions` 参考 [Strix18Rows 的按键顺序](https://github.com/seerge/g-helper/blob/ddece35f5cb3b19b46ad88db1e06d3db036f511f/app/Peripherals/Keyboard/AuraKeyboardLayouts.cs#L229)，按本项目机身预览坐标计算灯位。`_BENDS` 的 12 个索引与 [Aura.cs 的 G835 灯带映射](https://github.com/seerge/g-helper/blob/ddece35f5cb3b19b46ad88db1e06d3db036f511f/app/USB/Aura.cs#L737)一致。[rog-lights.py](../src/rog-lights.py)、[bridge.py](../src/bridge.py) 和 [effects.py](../src/effects.py) 还参考了该文件中的分组与报文格式。
