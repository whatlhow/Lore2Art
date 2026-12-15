<p align="center">
  <img src="assets/branding/lore2art-geekver.svg" alt="Lore2Art GeekVer" width="128" height="128">
</p>

# Lore2Art

一句话一张稿，**为 AI 美术创作建立资料库，自动匹配参考图。**

先用资料库自动选图，跳过漫长又无聊的手动垫图。一次也可以生成四名系列角色，在同一张图里比较身高、剪影和职业差异。

[下载完整版 v0.9.0](dist/lore2art-plugin-v0.9.0.zip) · [看图文工作流](docs/REFERENCE_WORKFLOW.md)

## 创作案例

| 鲨鱼头 | 艾默拉 | 绿发红瞳水手服少女 |
| --- | --- | --- |
| <img src="assets/examples/shark-head.png" alt="鲨鱼头角色定妆照" width="240"> | <img src="assets/examples/amora.png" alt="年轻艾默拉定妆照，五指修正版" width="240"> | <img src="assets/examples/green-sailor.png" alt="绿发红瞳水手服少女上半身稿" width="240"> |

**船长四人组** · 参考《明日方舟：终末地》资料库的系列立绘

用资料库替代长篇风格提示词。保留同一组角色设定，切换或补充参考库，就可以比较不同版本的剪影、服装和配色。

<table>
  <tr>
    <td rowspan="2" width="22%"><img src="assets/examples/crew-coldfront.jpg" alt="冷锋方向四人组" width="180"><br><sub>冷锋方向</sub></td>
    <td rowspan="2" width="56%"><img src="assets/examples/endfield-crew.jpg" alt="参考终末地创作的船长四人组主图" width="500"><br><strong>主图 · 终末地资料库参考</strong></td>
    <td width="22%"><img src="assets/examples/crew-early.jpg" alt="船长四人组的早期探索" width="180"><br><sub>早期探索</sub></td>
  </tr>
  <tr>
    <td><img src="assets/examples/crew-divinity.jpg" alt="神性方向四人组" width="180"><br><sub>神性方向</sub></td>
  </tr>
</table>

<sub>以上案例创作于 GPT‑6 Sol、GPT‑6.1 与 GPT Image 2 时期。</sub>

## 打开资料库面板

**Windows**　安装 Python 3.10 或更新版本，解压完整版，双击里面的 **启动Lore2Art.bat**。从 GitHub 下载整个仓库时，双击仓库根目录里的同名文件。浏览器会打开 [本地面板](http://127.0.0.1:8765/)；用完双击同目录的 **停止Lore2Art.bat**。

**macOS / Linux**　[查看本机启动指南](skills/lore2art/LOCAL-START.md)。

面板可以浏览和导入资料库、管理百科源，以及为每个项目选择当前引用库和基础资料库。完整版首次启动时会载入《明日方舟：终末地》和《攻壳机动队 SAC_2045》两套示例。

## 在 Codex 中使用

按 [本地插件安装指南](https://developers.openai.com/plugins/build/plugins#install-a-local-plugin-manually) 添加解压后的 `lore2art` 文件夹。在对话里说「打开 UI 面板」，也可以直接双击启动脚本。面板管理参考资料，出图由对话所用的图像工具完成。

### <img src="docs/library-icon.svg" width="20" height="20" alt=""> 搜一次，下次接着用

资料库把 AI 从网上找到的百科条目、作品原图和出处对应起来，保存到本地。你只需说清楚想收集什么。插件会引导 AI 检索、筛选和整理，自动把作品名、出处和分类写入可用 Excel 打开的数据表，并与参考图一起保存。

假如你喜欢米山舞插画里的光影和人物动态，可以在 Codex 里输入：

> 帮我收集米山舞的作品资料库，优先挑能看清光影和人物动态的图。

收集完成后，米山舞资料库会出现在本机的 UI 面板里，即使换了对话也能继续用。下次做角色定妆照，在面板里选中米山舞资料库，把它加入项目的「当前引用库」。选好库后，一句话交代角色性格、发色、瞳色和服装即可。AI 会按角色需求和接口可用的图片位置选图，无需手动垫图。

参考图按本轮需要和工具容量选择。迭代时，已获认可、需要继续修改的稿件也占一个输入位置。多张原图可以拼成可读的参考板。AI 登记本轮实际传入的文件后，可在 UI 的「生成项目记录」里点「查看实际引用」。

**更推荐直接说你想画什么，并指明参考风格。**

> 参考米山舞的画风，画一位穿水手服、绿发红瞳、神情娇羞的少女。

AI 会先查适合本轮的现有资料库，按需补充或建库，再选图生成。**创作过程中建好的资料库照常保存，下次可在 UI 里选用。**

每个资料库都可以导出为 ZIP，也可以在面板里重新导入。

这套方法也适用于工业设计。想借鉴博朗（Braun）的产品设计，可以让 AI 收集收音机、剃须刀等产品的照片和设计资料，再在做新产品概念时调用，用来参考外壳比例、旋钮布局和材质搭配。

**模型建议**　如果 Codex 提供 GPT-6 Sol，可用它建库。遇到来源分散、需要核对原图或筛选代表作的任务，可以适当提高推理强度。

## DeepSeek Harness

该版本作者未做实际测试，仅提供。下载 [Harness 版 v0.9.0](dist/lore2art-harness-0.9.0.tgz)，在 DSH 的「设置 → 插件 → 添加」填入该文件的绝对路径，然后重启对应的配置。也可用 `dsh plugin add <TGZ绝对路径>` 安装。

Lore2Art 负责建库、选图和记录引用。要在 DSH 对话里出图，再启用能读取工作区参考图的生图工具，例如配置了 Seedream 的 [dsh-image-gen](https://github.com/shanliuling/dsh-image-gen)。生成后，Lore2Art 可为归档 PNG 写入引用库名称，并在本地面板读取。

## 其他下载

- [纯插件 v0.9.0](dist/lore2art-plugin-v0.9.0-pure.zip) · 含技能和面板，适合自己导入资料。
- [仅案例 v0.9.0](dist/lore2art-examples-v0.9.0.zip) · 解压后得到两个资料库，在面板里分别导入。

[资料库格式](skills/lore2art/references/pack-format.md) · [版本记录](VERSIONS.md)

原创代码、技能说明和文档采用 [MIT 许可证](LICENSE)。品牌图标保留权利，第三方案例素材遵循各自的许可，图标库见 [Phosphor 许可证](skills/lore2art/scripts/icons/LICENSE.txt)。
