# ROG 控制中心 · 本机点阵实时接口

从安装目录 `/opt/rog-lighting` 运行以下命令。使用源码时，请先进入仓库中的 `src/` 目录。

**发送一条设置就能播放完整动效。** 例如，发送一次「开会中」，同时指定字体、字号、排版、流沙方向、落点顺序、速度、反色、亮度和持续时间。控制中心会在本地生成动画。音柱和自定义逐帧动画才需要连续发送数据。

**在轮播中使用接口**　选中「实时接口」并确认应用轮播后，只有播放到这一项时才接受推送。每次进入先显示北京时间，切到其他项即关闭接口，旧消息不会带入下一轮。可用 `python3 live.py status` 检查当前是否可用。外部消息只能更新本项的点阵内容，不能重排轮播、延长间隔或开启其他设备。自动恢复会跳过实时接口。

## 一键复制给 Agent

进入「AniMe 点阵 → 实时接口」，点击「复制给 Agent」，再粘贴给要接入点阵的 Agent。完整说明包含七类消息各一条示例、参数范围、命令行和 Python 接入方法、点阵坐标与推送限制。安装版仅附带固定目录 `/opt/rog-lighting`。源码版和独立 HTML 预览给出目录查找提示，不复制个人路径。不会复制当前草稿、历史推送和会话凭据。复制不会发送命令。

## 从界面复制一条 JSON

1. 在点阵页调整文字、图标、时钟、光带或逐点图案，点「导出当前设置 → 复制 JSON」取得当前草稿。也可以打开「实时接口 → 接口示例」，点选任一推送类型，展开「参数说明与调用方法」查看细节。「复制 JSON」只复制选中的一条。若浏览器阻止复制，按 Ctrl+C 复制已选中的内容。
2. 在源码仓库的 `src/` 目录或安装目录 `/opt/rog-lighting` 打开终端。可先运行下面三条离线命令，无需解锁设备。
3. 要显示到背盖，选 **AniMe 点阵 → 实时接口 → 应用灯效**。已连接时点「确认应用」。首次授权时点「授权并应用」并在 Ubuntu 窗口中认证。已安装的桌面版可选择是否记住授权。看到带秒的北京时间后，可直接关闭窗口，保留托盘后台。

### 离线查询与检查

`schema` 输出第 3 版能力表（`version` 为 3），列出所有模式和参数范围，`map` 输出 810 颗灯珠的编号与坐标，`check` 从标准输入读取一条 JSON，返回校验后的配置和有效期。三条命令都不会改动灯光。

```bash
python3 live.py schema
python3 live.py map
printf '%s\n' '{"mode":"text","text":"开会中","face":"pixel","size":"large","layout":"diagonal","lines":1,"motion":"sand","axis":"physical","sandOrder":"height","rate":80,"invert":true,"brightness":2,"ttl":30}' | python3 live.py check
```

### 发送到背盖

运行 `status`，看到 `"active": true` 后，把相同的 JSON 传给 `send`。下面的例子让白色背景竖直下落，从背盖最低处向上填充，形成暗字，30 秒后恢复时钟。

```bash
python3 live.py status
printf '%s\n' '{"mode":"text","text":"开会中","face":"pixel","size":"large","layout":"diagonal","lines":1,"motion":"sand","axis":"physical","sandOrder":"height","rate":80,"invert":true,"brightness":2,"ttl":30}' | python3 live.py send
```

也可以直接通过命令行发送同一效果。

```bash
python3 live.py text '开会中' --face pixel --size large --layout diagonal --lines 1 --motion sand --axis physical --sand-order height --rate 80 --invert --brightness 2 --ttl 30
```

## 可以推送哪些内容

每条消息提供一种 `mode`。每次成功推送都会替换上一条内容，请在一条消息内带齐需要保留的设置。只接受白色点阵内容，不控制 RGB、固件或电源策略。

| JSON 的 `mode` | 必填内容 | 可选设置 |
| --- | --- | --- |
| `text` 文字 | `text` | `layout`、`lines`、`face`、`size`、`motion`、`axis`、`sandOrder`、`rate`、`invert`、`timing` |
| `icon` 图标 | `icon` | `motion`、`axis`、`sandOrder`、`rate`、`invert` |
| `clock` 实时时钟 | 无 | `timezone`、`face`、`size`、`layout`、`seconds`、`timing` |
| `scroll` 流动条纹 | 无 | `direction`、`angle`、`width`、`gap`、`floor`、`peak`、`rate` |
| `alternate` 对向光带 | 无 | 与流动条纹相同 |
| `levels` 音柱 | `levels` 的 16 个灰度值 | 通用设置 |
| `custom` 逐点绘制 | `pixels` 或 `points`，二选一 | 通用设置 |

**所有模式都支持两项通用设置**。数值请用整数，开关请用 JSON 的 `true` 和 `false`。除 `mode` 和内容本身外，命令行的选项通常与 JSON 字段同名，例如 `--brightness 2`。

- `brightness` 为 1、2、3 档整体亮度。只影响本次推送。省略时沿用在界面启用实时接口时选择的档位。
- `ttl` 为 0 至 86400 秒。省略或填 0 会保持到下一条推送或退出接口。指定正数后，若期间没有更新，到期自动回到带秒的北京时间。可随时发送 `python3 live.py clock --seconds` 提前结束。

## 文字和图标

`text` 接受 1 至 60 个字符，最多换行一次。斜排 `diagonal` 为默认值，也支持横排 `horizontal` 和竖排 `vertical`。`lines` 可为 1 或 2，竖排时对应列数。含换行符时默认双行，显式指定行数时应为 2。

| 文字参数 | 取值 | 接口默认值 |
| --- | --- | --- |
| `face` | `classic` 原版、`pixel` 点阵、`light` 细体 | `classic` |
| `size` | `small` 小号、`medium` 中号、`large` 大号 | `large` |

界面新建文字默认点阵大号。要从接口得到同样的字形，请带上 `--face pixel --size large`。旧预设和省略字体、字号的实时消息沿用原版大号。非滚动动效整句排版，字号会按可用空间缩小，长句可选择滚动。

图标名称为 `heart` 爱心、`coffee` 咖啡、`game` 游戏、`smile` 笑脸、`bolt` 闪电、`music` 音符、`car` 汽车、`moon` 月亮。

| `motion` | 动效 |
| --- | --- |
| `still` | 静止 |
| `scroll` | 文字或图标滚动。竖排文字纵向滚动。与 `"mode":"scroll"` 的流动条纹分开使用。 |
| `type` | 文字逐字出现，图标逐列显现 |
| `rise` | 从底部向上堆叠 |
| `sand` | 流沙分批落下，`sandOrder` 选择落点顺序 |
| `bounce` | 整句回弹时保持字形，图标触边时略微压缩 |
| `pulse` | 呼吸 |
| `arrows` | 箭头追光，仅限图标 |

- 仅在 `motion` 为 `rise` 或 `sand` 时可带 `axis`。默认 `strip` 沿斜带，`physical` 按背盖实际方向竖直移动。这个选项独立于文字排版。
- `invert` 为布尔值，默认关闭。打开后背景亮、字或图标暗。流沙、堆叠及逐字出现会逐渐点亮白色背景。
- `rate` 为 0 至 200。0 表示静止，100 是 1.00 倍，200 是 2.00 倍。显式选择动态效果时默认 100。省略动效和速度时，文字按长度选择静止或滚动，图标沿用旧版箭头追光。要与界面新建图标一致，可指定 `--motion bounce`。

### 流沙的落点顺序

仅 `"motion":"sand"` 可带 `sandOrder`。命令行参数写作 `--sand-order`。落点顺序和 `axis` 独立，三种顺序都能搭配沿斜带或物理竖直两种下落方向。

| `sandOrder` | 界面选项 | 落点顺序 |
| --- | --- | --- |
| `sweep` | 从左到右 | 从左侧分批落稳，逐渐铺到右侧。省略此字段时沿用这个顺序。 |
| `rows` | 各字同步 / 逐行同步 / 整行逐层 | 正常文字从每个字的最低一行同步往上填。图标按图案从底到顶逐行同步落稳，反色模式按整个背景逐层填入。 |
| `height` | 背盖高度 | 按背盖上灯珠的物理高度从低到高填。斜排 `Coding` 时，右下方的 `g` 先落稳。 |

保持方向为物理竖直，分别运行下面两条命令，观察每个字母的底部何时落稳。

```bash
python3 live.py text 'Coding' --face pixel --motion sand --axis physical --sand-order rows --rate 60
python3 live.py text 'Coding' --face pixel --motion sand --axis physical --sand-order height --rate 60
python3 live.py icon coffee --motion sand --axis physical --sand-order rows --rate 60
```

### 其他文字和图标示例

以下命令每次选一条运行，双行文字示例使用 Bash 的换行写法。

```bash
python3 live.py text 'Coding' --face light --size medium --motion type --invert --rate 120
python3 live.py text $'MEET\nBUSY' --lines 2 --layout diagonal --motion still
python3 live.py text '正在开会，稍后回复' --layout diagonal --face pixel --motion scroll --rate 60
python3 live.py icon heart --motion rise --axis strip --brightness 1 --ttl 15
python3 live.py icon coffee --motion bounce --ttl 60
```

## 文字与时钟的间歇显示

仅 `text` 和 `clock` 支持可选对象 `timing`，省略时持续显示。提供时请填齐三项，`intermittent` 为布尔值，`interval` 为 10、30 或 60 秒，`duration` 是从 1 到周期减 1 的整数秒。每次亮起时文字动效重新播放，时钟读取当前时间。消息有效期 `ttl` 包含熄灭时间。

```json
{"mode":"clock","seconds":true,"timing":{"intermittent":true,"interval":30,"duration":3}}
```

## 实时时钟

时钟默认显示北京时间（UTC+8，24 小时制）。用 `"timezone":"local"` 跟随电脑时区，也可填写 `UTC` 或 IANA 名称，例如 `Europe/London`。按城市选择时会自动跟随夏令时。省略该字段、刚开启接口或推送到期时显示北京时间。默认只显示时分，用 `"seconds": true` 或 `--seconds` 显示秒数。时钟的 `face` 可选 `clean` 简洁、`digital` 数码管、`bold` 粗体，`size` 可选 `small`、`large`，`layout` 可选 `diagonal`、`horizontal`。默认简洁、大号、斜排。

```bash
python3 live.py clock --timezone local --seconds
python3 live.py clock --timezone America/New_York
```

```bash
python3 live.py clock --seconds --face clean --size large
python3 live.py clock --face digital --size small --layout horizontal
```

## 流动条纹与对向光带

`scroll` 让条纹同向移动。`alternate` 沿点阵展开图的中线镜像。角度和方向以展开图为准，背盖上的灯带本身有倾角。

| 参数 | 取值 | 接口默认值 |
| --- | --- | --- |
| `direction` | `right` 向右或向外，`left` 向左或向内。90° 时分别向下与向上 | `right` |
| `angle` | 0 至 180 度，0° 和 180° 为竖条，90° 为横条 | 0 |
| `width` | 1 至 24 列，按亮暗中间值处的宽度计算 | 8 |
| `gap` | 0 为自动间隔，1 至 48 指定相邻两条亮纹之间的暗部宽度，单位为列 | 0 |
| `floor` | 暗部灰度 0 至 254，必须低于 `peak` | 0 |
| `peak` | 亮部灰度 1 至 255 | 225 |
| `rate` | 25 至 200，每秒 0.25 至 2.00 个周期 | 40 |

用 `--gap` 调疏密。手动设置时，沿垂直于条纹的方向，每隔 `width + gap` 列重复一次。宽度 3 列、间隔 5 列时，相邻条纹的中心相距 8 列。调小间隔能同时显示更多条纹，`floor` 只控制其间的灰度。点阵两端变窄，实际可见条数会随倾角和移动位置变化。间隔大、倾角接近 90° 时，亮条可能短暂移出显示区。要沿用旧版自动间隔，可省略 `gap` 或填 0。

第一条命令让多条光带从两侧向内汇聚。第二条让条纹同向流动。最后一条使用自动间隔。

```bash
python3 live.py alternate --direction left --angle 45 --width 3 --gap 5 --rate 80
python3 live.py scroll --direction left --angle 35 --width 5 --gap 4 --floor 16 --peak 220 --rate 70 --brightness 2
python3 live.py alternate --direction right --angle 0 --width 8 --gap 0 --floor 0 --peak 255 --rate 50 --ttl 20
```

## 任意一颗灯与完整画面

`python3 live.py map` 输出 JSON，`leds` 列表里的每项都有 `id` 灯号、背盖坐标 `x,y` 和展开图坐标 `u,d`。面对背盖时，`x` 向右、`y` 向下，灯珠错行排列。灯号从 **1** 开始，数组下标从 **0** 开始。

**每条 `custom` 消息都替换整帧，未指定的灯会熄灭。** 以下三种写法任选一种，不能同时发 `points` 和 `pixels`。

| 格式 | 数据 |
| --- | --- |
| `points` 灯号列表 | 每项是 `[灯号, 灰度]`。灯号 1 至 810，不能重复，灰度 0 至 255。空列表熄灭全部点。 |
| `pixels` 整数数组 | 依照灯号顺序提供 810 个 0 至 255 的整数。 |
| `pixels` 十六进制串 | 将上述 810 个字节写成 1620 个十六进制字符。每两个字符对应一颗灯，`00` 熄灭，`ff` 最亮。 |

只点亮第 1 颗和第 810 颗灯，10 秒后恢复时钟。

```bash
printf '%s\n' '{"mode":"custom","points":[[1,255],[810,128]],"ttl":10}' | python3 live.py send
```

Python 程序可直接调用同目录的 `live.send`。下面两个函数发送相同的画面，任选一个调用。

```python
import live

def send_array():
    pixels = [0] * 810
    pixels[0], pixels[-1] = 255, 128
    return live.send({"mode": "custom", "pixels": pixels, "ttl": 10})

def send_hex():
    pixels = bytearray(810)
    pixels[0], pixels[-1] = 255, 128
    return live.send({"mode": "custom", "pixels": pixels.hex(), "ttl": 10})
```

## 接入音柱和会议状态

`levels` 按顺序接收 16 个 0 至 255 的整数。下面是一帧示例。音量值由外部程序提供，控制中心不会自动采集系统音频、麦克风或读取飞书、日历。

```bash
python3 live.py levels 20 42 80 112 150 220 240 152 80 160 209 185 80 32 56 90 --ttl 3
```

连续更新时，建议每秒发送 10 至 15 帧，只保留最新的一帧。设置短有效期可以在数据源停止后恢复时钟。

```python
import live

def publish_levels(levels):
    return live.send({"mode": "levels", "levels": levels, "ttl": 3})

def on_meeting_changed(active):
    message = ({"mode": "text", "text": "开会中", "face": "pixel", "ttl": 1800}
               if active else {"mode": "clock", "seconds": True})
    try:
        reply = live.send(message)
    except OSError:
        return  # 实时接口未启用，或控制中心已退出
    if not reply.get("ok"):
        print(reply["error"])
```

## 本机通信规则

- 启用实时接口后，同一账户下的本机程序可以写入点阵。套接字为 `$XDG_RUNTIME_DIR/rog-lighting/live.sock`，权限为 0600，使用 Unix 流套接字，双方均校验用户编号。无需管理员权限或网络端口。
- 每个连接发送一条 UTF-8 JSON 对象，以换行符结尾。每条最多 16384 字节，回复为单行 JSON。请避免重复字段和不属于当前模式的参数。
- 向已启用的接口发送 `{"op":"schema"}` 可读取当前服务的能力，发送 `{"op":"status"}` 可查询状态。状态只返回连接、更新计数、最近模式和时间等信息，不返回正文。响应里的 `ok` 表示请求处理结果。
- 最多每秒 20 次写入，同时只处理一次写入。收到 `retryMs` 时，等待指定毫秒数后重试最新内容。自动恢复时钟也计入更新次数。
- 在窗口中应用其他点阵模式，或从托盘退出控制中心，都会停用接口。切换 RGB 或关闭窗口不会停用。登录恢复会跳过实时接口，不保存推送内容。合盖自定义点阵及睡眠熄灭期间，接口暂时关闭，重新开放后等待新消息。选择合盖运行「保持原样」时仍可继续推送。
