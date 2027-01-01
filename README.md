# 同频翻译 · 小助手集成包

给 Windows x64 模组管理器和启动器维护者使用。这里提供可嵌入的同频完整版模块，玩家安装请前往[同频主项目](https://github.com/jinganwushideng/deadlock-translate/releases)。

**[最新适配包](https://github.com/jinganwushideng/tongpin-assistant-kit/releases/latest) · [固定更新入口 manifest.json](https://github.com/jinganwushideng/tongpin-assistant-kit/releases/latest/download/manifest.json) · [接入说明](INTEGRATION.md) · [构建与发布](BUILDING.md)**

## 先跑一次本机验证

在 Windows x64 上准备 Git、Python 3.11 或更高版本和 Node.js。以下命令固定到 0.7.9.1，无需 GitHub 登录、管理员权限、游戏或翻译服务密钥。

~~~powershell
git clone --branch v0.7.9.1 --depth 1 https://github.com/jinganwushideng/tongpin-assistant-kit.git
cd tongpin-assistant-kit
python tools/stage.py --version 0.7.9.1 --out stage
node stage/electron/smoke.cjs
~~~

脚本从该标签下载附件，使用仓库内固定的摘要验证 51 个模块文件和 339 个运行库文件，交叉核对 ZIP 与 .gz 的模块内容，并保留对应源码。输出目录必须尚未创建。下载受限时，将该版本所有 Release 附件放在同一文件夹，给 stage.py 加上 --inputs 文件夹路径。

验证输出中的 https、localGlossary、gameProtocol 应均为 true，buildId 和 clientBuildId 应相同。此过程不会修改 Steam 或游戏目录。

## 已有小助手分发流程

| 所需文件 | 用法 |
|---|---|
| [模块 ZIP](https://github.com/jinganwushideng/tongpin-assistant-kit/releases/download/v0.7.9.1/Tongpin-0.7.9.1-Windows-x64.zip) | 打开 modules/full，整目录取用。含许可和 Electron 示例，另备运行库 |
| [版本清单](versions/0.7.9.1/manifest.json) | 解析 module、runtime、archives 及校验值，按 baseUrl 和 file 下载 |
| tongpin-module-*.gz | 已按协议 1 封装的翻译模块，可直接作为宿主打包输入 |
| tongpin-runtime-*.gz | .NET 及 ASP.NET Core 10.0.16 x64。已验证同一文件清单时可复用 |
| full.json、SHA256SUMS.txt | 模块文件清单及附件摘要 |
| DeadlockTranslate-source-*.zip | 与该构建对应的同频源代码 |

### 从 0.7.9 升级

本版构建号为 **0.7.9.1-c1ae21122236**。修复了 Bing 免密钥翻译因请求头缺失 `(KHTML, like Gecko)` 导致的 HTTP 401、连续拒绝冷却误报限流与试译卡住问题（新增可选 MyMemory 免费聊天备用开关），并修复了顶部 HUD 气泡、左下角聊天记录框和独立翻译栏在译文刚好一行中文时的末字裁剪问题。聊天词库（6203 行）仍随后台内嵌。请整体更新模块，重新部署同版 VPK，保留玩家设置和自定义词条。

运行库文件清单与 0.7.9 相同。逐文件校验通过后可复用现有运行库。模块不含可选语音工作进程，宿主继续负责更新签名、联调和回退。独立安装器的启动项调整不会随嵌入包执行。

### 跟进后续更新

集成方可订阅 [Releases](https://github.com/jinganwushideng/tongpin-assistant-kit/releases) 或在构建时读取固定更新入口。先选择版本，固定同名标签和清单摘要，再获取该版本的完整附件。验证通过后，用宿主自己的签名流程生成发布清单。**本库的 manifest.json 是集成元数据，不能直接覆盖宿主已签名的 tongpin-v1.json。**

同频侧负责模块、VPK、运行库清单与本地自检。宿主侧负责更新签名、安装归属、游戏实测和回退。请在开放给玩家前完成[联调验收](INTEGRATION.md)。

项目原创代码和文档采用 GPL-3.0-only。第三方组件和资源见 [NOTICE](NOTICE)、[许可说明](THIRD-PARTY-NOTICES.md) 及模块 ZIP 内的 LICENSES。
