# 维护者发布流程

适配包独立于同频主仓库发布。主仓库发布完整版后，先在本机生成候选版本并验证，再决定是否上线。不会自动同步或改动小助手的签名。

## 准备新版本

Windows x64、.NET 10 SDK、GitHub CLI、Python 3.11+、Node.js。使用已发布的完整版版本号，工作目录应为尚不存在的短路径。脚本拒绝覆盖已登记版本。

~~~powershell
$version = Read-Host '输入新完整版版本号，不带 v'
.\tools\prepare.ps1 -Version $version -Work "..\candidate-$version"
~~~

脚本从同频正式 Release 获取两份上游 ZIP 的 SHA-256，下载与校验源码、Windows 包和锁定的官方运行库。可用 -Inputs 指定本地 ZIP 文件夹，用 -RuntimeZip 指定已下载的官方运行库，用 -OfflineNuGet 使用本机依赖缓存。仍会向 GitHub 核对上游发布记录。

从完整版 0.7.9 起，构建脚本按上游 package-manifest.json 的 chatTerms 记录，从校验通过的同版 Windows 后台提取内嵌聊天词库，在临时源码目录中编译。构建和解包时都会核对模块 DLL 内的词库长度、行数和 SHA-256。缺失、重复或不匹配时停止构建。无需提交词库文件或使用本机游戏目录。可运行 `python -B tools/test_terms.py` 检查这条流程。

发布前检查以下内容。

1. 确认候选 dist 中的清单、构建号、模块变化和许可说明。核对旧版升级与宿主兼容性，记录仍需内测的项目。
2. 把验证过的 dist/manifest.json 原样保存到 versions/版本号/manifest.json。同步更新 README 和版本说明。模块或运行库路径变化时同步更新接入文档、示例和脚本。保留旧标签，切勿用同一标签换包。
3. 仅提交仓库维护文件及新版本的清单，推送 main 和同名 v版本号 标签。在对应标签创建 Release 草稿并上传 dist 中的七个文件。核对附件大小和 SHA-256 后发布。用匿名下载和全新目录重复 README 的测试。
4. 告知宿主维护者版本号、构建号、是否更新运行库、是否重新部署 VPK 以及已验证的范围。宿主签名和玩家分发单独进行。

## 复核既有版本

在对应标签检出源码。已发布的清单保留了上游输入摘要。下例假定 inputs 下已有同频原版源码 ZIP、Windows ZIP 和 runtime/runtime-lock.json 指定的官方运行库 ZIP。

~~~powershell
$m = Get-Content -Raw versions/0.7.9/manifest.json | ConvertFrom-Json
python tools/build.py --version $m.version --source-sha256 $m.upstream.sourceSha256 --win-sha256 $m.upstream.winSha256 --inputs inputs --runtime-zip inputs/aspnetcore-runtime-10.0.16-win-x64.zip --out dist-local
~~~

构建会从对应源码重新编译框架依赖的后台，使用同版正式发行包的 VPK、配对文件、前端资源与数据。运行库来自微软发行包，逐文件核对固定清单。重新构建时生成时间、静态资源元数据和压缩编码可能变化。校验发布文件请使用该次发布对应的摘要。
