# 数据与版本契约

SQLite 是本地事实来源，JSON 是跨宿主交换格式。数据库由脚本初始化；源配置与参考、风格、配方分开管理。所有时间用 UTC ISO 8601。

来源新增`text_priority`与`image_priority`，各为1–999整数或null。数值越小越先查，null表示不用作该用途。`source-plan text/image`只返回已启用且用于该用途的源。旧五字段数据库自动增量迁移为100，保留原启用状态；普通更新未提供优先级时保留已有值。优先级与角色库/风格权重分开。

来源另有`user_provided`、`provided_url`、`notes`，用于持久保存用户指定百科与用途；普通更新不传时保留。UI拖拽/置顶/上移/下移通过`/api/source-order`按当前用途重新排序，原子保存，不修改另一用途、启用状态或原始网址。`source_reviews`按source_id/version保留每次采表经验；页面结构观察与AI语义核对状态分开。

## 参考条目 JSON

```json
{
  "id": "REF-demo-captain",
  "source_id": "manual",
  "title": "示例船长（自建）",
  "page_url": "",
  "revision": "author-v1",
  "text": "示例人物事实；不要在这里混入模型推断。",
  "tags": ["船长"],
  "inferred_tags": ["沉稳可能适合简洁的轮廓"],
  "images": [{
    "url": "https://example.org/portrait.png",
    "file_page": "https://example.org/portrait",
    "caption": "作者提供的正面设定图",
    "role": "character-reference",
    "verified": false,
    "author": "unknown",
    "license": "unknown"
  }]
}
```

`tags` 只放人工确认或有出处的标签。`images[].verified` 只能在实际检查后设为 true。导入不会自动验证事实或许可。

不同形态、皮肤、阶段及立绘差分通过稳定的character_id/form_id/skin_id/illustration_id/diff_id关联，保留来源原名和progression原始标签。新交付文件后缀按s→t→j→d组合；内部哈希缓存和历史包不批量更名。完整规则见[artwork-naming.md](artwork-naming.md)。同名不等于同一人物，SP/武装的资料版本也不能无条件覆盖基础形态。

稳定 ID 相同而内容不同会产生新版本。脚本自动添加 `content_hash`、`fetched_at` 和 `version`；每一版本单独保留。下载的图片以 SHA-256 命名，不改写远端原始记录。`downloads` 命令返回的条目哈希和图片哈希应写入配方。

## 风格卡 JSON（save-style）

必填 `id`、`name`、`definition`、`members`；members 中每项为 `{"ref_id":"REF-...","version":1}`。建议 definition 为对象，包含 silhouette、geometry、palette、lighting、materials、ornament、exclude、counterexamples；缺省值表为待确认。风格定义与命名都应经用户确认。

## 批次配方 JSON（save-recipe）

```json
{
  "id": "BATCH-first-pass",
  "references": [{"ref_id": "REF-demo-captain", "version": 1}],
  "style_mix": [],
  "shared_constraints": {"palette": ["待确认"], "materials": ["待确认"]},
  "characters": [{"id": "CHAR-captain", "brief": "沉稳的船长", "anchors": [], "distinctive_features": []}],
  "generator": {"tool": "unselected", "model": "unknown", "seed": null},
  "outputs": [],
  "status": "draft"
}
```

风格融合示例：`[{"style_id":"STY-divine","version":1,"weight":0.6},{"style_id":"STY-cold","version":1,"weight":0.4}]`。引用必须存在、版本必须存在，新增配方不得使用已停用源。保存前会验证，失败不写入。配方可含 parent_recipe、prompt、negative_constraints、selected_images、conflict_resolution、feedback 等额外字段。

图片对应只是页面级关联，尚非图像语义检索。当前工具提供文本筛选与记录存取；语义匹配、看图标注、聚类和生成由宿主代理按 SKILL.md 执行。不可把这些描述成已运行的机器学习服务。

新工作流的逐人匹配及`ready-to-generate`结构见 [自动匹配与画风重构](matching-and-style.md)。该状态在保存时校验逐人性格与立场依据、指定库范围、维度权重和图片证据；缺失只可作为草稿保存，不得调用生成工具。`check-recipe`可单独返回问题而不写入数据库。旧配方不自动升级为通过状态。

每人新增`search_record`保存独立检索条件、候选ID和必要缺口；根级共享候选不替代逐人检索证据。签名等独立素材以`character-signature`角色关联，不能作为人体/服装/主画风图片使用；详见[来源经验与附属素材](source-experience.md)。人读CSV/XLSX按基础字段分列，JSON的原始facts对象继续保留。

## 数据包交付（每次新创作的独立资产）

采集后用 export_pack.py 导出，选择本轮 source-id，不默认混入其他项目。ZIP 包含 `references.csv`（可读表格）、`references.json`（精确索引）、`images/`（按哈希命名原图）、`manifest.json`（来源、实际条目数、配图数、缺失与失败清单）。JSON 的 package_path 与 CSV 图像字段对应包内图片，可离线读取。

图文导入完成只证明配对；视觉用途、原始事实和许可尚需各自确认。complete-for-selected-records 只表示所选记录已配图，不表示全站覆盖或视觉质检完成。缺图必须标 partial。没有实际采集到任何条目时拒绝导出，不用空包冒充已完成数据资产。

导出保留每条原始记录的 content_hash（数据库版本锚点），包内增加可移植路径并去除机器路径；图片单独用 sha256 校验。原始 ZIP、工作表及用户上传资料留在工作区，除非用户要求，否则不嵌入 skill 安装包。
