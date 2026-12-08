# GTA6 中文字幕助手 · macOS + OBS

在 Mac 上玩采集卡接入的 GTA6 时，把电台播报、歌词、路人对白和警用无线电的中文字幕叠加到 OBS 游戏画面。助手在本机持续比对音频指纹，找到已收录的片段后，按播放进度显示已有译文。未收录的对白不会生成字幕。

**1.2 版**默认将电台和播客对白放在画面高度的 85% 处，歌词在右侧高亮当前句。升级会保留已保存的个人布局。如需采用新位置，可在「字幕布局…」中单独把对白的 Y 调为 85%，然后应用到 OBS。

**实测环境**为 Apple M4、PS5、Hagibis 采集卡和 OBS。四个字幕库均已加载，已在 OBS 合成画面中验证《Dancing On The Ceiling》的曲名、歌手与中文歌词。电台、路人和警频支持取决于上游字幕库的收录范围。

## 在 Mac 上构建

准备 Apple 芯片 Mac、macOS 14 或更新版本、Xcode Command Line Tools（含 Swift 编译器和 macOS SDK），以及 [uv](https://docs.astral.sh/uv/getting-started/installation/)。在源码目录运行：

```bash
./build.sh
open "build/GTA6字幕.app"
```

脚本编译 Swift 界面和两个 C++ 识别库，通过 uv 安装 Python 3.12 与固定版本的依赖，生成供这台 Mac 使用的应用。Python 解释器随构建产物一起保存。本地构建使用临时签名，仓库未提供 Apple 公证安装包。

## 把字幕叠到 OBS

1. 将主机 HDMI 接入采集卡，把采集卡接到 Mac。在 OBS 预览确认游戏画面正常，混音器里的采集卡音量条随游戏声音跳动。
2. 打开助手，在「音频来源」选采集卡，例如 **Hagibis**，点「启动字幕」。首次使用时允许麦克风权限，macOS 用这项权限管理 USB 音频输入。
3. 首次启动会下载并校验四个字幕库，准备索引需至少 **15 GiB** 可用空间。等到显示「已加载 4/4 个字幕库」。如已有对应版本的四个原始 ZIP，可将其放在 `~/Library/Application Support/GameSubMac/2026.12.06/下载/`，助手会直接校验并使用它们。数据就绪后可离线识别。
4. 在 OBS 复制现用场景作测试，添加「浏览器」来源，地址填 `http://127.0.0.1:8765/?lang=zh`。宽高设为画布尺寸（例如 1920 × 1080），把它排在采集卡画面上方。双语显示使用 `http://127.0.0.1:8765/`。
5. 在游戏里切到有播音员或歌曲的电台。助手已显示译文、OBS 仍空白时，选中字幕浏览器来源并点「刷新」。字幕随 OBS 预览、投影、录制和直播输出；HDMI 环出显示主机原画。

若采集卡没有独立音频输入，在 OBS 高级音频属性中将采集卡设为「监听并输出」，在助手中选「OBS 监听声音」并授予系统音频采集权限。助手的输入电平可以用来检查声音是否到达。

在 Mac 主窗口点「字幕布局…」可以分别拖动电台对白、路人字幕、歌词、警频和警情卡，调整大小及对白换行宽度。点「应用到 OBS」后，浏览器源会读取新的布局。再次打开编辑器会恢复上次保存的位置。编辑器使用 Veyra LocalizationPlus v2.1 的布局工具和示例图。中文 OBS 浏览器源在本机通过 Qt Quick 加载同一版 Hud.qml，将透明字幕叠在游戏画面上。歌曲、警情卡和对白按实际识别结果出现。红米等外接屏选择 Mac 的视频输入并显示 OBS 的全屏投影时，也能看到这层字幕。

OBS 也可使用「文本 (FreeType 2)」来源，启用「从文件读取」，指向 `~/Library/Application Support/GameSubMac/实时字幕.txt`。匹配结束后当前字幕会清空。

## 源码与致谢

新版 HUD 使用 Veyra 的 Qt Quick 组件。随附的思源黑体和 Roboto Condensed 字体及其 OFL 许可见 [fonts](gamesub/hud/qml/fonts/)。应用图标采用 Rockstar Games 的 GTA VI 标志，[图标来源](https://commons.wikimedia.org/wiki/File:Grand_Theft_Auto_VI_logo_(with_gradient).svg)。

- `Mac.swift` 提供 SwiftUI 界面、采集卡和 OBS 监听音频采集。
- `host.py` 下载并校验数据库，启动 GameSub 识别进程。
- `gamesub/` 与 `native/` 包含识别引擎、原生指纹匹配和本机 OBS 字幕页面。

Mac 适配基于 [Veyra-LocalizationPlus](https://github.com/liusihang/Veyra-LocalizationPlus) 的 GameSub 和 [Veyra](https://github.com/Likely7/Veyra-NRVideo)。识别代码随附 [GPL-3.0 许可证](LICENSE)。音频指纹模块使用 Dan Ellis 的 audfprint，保留了[原许可](gamesub/vendor/LICENSE-audfprint)。其中的 STFT 实现参考了 TensorFlow AudioSet，随附[许可说明](gamesub/vendor/LICENSE-tensorflow)。

四个数据库从[上游发布页（2026.12.06）](https://github.com/liusihang/Veyra-LocalizationPlus/releases/tag/localizationplus-db-2026.12.06)获取。游戏音频、歌词和字幕数据库未随源码分发。本项目为社区工具，与 Rockstar Games 无隶属关系。
