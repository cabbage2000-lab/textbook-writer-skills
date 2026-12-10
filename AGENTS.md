# AGENTS.md

本文件是 Codex CLI 及其他读取 `AGENTS.md` 的宿主在本仓库中的项目级指令入口，作用与 `CLAUDE.md` 面向 Claude Code 平行——`CLAUDE.md` 面向"改 skill 时的工程约束"，本文件面向"如何在本仓库启动并运行这套 skill"。

它是**未安装时的兜底路径**：已按 README「快速开始」装了插件（`codex plugin add textbook-writer@textbook-writer-skills`）或把 `skills/` 复制进宿主 skills 目录的，宿主会自行加载 6 个 skill，不必依赖本文件的路由表；在本仓库目录里直接开干、什么都没装时，按本文件走同样成立。

## 本地内部资料

`docs/` 下全部为内部资料，包括架构图、ADR、发布指南、PRD、调研与质检报告。该目录整体由 Git 忽略，不得将其加入版本管理、GitHub 源码或发布附件。公开 README 使用仓库内可分发的技能与脚本作为引用入口。

## 这是什么

本仓库是一套以 UbD 逆向设计为内核的教材写作 skill 组合（学科无关内核 + 可插拔学科档案，内置 `stem`、`humanities`、`economics` 三份）：1 个主 skill（`textbook`）编排 3 个子 skill，驱动"教学定位 → UbD 预期结果 gate → 章节树 gate → 逐章写作 → 审核定稿"五阶段流程；两个独立入口分别规划工作目录（`textbook-init`）和从教材或教师材料编写课时教案（`textbook-lesson-plan`）。6 个 skill 是一个整体组合，跨 skill 以相对路径互相引用，需整体使用，不得只启用其中一个而忽略其余。

## 触发路由：用户想做什么，就读哪个 SKILL.md

宿主未安装本套 skill 时不会自动加载它们的 frontmatter。收到以下意图时，直接读取对应文件并严格遵循其指令执行：

| 用户意图（触发词示例） | 读取并遵循 |
| --- | --- |
| 写整本教材 / 用讲义写教材 / 将已定稿教材导出为 Word / 续写已有教材项目 / 修订教材项目里的第 X 章 / 审校全书或专项检查全书目标与习题 | `skills/textbook/SKILL.md` |
| 设计教材大纲 / 教材规划 / 课程体系设计 | `skills/textbook-outline/SKILL.md` |
| 独立写一章 / 按大纲单写这一章 / 只修订一份独立章稿 / 审校指定章或只查这章的习题能否检验学习目标 | `skills/textbook-chapter/SKILL.md` |
| 出几道题 / 给这一章生成例题 | `skills/textbook-exercises/SKILL.md` |
| 根据教材章节备课 / 用教师讲义、笔记或错题独立写教案 / 结合教材和作业备课 | `skills/textbook-lesson-plan/SKILL.md` |
| 初始化教材项目 / 创建或规划教材工作目录 | `skills/textbook-init/SKILL.md` |

## 跨 skill 调用桥接

各 SKILL.md 内部已写明"使用 Skill 工具调用对方 skill；若 Skill 工具不可用或未注册，直接读取对方 SKILL.md 并严格遵循其指令执行"的降级路径（见主流程的「阶段 1–3」「阶段 4」及单章写作的题目生成步骤）。没有 Skill 工具的宿主天然命中这条降级分支：主 skill 调子 skill、子 skill 相互调用时，都直接读取被调用方的 SKILL.md 并遵循执行，无需任何额外适配。另一处同款降级是 `textbook-outline`、`textbook-init` 的一轮提问——宿主没有 AskUserQuestion 一类结构化提问工具时，降级为编号提问、等待文本回复，收集到的信息完全一致。

## 三条红线（细节以对应 SKILL.md / `handoff-contract.md` 为准，此处只提醒不重述）

1. **双 gate 必须停**：阶段 2（UbD 五件套）、阶段 3（章节树+梯度报告）必须等作者明确确认才能推进，任何"流程优化"都不得绕过或自动确认。
2. **每题必验，不许假装**：例题与习题的答案必须按所用**学科档案**第 2 节定义的手段实际核对后才能输出（`stem` 档案 = 真算复核）；确实验证不了的，必须明确标注 `⚠️ 需作者确认`，绝不能在没有验证的情况下假装已验证。档案能定义"用什么方式验证"，不能定义"是否需要验证"。
3. **状态单一写者**：`.progress.json` 只由 `textbook`（主 skill）读写，子 skill（`textbook-outline`、`textbook-chapter`、`textbook-exercises`）一律不碰这个文件。

契约、落盘布局、状态机的完整权威定义见 [skills/textbook/references/handoff-contract.md](skills/textbook/references/handoff-contract.md)；学科差异（题型集、验证手段、认知动词、章内段义）的收口处是 [skills/textbook/references/subject-profile-spec.md](skills/textbook/references/subject-profile-spec.md)，阶段 1 判定档案、逐章透传，内置三份：`stem`（答案可复算的学科）、`humanities`（答案取决于论证、但引文与史实可核查的学科）、`economics`（模型题可复算、统计数据须核对来源，两类在同一本书里交织）。

## WorkBuddy 开放平台打包与上传经验（2026-11-05）

适用于用户要求制作、更新或上传 WorkBuddy 专家包时。来自本仓库与 `paper-tutor-skills` 的近期打包实践及官方规范核对；**当前证据是本地打包与测试通过，不是平台上传、审核或上线成功**。完整操作与宿主验收清单保存在本地内部资料 `docs/guides/workbuddy-publishing.md`，此处保留后续执行时容易踩坑的约定。

### 先区分分发入口

- 本套件采用**一个专家内置六个技能**，上传到开放平台的**专家（Agent）**入口，`expertType: "agent"`。独立技能 ZIP、专家 ZIP、专家团不是同一种上传资产；不要将六个独立技能包当作专家包提交。
- 仓库原有 `.codebuddy-plugin/` 是插件市场安装清单；开放平台专家包另由 `packaging/workbuddy/` 与打包脚本生成。不要为了补专家字段而改坏三宿主清单一致性，也不要把 SkillHub 的字段要求直接当成 WorkBuddy 上传规范。
- 本项目六个技能有跨目录引用，必须完整同级打包。参考项目的结构可借鉴，名称、文案、依赖和许可需按当前项目填写；本项目沿用 MIT，不照抄论文项目的非商业许可。

### 元数据与资源中容易遗漏的项

| 检查项 | 执行约定 |
| --- | --- |
| 专家标识与 Agent | `plugin` 与 `name` 一致；`agentName` 对应 `agents/<agentName>.md` 及其 frontmatter `name`；单专家不加 `teamInfo` |
| 两处技能声明 | `plugin.json.skills` 写目录路径，如 `./skills/textbook`；Agent frontmatter 的 `skills` 写名称，如 `textbook`，不是路径；两处与包内六个入口一致 |
| 双语市场资料 | `displayName`、`profession`、`displayDescription`、`defaultInitPrompt` 均有 `zh`/`en`；中文展示简介 40–50 字；标签与快捷提示各 3 条；默认提示与第一条快捷提示一致 |
| 作者、版本与分类 | 作者含真实姓名或组织名及联系邮箱；本包沿用参考项目已公开联系信息。版本、许可、主页从项目清单生成；本项目分类为 `15-Education`，其他项目按实际领域选择 |
| 包内技能字段 | 保留 `name`、`description`、`version`，在生成包中补齐 `display_name`、`display_name_en`、`description_zh`、`description_en`、`author`；不要把这些字段反写原技能以迁就上传 |
| 头像 | 配置引用的文件必须真实入包；512×512 PNG/JPG、不超过 500 KB。本构建器采用 PNG；保存项目内最终文件及生成提示词，不能只引用临时位置或生成工具的默认目录 |
| 工具与连接器 | 不自行添加 Agent `tools` 权限。只有工作确实依赖连接器时才声明依赖；教材专家无需为打包额外配置 MCP |

平台规则会更新；后续发布前核对[专家规范](https://open.workbuddy.cn/docs/expert)和[技能规范](https://open.workbuddy.cn/docs/skill)。参考项目曾发现官方示例 ZIP 缺少所引用头像，且分类、简介与当时字段表不一致：**示例只用于理解结构，不能代替字段校验与文件检查**。

### 保留原技能行为，验证真实上传附件

- 专家源资料维护在 [packaging/workbuddy/](packaging/workbuddy/)，构建入口为 [scripts/package_workbuddy_expert.py](scripts/package_workbuddy_expert.py)。技能正文、交接契约和其他资源保持原内容，相对路径保留；专家只增加路由与宿主适配，不绕过双 gate、逐题验证或主流程独占状态规则。
- 安装目录和用户教材工作目录是两回事。相对资源按所在文件解析，脚本先定位绝对路径，教材产物写入用户项目。没有 Skill/结构化提问工具时沿用本仓库已有降级路径。
- 打包脚本只收录 Git 已跟踪的 `skills/` 资源，读取当前工作区内容；新资源需先纳入版本管理，否则可能漏包。专家资料按明确列表加入，缓存、私有配置、测试输出不进入 ZIP。`source_commit` 不代表工作区内容已提交，结合 manifest 的工作区标记与逐文件哈希追溯。
- 验证实际 ZIP：六个技能和所有引用资源齐全、许可正确、原正文未改变、解压后路径可用；在独立用户目录实际运行 Word 提取脚本。仅检查源目录存在或脚本 `--help` 成功不能替代运行验证。
- 本次测试发现，链接校验只匹配 `references/` 会漏掉档案索引中的 `profiles/economics.md`；已补上 `profiles/` 检查及缺文件反例。以后新增资源路径类型时检查是否也被覆盖。
- 源码技能和 WorkBuddy 生成包的 frontmatter 白名单不同：源码用原结构校验器，生成包用平台字段及 ZIP 集成测试；不要因通用校验器不认识市场字段就删掉必填项。

```bash
python3 scripts/validate_skills.py
python3 -m unittest discover -s tests -v
python3 scripts/package_workbuddy_expert.py
git diff --check
```

产物为 `dist/workbuddy-expert/textbook-writer-expert-<version>.zip`、`manifest.json`、`SHA256SUMS.txt`。GitHub 发版排除整个 `dist/workbuddy-expert/`，其中任何文件都不上传为 GitHub Release 附件。作者要求上传到 WorkBuddy 开放平台时，只向专家入口提交 ZIP，另外两份留在本地核对元数据与哈希。相同输入在相同构建环境中应得到相同 ZIP；`dist/` 不入库，源资料和脚本入库。

### 上传与状态记录

制作附件与上传是不同任务，按用户已授权范围执行；已授权上传时无需重复索要同一步授权。已有同标识资产时使用版本更新入口。后台解析后核对市场资料、头像、版本和技能声明，再按发布指南实测自然语言路由、双 gate、续写、真实核验和安装路径，记录资产 ID、版本、审核状态及证据。

汇报时分别说明“本地构建通过 / 平台解析成功 / 宿主实测通过 / 已提审 / 已发布”，只报告实际完成的状态，不把其中一步当作后续步骤成功。2026-11-05 本仓库已通过结构校验、64 项测试、ZIP 可复现检查与解压后 Word 提取实测；平台上传、后台解析、WorkBuddy 行为验收、提审与发布尚未执行。后续获得新证据时更新本节与发布指南。
