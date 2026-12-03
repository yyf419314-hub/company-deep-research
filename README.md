# 上市公司深度投研 / Company Deep Research

把单家上市公司的投研过程标准化为 **7 个阶段 + 4 道反情绪硬闸门**：先看原始公告，再做强制红队审查，最后给出四档分部估值与双视角交易纪律，产出 HTML 与 A4 PDF 双版本报告。

A filings-first equity research workflow for HK / US / A-share listed companies, with mandatory red-team review and four-scenario SOTP valuation.

## 快速下载与安装

* **一键直接下载（最新版 ZIP）**：[下载 company-deep-research-main.zip](https://github.com/yyf419314-hub/company-deep-research/archive/refs/heads/main.zip)
* **稳定版下载（v1.2.0 ZIP）**：[下载 company-deep-research-v1.2.0.zip](https://github.com/yyf419314-hub/company-deep-research/archive/refs/tags/v1.2.0.zip)
* **Git 克隆**：
  ```bash
  git clone https://github.com/yyf419314-hub/company-deep-research.git
  ```
* **安装说明**：下载解压后，将整个目录放入 WorkBuddy 插件目录，或将 `skills/company-deep-research/` 文件夹复制到你的 Agent 技能目录（兼容 WorkBuddy / Antigravity / Claude Code / Cursor 等支持 `SKILL.md` 的工具）；内置 6 个脚本均为纯 Python 标准库（Python 3.7+），无需 `pip install` 任何第三方依赖。

## 效果预览（腾讯控股 00700.HK 实测产出）

以下为使用本技能 `v1.1.0` 全套内置脚本实跑腾讯控股（`00700.HK`）自动生成的离线 HTML/A4 专业版首页与 SOTP 四档估值标尺图：

![腾讯控股 SOTP 估值标尺图](docs/images/preview_tencent_sotp.png)

<details>
<summary>展开查看专业研究版报告首页预览</summary>

![腾讯控股深度研究报告首页](docs/images/preview_tencent_cover.png)

</details>

## 组件

| 类型 | 名称 | 说明 |
| :--- | :--- | :--- |
| 技能 | `company-deep-research` | 主流程规范（7 阶段 + 4 道反情绪硬闸门 + 三档执行粒度） |
| 内置脚本 | `scripts/fetch_technicals.py` | 零依赖 A/港/美股量化体检脚本（东方财富主源 + 腾讯备援，支持 JSON/Markdown） |
| 内置脚本 | `scripts/fetch_filings.py` | 零依赖官方一手财报抓取与下载脚本（自动路由巨潮资讯 / 港交所披露易 / SEC EDGAR） |
| 内置脚本 | `scripts/fetch_sentiment.py` | 零依赖散户舆情抽样脚本（直抓东方财富股吧 50+ 样本热帖，并生成雪球/互动易/集思录/B站/Reddit 检索式） |
| 内置脚本 | `scripts/render_sotp_svg.py` | 零依赖 SOTP 四档估值标尺 SVG 图表生成脚本（精准比例 + 现价虚线标尺） |
| 内置脚本 | `scripts/fetch_neodata.py` | 零依赖 NeoData 可选加速脚本（WorkBuddy 环境下直取结构化财报/红队筹码/卖方一致预期，无凭证自动降级） |
| 内置脚本 | `scripts/export_pdf.py` | 跨平台零依赖 HTML → A4 PDF 导出脚本（自动探测 Edge/Chrome，规避云盘挂载坑） |
| 报告模板 | `assets/template_pro.html` / `template_elder.html` | 纯离线专业研究版（深海蓝标杆视觉 + 语义高亮）与通俗大字版 HTML/A4 模板 |
| 参考清单 | `references/sector_checklists.md` / `valuation_and_redteam.md` | 六类行业核查清单、红队质询模板、四档 SOTP 估值表与 6 条估值自检红线 |
| 连接器 | 可选 | 零强依赖，无需 MCP 即可完整运行；在 WorkBuddy 中可选启用 NeoData 加速 |

## 首次使用

技能正文不写死任何本机路径，归档目录与 PDF 临时目录都以变量引用，取值放在技能目录下的 `config.local.md`（本机私有，不随包分发；可直接复制 `config.local.example.md` 改名后填写）。

首次运行时若该文件不存在，助手会按 `SKILL.md` 第零节的表格逐项向你确认后创建。任一变量缺失不会导致流程中断，对应子步骤会被跳过并在报告末尾「数据完整性」节标注。

## 七阶段

1. 一手信源建档 + 量化技术面体检（MA / MACD / RSI / 量价结构）
2. 商业底盘与竞品时间账（含六类行业专属清单与题材妖股排雷红线）
3. 强制反方审查（红队清单 + 3 个 Kill Switch）
4. 舆论分层与谣言核查（东方财富股吧脚本抓情绪温度 + 互动易/雪球/集思录/B 站与美股 Reddit 提专业分歧）
5. 透明分部估值 SOTP 与投行目标价对照（四档测算 + 国内外投行共识对比 + 5 行 SVG 标尺图）
6. 双视角交易计划（左侧赔率 vs 右侧趋势）
7. 催化剂日历与双格式落盘（HTML + A4 PDF）

## 免责声明

本技能产出的全部内容为研究框架与信息整理，**仅供参考，不构成投资建议**。任何投资决策及其后果由使用者自行承担。

## 使用示例

装好后直接跟 AI 说就行，按需要会自动匹配不同深度：

* 快速看盘面和基本面：`帮我给 300476（胜宏科技）跑一个快捷体检`
* 完整深度研究：`按完整流程深度研究一下 09926.HK（康方生物），顺便核实一下社区传闻`
* 给家人看的版本：`把研究结果整理成一份通俗大字版 HTML 和 A4 PDF 报告`

## 反馈与交流

本人也是刚上手写开源 Skill 的新手，这个项目里肯定还有很多考虑不周、或者接口偶尔抽风的地方。如果你在使用时遇到报错、数据抓取异常，或者有想补充的行业清单和改进建议，欢迎直接在这里留言：

* 提交问题或建议：[GitHub Issues](https://github.com/yyf419314-hub/company-deep-research/issues)

看到留言我都会尽量跟进修改，感谢大家帮忙捉虫和提意见。

## 版本

- 1.2.0 — 新增零依赖 `scripts/fetch_neodata.py`（WorkBuddy 环境下支持 `--query` 与 `overview/redteam/street/full` 预设包加速财报/红队/卖方检索，非 WorkBuddy 环境退出码 2 自动降级）；`valuation_and_redteam.md` 新增 6 条估值自检硬红线；按 WorkBuddy 开放平台规范补齐 `SKILL.md` Frontmatter 并彻底去私有化配置模板。
- 1.1.1 — 修复港股高频回购公司（如腾讯 00700）在 HKEXnews 漏拉年报 Bug（合并 `t1code=40000` 财报分类查询）；`render_sotp_svg.py` 新增 `--calc-json` 确定性四档算账模式彻底杜绝模型心算与少零误差；新增落盘前 4 项数值与逻辑一致性自检门禁。
- 1.1.0 — 补齐 5 个零依赖内置脚本（技术面/一手公告/股吧舆情/SOTP SVG/PDF 导出）、升级六类行业清单（含估值主锚、先行指标、暴雷红旗与题材妖股排雷）、新增国内外投行目标价对照与双版本离线 HTML 模板。
- 1.0.0 — 首个发布版：路径参数化、依赖缺失降级、参考文档改为包内相对引用。
