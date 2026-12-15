<p align="center">
  <img src="assets/branding/lore2art-geekver.svg" alt="Lore2Art GeekVer" width="128" height="128">
</p>

# Lore2Art

**为 AI 美术创作整理参考图的本地资料库。** 把作品设定、原图和出处存成可复用的资料库，再为五官、服装、姿态等指定参考。

[下载完整版 v0.9.0](dist/lore2art-plugin-v0.9.0.zip) · [看图文工作流](docs/REFERENCE_WORKFLOW.md)

## 打开资料库面板

**Windows**　安装 Python 3.10 或更新版本，解压完整版，双击里面的 **启动Lore2Art.bat**。从 GitHub 下载整个仓库时，双击仓库根目录里的同名文件。浏览器会打开 [本地面板](http://127.0.0.1:8765/)；用完双击同目录的 **停止Lore2Art.bat**。

**macOS / Linux**　[查看本机启动指南](skills/lore2art/LOCAL-START.md)。

面板可以浏览和导入资料库、管理百科源，以及为每个项目选择当前引用库和基础资料库。完整版首次启动时会载入《明日方舟：终末地》和《攻壳机动队 SAC_2045》两套示例。

## 在 Codex 中使用

按 [本地插件安装指南](https://developers.openai.com/plugins/build/plugins#install-a-local-plugin-manually) 添加解压后的 `lore2art` 文件夹。在对话里说「打开 UI 面板」，也可以直接双击启动脚本。面板管理参考资料，出图由对话所用的图像工具完成。

### 搜一次，下次接着用

资料库把 AI 从网上找到的百科条目、作品原图和出处对应起来，保存到本地。你只需说清楚想收集什么。插件会引导 AI 检索、筛选和整理，自动把作品名、出处和分类写入可用 Excel 打开的数据表，并与参考图一起保存。

假如你喜欢米山舞插画里的光影和人物动态，可以在 Codex 里输入：

> 帮我收集米山舞的作品资料库，优先挑能看清光影和人物动态的图。

收集完成后，米山舞资料库会出现在本机的 UI 面板里，即使换了对话也能继续用。下次做角色定妆照，在面板里选中米山舞资料库，把它加入项目的「当前引用库」。AI 会读取项目的选库设置，从中挑出适合这次创作的参考图。

每个资料库都可以导出为 ZIP，也可以在面板里重新导入。

这套方法也适用于工业设计。想借鉴博朗（Braun）的产品设计，可以让 AI 收集收音机、剃须刀等产品的照片和设计资料，再在做新产品概念时调用，用来参考外壳比例、旋钮布局和材质搭配。

**模型建议**　如果 Codex 提供 GPT-6 Sol，可用它建库。遇到来源分散、需要核对原图或筛选代表作的任务，可以适当提高推理强度。

## 其他下载

- [纯插件 v0.9.0](dist/lore2art-plugin-v0.9.0-pure.zip) · 含技能和面板，适合自己导入资料。
- [仅案例 v0.9.0](dist/lore2art-examples-v0.9.0.zip) · 解压后得到两个资料库，在面板里分别导入。

[资料库格式](skills/lore2art/references/pack-format.md) · [版本记录](VERSIONS.md)

原创代码、技能说明和文档采用 [MIT 许可证](LICENSE)。品牌图标保留权利，第三方案例素材遵循各自的许可，图标库见 [Phosphor 许可证](skills/lore2art/scripts/icons/LICENSE.txt)。
