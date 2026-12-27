/* Keep the agent reference and the seven public examples together. Only
 * constants and the program directory go into the complete reference.
 * Per-user drawings/text belong exclusively to the single JSON button. */
(() => {
 'use strict';
 const tr=window.tr||((zh)=>zh), localized=window.localized||(factory=>factory());
 // The chosen language affects documentation only. Keep sample wire data
 // identical when switching languages or copying the agent reference.
 const text=localized(()=>{
   const shared=tr('brightness 可选 1–3，省略时使用开启接口时的亮度。ttl 为 0–86400 秒，省略或填 0 时持续显示，正数到期后恢复带秒的北京时间。', 'brightness is optional, from 1 to 3. Omit it to keep the initial brightness. ttl is 0–86400 seconds. Set it to 0 or omit it to keep displaying the content. When a positive ttl expires, the Beijing clock returns with seconds.', 'brightness は 1～3。省略するとライブ入力開始時の明るさを使います。ttl は 0～86400 秒。0 または省略で表示を継続します。正の値を指定すると、時間切れで秒表示付きの北京時間に戻ります。')
     +tr(' 仅 text、clock 可加 timing，包含 intermittent（布尔）、interval（10、30 或 60 秒）、duration（亮灯 1 到 interval−1 秒）。省略时持续显示。',' Only text and clock accept timing. Include intermittent (boolean), interval (10, 30 or 60 seconds) and duration (1 to interval−1 seconds on). Omit for continuous display.',' text と clock のみ timing を指定できます。intermittent（真偽値）、interval（10、30、60 秒）、duration（点灯 1～interval−1 秒）をすべて指定します。省略時は常時表示です。',' 僅 text、clock 可加 timing，包含 intermittent（布林值）、interval（10、30 或 60 秒）、duration（亮燈 1 到 interval−1 秒）。省略時持續顯示。');
   const motion=tr('motion 可选 still 静止、scroll 滚动、type 逐字或逐列、rise 向上堆叠、sand 流沙、bounce 回弹、pulse 呼吸。仅 rise 和 sand 支持 axis（strip 沿斜带、physical 物理竖直）。仅 sand 支持 sandOrder（sweep 从左到右、rows 文字各字同步、图标逐行同步、反色整行逐层、height 按背盖高度）。rate 为 0–200，0 静止，100 原速。invert 用 true 或 false 控制反色。', 'Set motion to still, scroll, type (character by character or column by column), rise (stack), sand (falling sand), bounce or pulse (breathing). Only rise and sand accept axis. Use strip to follow the diagonal or physical for vertical movement. Only sand accepts sandOrder. Use sweep for left to right, rows to align text characters or stack icons one row at a time, or height for the physical height on the lid. Inverted rows fill each whole row in turn. rate ranges from 0 to 200, with 0 for still and 100 for normal speed. Set invert to true or false.', 'motion は still（静止）、scroll（スクロール）、type（一文字ずつ・一列ずつ）、rise（積み上げ）、sand（砂落ち）、bounce（バウンド）、pulse（明滅）から選びます。rise と sand のみ axis で strip（斜め）または physical（鉛直）を指定できます。sand では sandOrder に sweep（左から右）、rows（各文字を同時に、アイコンは一行ずつ、反転時は行全体を順に）、height（天板の高さ順）を指定できます。rate は 0～200、0 は静止、100 は標準速度です。invert は true または false です。');
   const band=tr('angle 为 0–180 度，90 度时 left 向上、right 向下。width 为 1–24 列，gap 为 0–48 列，0 自动。floor 为 0–254，peak 为 1–255，floor 必须小于 peak。rate 为 25–200，100 表示每秒一轮。默认 angle 0、direction right、width 8、gap 0、floor 0、peak 225、rate 40。', 'angle is 0–180°. At 90°, left moves up and right moves down. width is 1–24 columns. gap is 0–48 columns, with 0 for auto. floor is 0–254 and must be below peak (1–255). rate is 25–200, with 100 for one cycle per second. Defaults are angle 0, direction right, width 8, gap 0, floor 0, peak 225 and rate 40.', 'angle は 0～180°。90° では left が上、right が下です。width は 1～24 列、gap は 0～48 列（0 は自動）です。floor は 0～254、peak は 1～255 で、floor を peak より小さくしてください。rate は 25～200、100 は毎秒 1 周です。初期値は angle 0、direction right、width 8、gap 0、floor 0、peak 225、rate 40 です。');
   const catalog={
     text:{
       title:tr('文字短语', 'Text', 'テキスト'), summary:tr('竖直落下的反色文字「开会中」，60 秒后恢复时钟。', 'Inverted text falls vertically. The clock returns after 60 seconds.', '反転した文字が鉛直に落ち、60 秒後に時計に戻ります。'),
       sample:{mode:'text',text:'开会中',layout:'diagonal',lines:1,face:'pixel',size:'large',motion:'sand',axis:'physical',sandOrder:'height',rate:90,invert:true,ttl:60},
       doc:tr('text 必填，1–60 个字符，不能全为空白，最多换行一次，禁止其他控制字符。layout 可选 diagonal 斜排、horizontal 横排、vertical 竖排。lines 可选 1 或 2，含换行时用 2。face 可选 pixel 点阵、light 细体、classic 原版。size 可选 small、medium、large。默认原版大号、斜排。', 'text is required. Use 1–60 characters including at least one non-space character. Allow at most one line break and no other control characters. layout accepts diagonal, horizontal or vertical. Set lines to 1 or 2. Use 2 for a line break. face accepts pixel, light or classic. size accepts small, medium or large. Defaults are classic, large and diagonal. ', 'text は必須です。空白以外を含む 1～60 文字で、改行は 1 回まで、その他の制御文字は使えません。layout は diagonal（斜め）、horizontal（横）、vertical（縦）。lines は 1 または 2、改行する場合は 2 です。face は pixel、light、classic、size は small、medium、large。初期値は classic、large、diagonal です。')+motion
     },
     icon:{
       title:tr('像素图标', 'Icons', 'アイコン'), summary:tr('小汽车在两侧碰壁回弹，按 1.2 倍速播放。', 'A car bounces between the edges at 1.2× speed.', '車が両端で跳ね返ります。速度は 1.2 倍です。'),
       sample:{mode:'icon',icon:'car',motion:'bounce',rate:120,invert:false},
       doc:tr('icon 必填，可选 heart 爱心、coffee 咖啡、game 游戏、smile 笑脸、bolt 闪电、music 音符、car 汽车、moon 月亮。', 'icon is required. Choose heart, coffee, game, smile, bolt, music, car or moon. ', 'icon は必須です。heart、coffee、game、smile、bolt、music、car、moon から選びます。')+motion+tr(' 图标还支持 motion 为 arrows 箭头追光。', ' Icons also support arrows for a chase effect.', 'アイコンでは motion に arrows（矢印）も指定できます。')
     },
     clock:{
       title:tr('实时时钟', 'Clock', '時計'), summary:tr('用简洁大号字体斜排显示北京时间，精确到秒。', 'Beijing time with seconds in large, clean digits on the diagonal.', '北京時間を秒まで、すっきりした大きな数字で斜めに表示します。'),
       sample:{mode:'clock',seconds:true,layout:'diagonal',face:'clean',size:'large'},
       doc:tr('timezone 默认 Asia/Shanghai（北京时间）。用 local 跟随电脑，或填 UTC、America/New_York 等 IANA 时区。24 小时制。seconds 为布尔值，默认 false。layout 可选 diagonal 或 horizontal。face 可选 clean、digital、bold。size 可选 small 或 large。默认简洁大号、斜排。', 'timezone defaults to Asia/Shanghai (Beijing). Use local for the system zone, UTC or an IANA zone such as America/New_York. The clock uses 24-hour time. seconds is a boolean and defaults to false. layout accepts diagonal or horizontal. face accepts clean, digital or bold. size accepts small or large. Defaults are clean, large and diagonal.', 'timezone の既定値は Asia/Shanghai（北京時間）です。PC に合わせる場合は local、ほかに UTC や America/New_York などの IANA 名を指定できます。24 時間表示です。seconds は真偽値で初期値は false。layout は diagonal または horizontal、face は clean、digital、bold、size は small または large です。初期値は clean、large、diagonal です。')
     },
     scroll:{
       title:tr('流动条纹', 'Stripes', 'ストライプ'), summary:tr('倾斜 30° 的平行条纹向右流动，亮纹和间隔各占 6 列。', 'Stripes at 30° move right. Each stripe and gap spans 6 columns.', '30° の縞が右へ流れます。幅と間隔は各 6 列です。'),
       sample:{mode:'scroll',direction:'right',angle:30,width:6,gap:6,peak:225,floor:0,rate:70},
       doc:tr('direction 可选 left 向左、right 向右。', 'Set direction to left or right. ', 'direction は left（左）または right（右）です。')+band
     },
     alternate:{
       title:tr('对向光带', 'Twin bands', '対向ライト'), summary:tr('多条光带从两侧向中间汇聚，亮纹宽 3 列，间隔 5 列。', 'Bands converge at the center. Each is 3 columns wide with a gap of 5.', '両側から中央に集まります。幅 3 列、間隔 5 列です。'),
       sample:{mode:'alternate',direction:'left',angle:45,width:3,gap:5,peak:225,floor:0,rate:85},
       doc:tr('direction 可选 left 向内、right 向外。', 'Set direction to left for inward or right for outward. ', 'direction は left（内向き）または right（外向き）です。')+band
     },
     levels:{
       title:tr('音量柱', 'Audio bars', '音量バー'), summary:tr('用 16 个数值绘制一帧音柱。连续发送可随音乐变化。', 'One frame uses 16 values. Send more frames to follow the music.', '16 個の値で 1 フレームを描きます。音楽に合わせて連続送信できます。'),
       sample:{mode:'levels',levels:[12,35,59,92,133,211,255,202,184,168,130,103,83,67,53,20]},
       doc:tr('levels 必填，从左到右提供恰好 16 个 0–255 整数。发送方提供每帧的音柱高度，接口不会自己采集声音。', 'levels is required. Give exactly 16 integers from 0 to 255, ordered left to right. The sender supplies the bar heights for each frame. The interface does not record audio.', 'levels は必須です。左から右へ 0～255 の整数を 16 個指定します。フレームごとの高さは送信側で用意します。ライブ入力は音声を録音しません。')
     },
     custom:{
       title:tr('逐点绘制', 'Draw', 'ドット編集'), summary:tr('只点亮第 1、302、810 颗灯，分别使用三档灰度。', 'Only LEDs 1, 302 and 810 light up, each at a different gray level.', 'LED 1、302、810 だけを異なる階調で点灯します。'),
       sample:{mode:'custom',points:[[1,255],[302,128],[810,64]]},
       doc:tr('points 和 pixels 必须二选一。points 是 [灯号, 灰度] 的列表，灯号 1–810，不能重复，未列出的灯全部熄灭。pixels 按灯号顺序提供 810 个灰度整数或 1620 位十六进制串。灰度 0–255。每次替换整帧。', 'Use either points or pixels. For points, list [LED number, gray level] pairs. Use numbers 1–810 with no repeats. Unlisted LEDs turn off. For pixels, supply 810 integers in LED order or a 1620-character hex string. Gray levels range from 0 to 255. Each update replaces the entire frame.', 'points と pixels のどちらか一方を指定します。points は [LED 番号, 階調] のリストです。番号は 1～810 で重複不可。指定のない LED は消灯します。pixels は LED 番号順の整数 810 個、または 1620 桁の 16 進文字列です。階調は 0～255 です。毎回フレーム全体を置き換えます。')
     }
   };
   return {shared,catalog};
 });
 const keys=Object.keys(text.catalog);
 function agent(directory,resident=false){
   const {catalog,shared}=text;
   const location=directory?tr('本机程序目录（JSON 字符串） ', 'Local program folder (JSON string) ', 'ローカルのプログラムフォルダー（JSON 文字列） ')+JSON.stringify(directory):
     tr('安装版进入 /opt/rog-lighting。源码版进入 rog-linux-control-center/src，接口文档在 ../docs/LIVE.md。', 'Use /opt/rog-lighting for an installed copy. From a checkout, use rog-linux-control-center/src and see ../docs/LIVE.md.', 'インストール版は /opt/rog-lighting を開きます。ソース版は rog-linux-control-center/src を開き、../docs/LIVE.md を参照してください。');
   const lines=[
     tr('# ROG 控制中心 · AniMe 点阵实时接口 v3', '# ROG Linux Control Center · AniMe Matrix live input v3', '# ROG コントロールセンター · AniMe マトリクス ライブ入力 v3'),
     tr('请按我另行提出的显示需求选择一种模式。以下是接口说明和示例，示例无需逐条执行。仅控制背盖白色点阵，保持 RGB、固件和电源设置不变。', 'Choose one mode for my display request. Use these examples as a reference. You do not need to run each one. Control only the white LED matrix on the lid. Leave RGB, firmware and power settings unchanged.', '別途伝える表示内容に合うモードを 1 つ選んでください。以下は仕様と使用例です。すべての例を実行する必要はありません。天板の白色 LED マトリクスのみを操作し、RGB、ファームウェア、電源設定は変更しないでください。'),
     '', tr('## 本机接入', '## Local setup', '## ローカル接続'), location,
     tr('在这个目录以当前桌面普通用户运行。详细文档见 LIVE.md。无需 sudo。', 'Run commands in this directory as the current desktop user. No sudo is needed. See LIVE.md for details.', 'このディレクトリで現在のデスクトップユーザーとして実行してください。sudo は不要です。詳細は LIVE.md を参照してください。'),
     tr('1. 离线查询 python3 live.py schema 获取参数表，python3 live.py map 获取 810 颗灯的 id、背盖坐标 x,y 和展开坐标 u,d。灯号从 1 开始，面对背盖时向右及向下为正。', '1. Run python3 live.py schema offline for parameters and python3 live.py map for all 810 LED IDs, lid coordinates x,y and unfolded coordinates u,d. LEDs start at 1. Facing the lid, x increases to the right and y increases downward.', '1. オフラインで python3 live.py schema を実行するとパラメーターを、python3 live.py map を実行すると 810 個の LED の番号、天板の座標 x,y、展開図の座標 u,d を確認できます。番号は 1 から始まり、天板を正面から見て右と下が正方向です。'),
     tr('2. 把一条原始 JSON 加换行传给 python3 live.py check 的标准输入。只校验，不点灯。', '2. Pass one raw JSON object followed by a newline to the standard input of python3 live.py check. This checks the data without lighting any LEDs.', '2. 元の JSON オブジェクト 1 件に改行を付けて python3 live.py check の標準入力に渡します。検証のみで、LED は点灯しません。'),
     tr('3. 应用中选 AniMe 点阵 → 实时接口 → 应用灯效 → 确认应用。初始显示北京时间。', '3. In the app choose AniMe Matrix → Live input → Apply → Confirm. The initial display is Beijing time. ', '3. アプリで AniMe マトリクス → ライブ入力 → 適用 → 確定 を選びます。初期表示は北京時間です。')+(resident?tr('可关闭窗口，保持控制中心在托盘运行。', 'You may close the window while the app stays in the tray. ', 'アプリがトレイで動作していればウィンドウを閉じてもかまいません。'):tr('保持控制页打开，可最小化。', 'Keep the control page open. You can minimize it. ', '操作画面は開いたままにしてください。最小化は可能です。'))+tr('执行 python3 live.py status，确认 active 为 true。接口未开启时提示我开启。', 'Run python3 live.py status and verify that active is true. Ask me to enable live input if it is off.', 'python3 live.py status で active が true であることを確認します。無効なら有効にするよう私に伝えてください。'),
     tr('4. 需要显示时，把校验过的同一条原始 JSON 传给 python3 live.py send 的标准输入。不要传 check 的输出。可用 Python 的 subprocess.run 以参数列表运行，JSON 用 input 传入。也可在该目录 import live，将原始 JSON 对象解析成 Python 字典 message，调用 live.send(message)。检查返回的 ok、error 和 retryMs。', '4. To display the content, pass the same raw JSON you checked to the standard input of python3 live.py send. Never send the output of check. With Python, call subprocess.run with an argument list and pass the JSON as input. Alternatively, import live from this directory, parse the original JSON into a Python dictionary named message and call live.send(message). Check ok, error and retryMs in the result.', '4. 表示するときは、検証した元の JSON をそのまま python3 live.py send の標準入力に渡します。check の出力は送信しないでください。Python の subprocess.run に引数リストを渡し、input に JSON を指定できます。またはこのディレクトリで import live を実行し、元の JSON を Python の辞書 message に変換して live.send(message) を呼びます。戻り値の ok、error、retryMs を確認してください。'),
     tr('5. 发送 python3 live.py clock --seconds 可切回时钟。应用其他点阵模式或', '5. Run python3 live.py clock --seconds to return to the clock. To stop live input, apply a different matrix mode or ', '5. python3 live.py clock --seconds で時計に戻せます。別のマトリクスモードを適用するか、')+(resident?tr('从托盘退出控制中心', 'quit the app from the tray', 'トレイからアプリを終了する'):tr('关闭最后一个控制页', 'close the last control page', '最後の操作画面を閉じる'))+tr('会结束接口。', '.', 'とライブ入力が停止します。'),
     '', tr('## 消息规则', '## Message rules', '## メッセージの規則'),
     tr('每次只提交一个 UTF-8 单行 JSON 对象，含换行最多 16384 字节。mode 必填，target 可省略或为 matrix。数值使用整数，开关使用 true 或 false。禁止重复或未知字段。每次成功推送替换上一条内容。', 'Send one single-line UTF-8 JSON object per request, up to 16384 bytes including the newline. mode is required. Omit target or set it to matrix. Use integers for numeric fields and true or false for switches. Duplicate or unknown fields are invalid. Each successful push replaces the previous content.', '1 回につき UTF-8 の 1 行の JSON オブジェクトを 1 件送信します。改行を含めて最大 16384 バイトです。mode は必須です。target は省略するか matrix を指定します。数値は整数、スイッチは true または false です。フィールドの重複や未知の項目は使えません。成功するたびに前の内容が置き換わります。'),
     shared,
     tr('静态内容及内置动效只需推送一次。逐帧更新至少间隔 50 毫秒，建议每秒 10–15 帧。收到 retryMs 后等待指定毫秒数再发送最新帧。', 'Send static content and built-in motion once. For frame updates, wait at least 50 ms between frames. Aim for 10–15 frames per second. If a reply includes retryMs, wait that many milliseconds and then send the latest frame.', '静止画や内蔵アニメーションは 1 回だけ送信します。連続更新の間隔は 50 ミリ秒以上、目安は毎秒 10～15 フレームです。retryMs を受け取ったら、そのミリ秒数だけ待ってから最新のフレームを送信します。'),
     tr('也可用同账户 Unix 流套接字 $XDG_RUNTIME_DIR/rog-lighting/live.sock，每个连接发送一行并读取一行回复。', 'You can also use a Unix stream socket under the same account at $XDG_RUNTIME_DIR/rog-lighting/live.sock. Send one line per connection and read one reply line.', '同じアカウントで Unix ストリームソケット $XDG_RUNTIME_DIR/rog-lighting/live.sock も使えます。接続ごとに 1 行を送信し、応答を 1 行読み取ります。'),
     '', tr('## 七种推送格式', '## Seven message formats', '## 7 種類の送信形式')
   ];
   for(const id of keys){
     const item=catalog[id];
     lines.push('', '### '+item.title+' ('+id+')', item.doc, JSON.stringify(item.sample));
   }
   return lines.join('\n');
 }
 window.LiveGuide=Object.freeze({get catalog(){return text.catalog;},keys,get shared(){return text.shared;},agent});
})();
