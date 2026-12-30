# 同频翻译 · Windows x64 嵌入接入说明

## 选一种接入方式

**已有下载和签名流程的宿主**可以读取 Release 中的 manifest.json，按 module.file 和 runtime.file 取对应的 .gz，先核对压缩包字节数与 SHA-256。已有运行库与 runtime.manifestHash 对应的文件清单一致且逐文件校验通过时，可以保留原运行库和原下载信息。压缩算法变化可能影响外层 SHA-256，不要把新包的哈希套在旧包上。

**首次手动联调**可按仓库 README 运行 tools/stage.py，自动准备以下结构。只拿 Tongpin-版本-Windows-x64.zip 也可以解出完整模块、清单、Electron 示例与许可，运行库和源码另附。不要使用 GitHub 自动生成的仓库源码 ZIP 代替模块或同频源码。

~~~text
<kit>/
  modules/full/DeadlockTranslate.exe
  modules/full/dlt_translate_dir.vpk
  modules/full/data/ 及 wwwroot/
  checks/full.json
  runtime/dotnet-10.0.16-win-x64/dotnet.exe
  electron/tongpin.cjs
  electron/smoke.cjs
~~~

将文件放在 ASAR 外的稳定目录。宿主需给玩家数据指定独立且可写的绝对路径，升级保留该目录。使用原生入口，程序优先查找相对路径下的私有运行库。此版提供完整版文字翻译和设置，语音工作进程未捆绑。

从 0.7.9 起，聊天词库已嵌入后台。请把后台、VPK、配对文件、网页和 data 作为同一个版本部署，保留玩家自定义词条。无需单独下载 TSV。用户可自行在翻译服务中启用本机 Codex CLI，默认使用左 Alt＋空格。CLI 和失败后回退到大模型 API 的开关都默认关闭，宿主无需预置账号或密钥。

## 清单与签名

- manifest.json 是给集成方构建工具的输入。宿主验证后按自己的协议生成并签署 tongpin-v1.json，保留现有签名验证。请勿直接改名或将仓库的 latest 作为玩家端信任来源。
- schema 表示交付清单版本，protocol 表示宿主分发格式。以 version、buildId、edition 和两个包的哈希共同判断版本。版本按点分隔整数比较，支持四段。拒绝未知协议。
- chatTerms 记录内嵌聊天词库的字节数、行数和 SHA-256，供构建与接入自检使用。旧版清单可以没有该字段。仍需校验整个模块的摘要和宿主签名。
- module 和 runtime 各包含 file、release、size、sha256、manifestHash。若宿主再次托管附件，请将 release 改为实际存放附件的发布标签约定值。archives 列出模块 ZIP 与对应源码。先放好附件再发布已签名清单。
- 每个 .gz 解压后为 4 字节小端无符号清单长度、该长度的 UTF-8 JSON 原始字节、按清单顺序连续拼接的文件内容。manifestHash 是清单原始字节的 SHA-256，不能重新序列化后计算。模块清单为 full.json，取 assets 数组。运行库清单为数组。逐一校验 path、size 和 sha256，拒绝越界路径、重复项和尾部多余内容。tools/stage.py 提供校验示例。
- 只在受信任的主进程中操作。不要把玩家密钥、配对内容、完整本机 URL、Cookie 或聊天原文写入日志。模块中的 pairing.key 是公开发行包与 VPK 的配套资源，不是宿主签名凭据。宿主私钥只留在自己的签名环境。

## 启动与验收

1. 仅打开设置时，传入 --data-dir 和独立数据目录，不传 --follow-game。跟随游戏时，以独立参数同时传入 --game-exe、有效的 deadlock.exe 绝对路径和 --follow-game。检查子进程启动错误与提前退出，避免把立即失败报告为超时。
2. HTTP 17865 的 /health 返回正确的 app、buildId、httpsReady 后即可判断后台就绪。游戏未启动时 clientBuildId 可以为空。进入游戏后再核对客户端构建号和连接状态。游戏端使用本机 HTTPS 17866，首次信任证书需要用户确认。随机端口仅用于离线测试。
3. electron/tongpin.cjs 中的 launch 展示主进程调用与已有后台冲突检测。实际宿主要先确定当前安装归属，只关闭自己拉起且确认拥有的进程。不要同时启用独立版和宿主版启动流程。不要在真实对局中调用模拟心跳。
4. 游戏退出后再更新。完整替换受管模块，重新部署相同构建的 VPK，按哈希追踪实际槽位。保留玩家设置、词库及其他模组。冲突时暂停，失败时连同原 VPK 一起回退。不要执行独立版安装器或清理 Steam 记录。
5. 内测至少覆盖首次安装、旧版升级、已有独立版、损坏包拒绝、启动失败回退和游戏内收发各一条。离线 smoke 只在临时目录和随机端口验证本地链路，无法替代宿主签名、Steam 信任或真实对局验收。

交付时保留 LICENSE、NOTICE、THIRD-PARTY-NOTICES.md、LICENSES 和对应版本源码。源码归档由同频原始发行版提供，嵌入构建参数与打包脚本见本仓库对应标签的 tools/build.py。
