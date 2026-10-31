# 项目选择与真实生产记录

## 新项目与旧记录

用户明确开始一轮新的角色生成时，新建项目，不自动继承上一项目的来源、主库、基础库或风格。修改同一张图的发型、眼镜等保留在该项目。UI全局目录保留历史资产，当前项目来源单独选择；收藏是检索标签。来源启用/项目选用、包主库/基础库用途、实际被传入工具的参考是三种不同事实。

UI顶部可新建/切换项目。命令行入口：

```sh
python scripts/lore.py --db <数据目录>/library.sqlite project-start <项目.json>
python scripts/lore.py --db <数据目录>/library.sqlite project-context
python scripts/lore.py --db <数据目录>/library.sqlite reference-plan
```

项目JSON示例（ID替换为实际存在的来源与包；没有选项就用空数组）：

```json
{"id":"PRJ-new-character","title":"本轮角色","work":"指定作品","source_ids":[],"active_pack_ids":[],"foundation_pack_ids":[]}
```

采集API拒绝当前项目未选来源。显式选中的本地资料包允许读取其索引条目，即使其来源不在本项目的联网来源列表；这不启用该来源的网络采集。生成前重新读取项目和reference-plan，ready配方固定其快照；跨项目不能沿用旧引用。

## 生图后登记

宿主调用生成工具后，依据真实调用参数和返回文件填记录，不能根据提示词里的作品名、候选清单或UI勾选推断“实际用了”。把图像保存到数据目录，再登记：

```json
{"project_id":"PRJ-new-character","id":"g1","title":"初稿","tool":"实际工具名","actual_input_paths":["<绝对路径/参考.png>"],"output_paths":["<绝对路径/生成.png>"],"prompt_file":"<绝对路径/提示词.txt>"}
```

```sh
python scripts/lore.py --db <数据目录>/library.sqlite record-generation <记录.json>
```

文件归档于`projects/<项目ID>/`：project.json、assets、generations、prompts；图像按哈希去重，保留原文件名。编辑时输入的上轮生成图仍标生成稿。回填旧日志标`recorded_from_existing_log:true`，不能冒称旧图由新UI生产。此接口没有自动拦截宿主生图调用、唤醒空闲智能体或修改已提交任务。

UI“项目记录”显示每次实际输入/输出；“添加源”可选历史项目，一键生成并收录临时ZIP图文库。临时库保留生成稿/原作参考类别，生成稿不具备原作画风资格；原作图只有具备原生证据才允许作画风依据。临时库可复用，但不冒充完整作品库，也不自动进入主库。

## 全库元数据

画师为全局规范记录，别名映射到同一ID；如左/Hidari归为`hidari`。包只关联ID、职责及适用范围，显示`画师：左（Hidari）`单一标签。包级标签不为客串、其他画师或未知图片自动背书；逐图原生/画师证据仍决定画风资格。

统一使用本地Phosphor Regular线性图标；收藏选中按用户要求用同套Filled实心心形。拖拽柄只处理排序指针，整卡浮起、邻卡平滑让位；文字/图片源顺序及主库/基础库顺序分别保存。
