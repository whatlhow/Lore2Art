# 数据与版本契约

SQLite 是本地事实来源，JSON 是跨宿主交换格式。数据库由脚本初始化；源配置与参考、风格、配方分开管理。所有时间用 UTC ISO 8601。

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

## 数据包交付（每次新创作的独立资产）

采集后用 export_pack.py 导出，选择本轮 source-id，不默认混入其他项目。ZIP 包含 `references.csv`（可读表格）、`references.json`（精确索引）、`images/`（按哈希命名原图）、`manifest.json`（来源、实际条目数、配图数、缺失与失败清单）。JSON 的 package_path 与 CSV 图像字段对应包内图片，可离线读取。

图文导入完成只证明配对；视觉用途、原始事实和许可尚需各自确认。complete-for-selected-records 只表示所选记录已配图，不表示全站覆盖或视觉质检完成。缺图必须标 partial。没有实际采集到任何条目时拒绝导出，不用空包冒充已完成数据资产。

导出保留每条原始记录的 content_hash（数据库版本锚点），包内增加可移植路径并去除机器路径；图片单独用 sha256 校验。原始 ZIP、工作表及用户上传资料留在工作区，除非用户要求，否则不嵌入 skill 安装包。
