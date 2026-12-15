<p align="center">
  <img src="assets/branding/lore2art-geekver.svg" alt="Lore2Art GeekVer" width="128" height="128">
</p>

# Lore2Art

**本地美术参考面板**可管理资料包、百科源和项目引用库。在 Codex 中使用插件时说「打开 Lore2Art 面板」，或按[本机启动指南](skills/lore2art/LOCAL-START.md)打开浏览器。下载入口见下方 [Codex 插件](#codex-插件)。

想了解资料库如何参与创作？阅读图文指南：[从作品选择、用户风格聚类到分板块参考与基础库补缺](docs/REFERENCE_WORKFLOW.md)。UI 的项目引用库中也可点击“这是什么”查看简明说明。

上一版技能发布为 **V1-GUI**，包含第十一次迭代的独立生成项目、真实引用历史与临时库复用；作品资料继续采用V3图文质量规范。此前少量参考包及出图归档为V1，见 [版本记录](VERSIONS.md)。具体工作方法见 [作品库与匹配](skills/lore2art/references/library-matching.md) 和 [资料质量与影响](skills/lore2art/references/quality-and-influence.md)。本机清理后的AI读取入口为 `.lore2art/libraries/Echoes_V3/AI读取说明.md`，仍有明确的资料与高清图缺失。Echoes单站采集器可运行：

```sh
python skills/lore2art/scripts/collect_echoes.py --output .lore2art/source-cache/echoes
```

它保留名录、详情缓存、原图尺寸与失败清单，支持续跑；这是采集工作目录，不能直接当作已经筛选清理好的交付库。采集完成不等于全图视觉核验完成。该版技能安装包为 [dist/lore2art-skill-V1-GUI.zip](dist/lore2art-skill-V1-GUI.zip)。

第十一次迭代按生成项目隔离来源和主库/基础库选择；历史来源默认隐藏，旧配方跨项目使用会被拒绝。大ZIP图标卡片、同套Phosphor线性按钮、实心收藏与浮起让位拖拽支持本地持久化。画师按规范ID/别名去重，面部资料分五官、骨相、上色方法、光影四项并随包导出。智能体在查阅/生成前通过`reference-plan`读取UI选择，生图后登记真实输入/输出；“添加源”可快速收录项目历史临时库。详见[项目与生产记录](skills/lore2art/references/project-production.md)。UI不会自动监听宿主生图调用、唤醒空闲代理或更改已提交生图。

当前方法默认主要角色库足够即先匹配，明确要求全员时才扩展名录；新增文字/图片源独立优先级与UI排序，以及逐人匹配、分维度权重和画风重构的生成前检查。执行见 [自动匹配与画风重构](skills/lore2art/references/matching-and-style.md)。

V5进一步要求每位角色独立检索记录，UI可拖拽排序/置顶，人读表按基础字段分列。用户指定来源及每次采表经验持久保存；角色签名等附属素材独立保留，详见[来源经验与附属素材](skills/lore2art/references/source-experience.md)。

V6按真实页签筛选万象物语一阶/三阶，并明确区分完整建库、基于现有索引创作和局部补资料；默认轻索引快筛、候选详读后配图，详见[建库与创作的均衡](skills/lore2art/references/library-and-creation.md)。

新交付文件按s形态/t皮肤/j独立立绘/d同稿差分组织，详见[命名规范](skills/lore2art/references/artwork-naming.md)。同一画稿选最佳副本，不限制同一角色的独立图像数量，旧包保持路径兼容。

一套SKill，把“百科图文参考库 → 一句话角色匹配 → 四角色初稿 → 用户定义风格聚类 → 代号／权重配平 → 逐人精修”做成可安装的 Agent Skill。面向 Claude Code 及其他支持 SKILL.md 的宿主，不要求 MCP。

## Codex 插件

下载 [Lore2Art 插件 v0.9.0](dist/lore2art-plugin-v0.9.0.zip)。插件包含 Lore2Art 技能和本地资料库工具。解压后可将其中的 `lore2art` 文件夹加入 [Codex 本地插件市场](https://developers.openai.com/plugins/build/plugins#install-a-local-plugin-manually)。启动资料库面板需要本机 Python 3.10+，可按包内 `skills/lore2art/LOCAL-START.md` 操作。安装后首次启动本地资料库面板时，新建和已有的资料库都会自动显示「明日方舟：终末地」和「攻壳机动队 SAC_2045」两个内置案例。已有资料包也可以从面板导入。

另外提供 [仅案例 ZIP](dist/lore2art-examples-v0.9.0.zip) 和 [纯插件 ZIP](dist/lore2art-plugin-v0.9.0-pure.zip)。仅案例 ZIP 解压后得到两个资料包，在 Lore2Art 面板里分别选择「导入 ZIP」。纯插件 ZIP 用于安装技能和面板，适合自行导入资料。

在仓库根目录运行 `python scripts/export-plugin.py` 可重新导出。

## DeepSeek Harness

在 Harness 的插件管理中添加本仓库的 Git 地址 `https://github.com/whatlhow/Lore2Art`，安装后可加载 `lore2art` 技能。资料库面板通过 Python 单独启动，出图由宿主接入的生图工具执行。

## 从 GitHub 接续

```sh
git clone https://github.com/whatlhow/Lore2Art.git
cd Lore2Art
python skills/lore2art/start-ui.py --data-dir .lore2art
```

需要 Python 3.10+；Windows 可使用 `py -3`。在本地客户端中打开克隆出的文件夹，先让 AI 阅读 [LOCAL_HANDOFF.md](LOCAL_HANDOFF.md)。UI 是暂存的功能原型，等待用户提供设计。


## 安装和使用

需要 Python 3.10+。在你希望使用它的项目根目录执行以下命令（将 `/path/to/Lore2Art` 替换为本仓库实际路径）：

```sh
mkdir -p .claude/skills
cp -R /path/to/Lore2Art/skills/lore2art .claude/skills/lore2art
python .claude/skills/lore2art/scripts/lore.py init
python .claude/skills/lore2art/scripts/lore.py serve
```

首次初始化添加源模板，重复执行保留修改。数据默认放在**当前工作目录**的 `.lore2art/library.sqlite`，也可在命令前加 `--db /absolute/path/library.sqlite`。请给使用项目的 `.gitignore` 添加 `.lore2art/`，不要默认提交百科图片或个人资产。升级时先备份旧 skill，再复制替换，数据库独立保留。

本地运行后在自己的浏览器打开 `http://127.0.0.1:8765`。云环境中的回环地址仅用于内部检查，不是可分享预览地址。界面提供源添加／修改／禁用／移除、百科搜索采集、JSON 人工导入、参考与风格／配方查看。设计风格借鉴源管理工具的侧栏、卡片与开关结构，不是 Kazumi 的复制或兼容插件。

在 Claude Code 中调用 `/lore2art`，或提出“用 lore2art 帮我设计一组角色”。其他宿主按其 skill 安装方式加载整个 `skills/lore2art` 目录。宿主需要执行脚本、访问所选站点；视觉核验与出图还需要宿主有看图和图像生成能力。纯聊天环境可阅读指令，但不能因此自动获得本地工具能力。

## 当前已实现

- 可移植的完整创作流程和开场引导，附数据契约、资产扩展说明。
- SQLite 源管理，文本检索、版本化图文条目、图片下载和 SHA-256。
- MediaWiki API 小批量搜索／采集（正文与图片元数据）；人工 JSON 导入。
- 风格卡／配方版本保存；验证参考版本、禁用源和融合权重。
- 不依赖第三方包的本地管理网页；不需要安装模型或 GPU。

预置中文维基百科 API，及萌娘百科、终末地 Wiki、星穹铁道 Wiki 的**未启用配置模板**。后三者未硬编码未知 API：名称不是唯一站点，且不保证都是 MediaWiki。选定具体站点、核实 API 和使用规则后再启用；非 MediaWiki 可使用新增的公开 HTML 基础采集；复杂站点需进一步适配或人工导入。Wikipedia 图片常在 `upload.wikimedia.org`，网络设置还需允许实际百科域名与图片域名。不要绕过访问控制。

本版没有实现：多站点通用爬虫、向量索引、自动视觉聚类、图像模型服务、MCP server、VRoid／DAZ 自动装配。由宿主 AI 执行匹配、看图、聚类和提示词编排；只有实际连通了生成工具才能出图。“神性”“冷锋”由用户定义，不预设它们的含义。

## 常用命令

下例均从项目根目录运行；若是安装后的项目，将 `skills/lore2art` 换成 `.claude/skills/lore2art`。

```sh
python skills/lore2art/scripts/lore.py init
python skills/lore2art/scripts/lore.py sources
python skills/lore2art/scripts/lore.py set-source source.json
python skills/lore2art/scripts/lore.py search wikipedia-zh '角色名'
python skills/lore2art/scripts/lore.py ingest wikipedia-zh '具体条目标题'
python skills/lore2art/scripts/lore.py import-ref reference.json
python skills/lore2art/scripts/lore.py refs --query '船长'
python skills/lore2art/scripts/lore.py get ref REF-example 1
python skills/lore2art/scripts/lore.py download REF-example
python skills/lore2art/scripts/lore.py save-style style.json
python skills/lore2art/scripts/lore.py save-recipe recipe.json
```

`source.json` 示例（先验证端点再启用）：

```json
{"id":"wikipedia-zh","name":"中文维基百科","kind":"mediawiki","endpoint":"https://zh.wikipedia.org/w/api.php","enabled":true}
```

查看 [Skill](skills/lore2art/SKILL.md)、[数据格式](skills/lore2art/references/data-contract.md)、[资产模式](skills/lore2art/references/assets.md)、[技术取舍与类似项目](DESIGN.md)。

## 验证

```sh
python -m unittest discover -s tests -v
```

离线测试验证数据库版本、源禁用约束、配方校验、模拟百科采集及本地 HTTP 操作，不表示真实百科访问或图像生成已经验证。

## 导入已有 Excel＋图包

新增标准库导入脚本，不需要安装 openpyxl。先用 `set-source` 建立启用的 `manual` 类型源，再运行：

```sh
python skills/lore2art/scripts/import_xlsx.py 干员信息汇总.xlsx \
  --db .lore2art/library.sqlite --source-id uploaded-endfield \
  --sheet 干员TAG信息 --title-column 干员名 --image-dir ./终末地立绘图
```

有嵌入图片的表格按 oneCellAnchor／twoCellAnchor 行位置配对；其他图片按角色名或 `--filename-column 图片文件名` 对应文件。保留原字段、表格哈希、工作表和行号，图片复制到库旁的 `images/`。重名拒绝自动合并，缺失／歧义进入报告，公式不执行也不读取可能过时的计算缓存。不支持所有 Excel 图片机制（例如 IMAGE 公式和无行锚点图片）。导入之后仍须看图确认类型、用途和内容，不把配对成功当作语义验收。

源管理网页可点击查看导入的本地图片；导入操作当前使用 CLI。见 [案例工作流规则](skills/lore2art/references/workflow-evidence.md)。

## 本轮采集与资料包交付

每次从当前创作意图重新选源建库，没有固定审美。旧数据仅在用户选择复用时采用。JOJO／写实／广告插画／像素／Roblox 等按媒介分别采集和验收；人物性格的举例不自动转成画面剧情。

```sh
python skills/lore2art/scripts/export_pack.py \
  --db .lore2art/library.sqlite --source-id 本轮源ID --output 本轮参考资料包.zip
```

包内有图片、图文对齐 CSV／JSON、来源和完整性报告；只含所选源。缺图标 partial，无记录时拒绝生成空数据包。导出器不代替采集和看图。若本轮来源因网络限制无法访问，应先完成支持的独立工作并报告精确阻塞，不沿用旧作品风格冒充完成新创作流程。

## 勘察其他百科和公开网页

源管理支持 `public-web`，endpoint 填实际站点主页（HTTPS）。启用后：

```sh
python skills/lore2art/scripts/collect_web.py --db .lore2art/library.sqlite probe moegirl
python skills/lore2art/scripts/collect_web.py --db .lore2art/library.sqlite discover moegirl https://zh.moegirl.org.cn/具体列表
python skills/lore2art/scripts/collect_web.py --db .lore2art/library.sqlite page moegirl https://zh.moegirl.org.cn/具体条目
```

上述 URL 是调用格式示例，不代表站点已连通。脚本检查公开 API 候选、提取同站链接，或按 robots 规则采集公开 HTML 正文与候选图片。候选链接需筛选，图片需验证；不自动遍历全站、不执行 JS、不绕过登录／验证码。错误报告区分代理 CONNECT 拒绝和站点 HTTP 错误，避免把网络限制误诊为某个百科不支持采集。

## 两栏资产管理界面

运行 `python skills/lore2art/scripts/lore.py init` 和 `python skills/lore2art/scripts/lore.py serve` 后，打开本机浏览器的 `http://127.0.0.1:8765`：

- 左栏：百科源自定义名称、搜索、添加、修改、启停；右栏：资料包名称、标签、筛选、预览、下载。
- 两栏分别滚动，下方滑块可调整宽度；小屏幕自动上下排列。
- 可导入 ZIP 或选择资料包文件夹。标准索引可看图文，旧包先以“待对齐”入库，不自动猜测关系。
- 标签和自定义名称随下载 ZIP 携带；重复导入保留编辑结果。导入不会覆盖当前工作库或自动套用包的审美。
- “移出目录”保留原始副本；数据保存在运行目录的 `.lore2art/`，迁移时连同数据库和子目录一起备份。

界面原生导入及下载由本地 Python 服务提供，不要求 MCP、模型服务、Node 或额外 Python 包。首次启动需要 Python 3.10+。文件夹导入推荐近期 Chromium／Chrome／Edge；单次上限64 MiB。

格式示例与旧包转换规则见 [资料包规范](skills/lore2art/references/pack-format.md)。规范只约定索引、路径和溯源；作品字段保留差异。网络采集仍取决于你的网络与站点的公开访问规则，浏览器可访问不保证自动采集可用。

独立下载包可直接在解压后的 `lore2art` 目录运行 `python start-ui.py`；不依赖 Claude Code 安装。详细说明见 [本地启动](skills/lore2art/LOCAL-START.md)。


## 许可证

Lore2Art 的原创代码、技能说明和项目文档采用 [MIT License](LICENSE)。此许可范围也适用于安装包中对应的原创内容。

- Lore2Art 品牌素材，包括 GeekVer 标识和插件图标，保留权利。
- 终末地和攻壳机动队 SAC_2045 案例中的第三方图片及其他第三方内容遵循各自的权利和许可。来源见案例索引。MIT 不授予这些内容的再分发权。
- 第三方 Phosphor 图标遵循其[随附许可证](skills/lore2art/scripts/icons/LICENSE.txt)。
