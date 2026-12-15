# Mori for Krita 0.4.21

Windows 版支持在 Krita 内安装插件更新。

## 本次更新

- 可直接粘贴或选取画布参考图，窄面板会自动换行显示参考和渲染控件。
- 支持图片和音视频直接上传、大文件分片、缩略图、收藏、提示词模板、社区风格引用及工具复制。
- 支持团队画布、实时协作和评论。邀请链接及分享链接指向配置的网站。
- 首次使用语音输入时可按需允许麦克风。插件检查更新时会比较官网和 GitHub 的正式版本。

## 上一版工作台功能

- 同步 Agent 工作台，支持 CLI + Skills 安装、免安装远程 MCP、创建及撤销连接；安装命令和教程指向配置的 Mori 网站。
- 支持逐部件图层提取、任务查询与取消，以及视频、音频、GLB 模型和 GIF 导出。
- 旧网页缓存不会覆盖新版 Agent 入口；教程和各 Agent 官方接入文档使用默认浏览器打开。

## 已有画布能力

- 支持 AI 整理画布、手动打组、组节点作为参考出图和紧凑框选快捷条。
- 提取风格先保留在画布中试用，满意后再存入审美风格库；整理和风格任务继续绑定当前账号与画布。

- 云端画布支持移入回收站和恢复。工作台使用已有参考图渲染时，空图层也能接收生成结果。
- 新增实时模式「放入画布」按钮，修复读取参考图层时弹出 PNG 选项的问题，并补齐视频、3D、CMF 区域识别和账号偏好的接口。
- DROWM 一键安装包支持选择程序目录，并在安装时检查 28 个「卓尔谟 AIGC」模板。

## 已有功能

- 修复「创建审美风格」点击「开始构建」时插件返回 403 的问题。
- 在「设置 → 更新与版本」点击「下载并安装」。下载进度会显示在窗口中，插件核对官方 SHA-256 和大小后完成安装。保存作品并在方便时重启 Krita 即可加载新版本。
- 修复个人中心「购买兑换码」外链被内嵌浏览器拦截的问题。仅打开用户主动点击且与当前购买按钮一致的 HTTPS 地址。
- 配套 WebView2 宿主更新到 0.4.16，同时保留 Pinterest 和 API 服务外链支持。

- 原生登录窗口和工作台均提供「通过浏览器登录（支持 Google）」。在浏览器确认后，插件自动使用原账号登录，保留积分和画布。
- 浏览器授权完成页保留原按钮样式，显示「授权成功」和「请返回 Krita 继续创作」，按钮不跳转网站。配套云端登录服务已经上线。
- 网页更新独立校验浏览器登录能力，旧缓存不能覆盖新版登录入口。
- 工作台加载时播放 Mori SVG 路径动画，不显示加载说明文字；页面准备完成后才显示浏览器。
- 修复 Windows 进程管道读取停滞导致工作台空白的问题，以及切换、隐藏面板时外部窗口闪烁的问题。
- 设置新增「连接与恢复」：刷新工作台页面、重新连接工作台、刷新画面、刷新账号与积分。刷新不会提交生成任务。
- 统一使用连写 Mori 矢量标志。设置使用黑白灰配色，主要按钮为紫色；选中描边为灰色，版本号位于左下角。
- 保留原图无损默认、实时模式、选区助手、云端画布同步和版本冲突保护。

## 安装

首次安装请运行 `DROWM-Krita-0.4.21-Windows-x64-Setup.exe`。
现有完整包包含 Krita 5.3.4.1、Mori 0.4.21、AI Diffusion 1.49.0、Vision Tools 2.2.0 和 WebView2 离线运行组件。
本地开发版需使用下面的小更新包安装。正式发布更新清单后，插件内的「下载并安装」才会提供此版本。

已安装 Mori 0.3.0–0.4.21 的 Windows 用户可使用小更新包。

1. 保存作品，完全退出 Krita。
2. 完整解压 `Mori-Krita-0.4.21-Compatibility-Update.zip`。
3. 双击「更新已安装插件.cmd」。
4. 重开 Krita，在「设置 → 更新与版本」核对版本。

更新器先备份原插件，保留账号、画布和其他插件。工作台网页已打开时，新下载的网页在重开 Krita 后生效。

## 维护

插件发布清单：`https://morinet.chat/krita-plugin/manifest.json`。
工作台网页清单：`https://morinet.chat/krita-ui/manifest.json`。
先发布 GitHub Releases 中的安装文件并校验，再更新官网插件清单。

工作台使用 `bridgeMinVersion: 0.4.21`、`canvasSyncVersion: 1`、`browserLoginVersion: 1` 和 `agentConnectionVersion: 1`。
网站工程由独立私有仓库维护，随包网页的源码版本和校验值见 `web-ui/build-reference.json`。
插件使用 WebView2 宿主 0.4.21；宿主和插件版本独立校验。

运行验证：

- `python -m unittest discover -s tests -p test_browser_login.py`
- `python -m unittest discover -s tests -p test_plugin_updates.py`
- `python -m unittest discover -s tests -p test_web_updates.py`
- `node --test tests/cloud-sync.test.mjs`
- `scripts/run-native-qa.ps1 -KritaRunner <kritarunner.com> -Suite run_loading_qa`
- `tests/test_updater.ps1`
- `tests/test_full_setup.ps1 -Setup <Setup.exe> -OutputDirectory <新的测试目录>`

第三方资源说明见 `THIRD-PARTY.md` 和 `licenses/`。
