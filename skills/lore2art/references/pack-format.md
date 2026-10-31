# 资料包格式 v1：统一外壳，保留作品差异

规范的目标是让资料包可浏览、可检索、可携带和复用，不是统一百科写法或审美。只统一标识、图文路径与溯源；原始字段与新分析可以共存。

## 最小目录

```text
我的资料包/
  manifest.json
  references.json
  references.csv          # 可选，给人阅读
  images/
    character-a.png
  lore2art-catalog.json    # 可选，管理器保存名称与标签
  原始资料.xlsx           # 可选，保留原文
```

文件夹可直接导入，也可把整个文件夹压为 ZIP；索引所在的目录是包内相对路径的基准。无需把文件散放到 ZIP 根目录。文件夹导入会复制为 ZIP 留存，不依赖原文件夹一直存在。

### manifest.json

```json
{"format_version": 1, "work": "作品名", "description": "本次资料范围与采集说明"}
```

`format_version` 为当前必需的协议字段；其余字段可扩展，例如作者、来源、采集时间、发现条目数与失败清单。采集工具的已有导出器自动生成更完整的 manifest。

### references.json

```json
[
  {
    "id": "REF-character-a",
    "title": "角色A",
    "source_id": "my-wiki",
    "page_url": "https://example.org/character-a",
    "raw_fields": {"百科原字段": "原值", "某作品特有能力": "保留原样"},
    "inferred_tags": ["设计分析，非原作事实"],
    "images": [
      {
        "package_path": "images/character-a.png",
        "caption": "角色全身图",
        "role": "unclassified",
        "verified": false,
        "license": "unknown"
      }
    ]
  }
]
```

最小条目要求稳定且唯一的 `id`、`title` 和 `images` 列表。其他字段不必每部作品都有；`raw_fields` 可保留任何作品字段。采集工作流应补充来源、时间、版本、事实／摘要／推断归属与图片 hash。图片有 `sha256` 时管理器验证它，不匹配就拒绝作为有效索引导入。变体、皮肤和同名人物使用不同 ID。

不同媒介另有自己的数据：角色的种族／职业、广告插画的构图／视觉主题、像素资产的分辨率／UV、材质的通道／平铺性。它们无需硬塞进共同字段。

新导出的可读图像别名按[立绘后缀规则](artwork-naming.md)区分s形态/t皮肤/j立绘/d差分。JSON保留基础人物与各变体的父子ID及来源原名；多个图像关联到同一基础人物，不因同名自动合并事实。既有哈希文件名仍可读取，迁移须同步package_path并验证SHA256，不强制重命名历史包。

### lore2art-catalog.json

```json
{"format_version": 1, "name": "自定义资料包名称", "tags": ["角色", "待标注"]}
```

这是管理元数据，不是审美指令。管理器下载 ZIP 时附带它；在另一台机器导入时恢复名称和标签。保存在管理器中的原始上传文件不会因此被改写。

V11还保存`artists`规范人物记录、`artist_links`（artist_id/role/scope）及`face_profile`四项说明（features/bone_structure/coloring/lighting）。画师别名导入后归一，包关联不复制人物记录，不自动给所有图片指定作者。收藏和当前项目的主库/基础库选择只在本地持久化，不随包迁移。

## 导入状态

- `indexed` / 图文已对齐：索引可读且每条都有存在的本地配图。它不代表图片语义、视觉质量、官方属性或许可已经通过审核。
- `partial` / 索引待补齐：能读取标准索引，但某些条目还没有本地图像。
- `raw` / 原始资料待对齐：旧图片包、Excel 包等也可先收录、命名、打标签和下载；不会凭文件夹布局猜测图文关系。

不能读取、危险路径、声明的图片缺失或 hash 错误会明确报错，不冒充成功。未知格式版本可以作为 raw 留存。当前不递归解析包内 ZIP，也不自动把任意 Excel 转成标准索引；已有表图包可使用 import_xlsx.py＋export_pack.py 完成对齐和规范化。

## 本地管理行为

- 百科源与资料包独立：停用源不删除已收集资产；导入包不自动启用网络源或覆盖当前工作库。
- 同一 ZIP 精确重复导入复用现有目录项并保留标签。相同文件夹内容以固定顺序与时间压包，重复导入去重。
- 资料包名称、标签和存储目录不决定创作风格；每轮由当前需求选择。
- ZIP 最大256 MiB、展开最大512 MiB；文件夹原始文件合计最大256 MiB、最多5000个。导入后占用磁盘，移动原文件不会影响副本。
- “移出目录”保留原始副本，不宣称释放磁盘。
- 文件夹选择依赖浏览器 directory picker，推荐近期 Chromium／Chrome／Edge；不支持时可压为 ZIP 导入。
