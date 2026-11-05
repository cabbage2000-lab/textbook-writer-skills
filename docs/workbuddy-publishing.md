# WorkBuddy 教材写作专家包

规则核对日期：2026-11-05。参考 `paper-tutor-skills` 已有的单专家分发方式，
本仓库生成一个「教材写作专家」，完整内置五个技能，不拆成五个独立上传包。
构建只准备本地文件，不上传、不提审。版本从项目清单读取，当前为 **0.7.0**。

## 生成上传附件

在仓库根目录执行（Python 3.10+，标准库）：

```bash
python3 scripts/package_workbuddy_expert.py
```

生成：

```text
dist/workbuddy-expert/
├── textbook-writer-expert-0.7.0.zip
├── manifest.json
└── SHA256SUMS.txt
```

上传 ZIP 到 WorkBuddy 开放平台的**专家（Agent）**创建或版本更新入口。
`manifest.json` 记录完整市场资料、包内文件哈希、源码提交与工作区是否有未提交的打包输入；
文件内容取当前工作区，`source_commit` 不代表所有内容已提交。
`SHA256SUMS.txt` 用于核对附件。已有同标识专家时走更新入口。

## 市场资料与维护位置

| 项目 | 内容 |
| --- | --- |
| 标识 | `textbook-writer` |
| 名称 | 教材写作专家 / Textbook Writer |
| 专业方向 | 教材编写与教学设计 / Textbook Writing and Instructional Design |
| 分类 | `15-Education`（教育学习） |
| 作者 | cabbage2000-lab |
| 联系邮箱 | wjlei6339@gmail.com（沿用参考项目公开资料） |
| 许可 | MIT（沿用本项目许可） |
| 中文简介 | 面向教师与课程开发者，从教学目标倒推章节与习题，支持讲义改编、逐章写作和答案核验，保留作者确认。 |

- [expert.json](../packaging/workbuddy/expert.json)：专家双语资料、三个标签和三条快捷提示。
- [skills.json](../packaging/workbuddy/skills.json)：包内五个技能的 WorkBuddy 市场文案。
- [专家入口](../packaging/workbuddy/agents/textbook-writer.md)：自然语言路由、安装路径与原流程纪律。
- [头像](../packaging/workbuddy/avatars/expert.png)：512×512 PNG，不超过 500 KB；
  使用内置 imagegen 生成，提示词记录在 [avatar-prompt.txt](../packaging/workbuddy/avatar-prompt.txt)。

版本、许可、主页从 `.claude-plugin/plugin.json` 生成，默认提示自动采用第一条快捷提示。
名称和专业方向在专家资料与 Agent frontmatter 中保持一致，构建时校验。

## 包布局与原技能关系

```text
textbook-writer/
├── .codebuddy-plugin/plugin.json
├── agents/textbook-writer.md
├── avatars/expert.png
├── skills/
│   ├── textbook/             # 主流程、契约、三个档案、Word 提取脚本
│   ├── textbook-outline/
│   ├── textbook-chapter/
│   ├── textbook-exercises/
│   └── textbook-init/
├── LICENSE
└── README.md
```

只在生成包中转换五个 SKILL.md 的 frontmatter，补齐平台要求的双语展示字段。
原 `name`、触发描述、版本和正文保持，其他技能资源按原字节复制；同级布局保留全部跨技能引用。
原仓库的三宿主清单与 SkillHub 元数据不变。专家入口不定义新状态机，也不获得额外工具权限。

技能资源只收录 Git 已跟踪的 `skills/` 文件，读取其当前工作区内容；新增资源应先纳入版本管理。
专家资料按明确文件列表加入，缓存、测试输出、开发文档与私有配置不进入 ZIP。
相同输入在相同构建环境中生成相同 ZIP 哈希。`dist/` 不入库，源资料和打包脚本入库。

## 验证

```bash
python3 scripts/validate_skills.py
python3 -m unittest discover -s tests -v
python3 scripts/package_workbuddy_expert.py
git diff --check
```

包测试覆盖文件完整性、许可证、五技能声明、双语字段、头像规格、相对资源链接、版本、
原技能正文和资源字节不变、可复现构建；解压后在独立用户目录运行 Word 提取脚本并检查真实输出定位。
源码校验器用于原始技能；生成包使用 WorkBuddy 字段，不能直接套用其他宿主的 frontmatter 白名单。

本地测试不等于 WorkBuddy 行为验收。上传后应检查：

1. 后台解析的头像、名称、中英资料、版本、联系邮箱、分类与五技能声明。
2. 自然语言分别触发整本教材、大纲、单章、出题、目录初始化；只问知识点时不强制启动教材。
3. 教学目标 gate 停止；“确认，但修改……”先修改再等确认；章节规划 gate 再次停止。
4. 续写和项目内修订经主流程执行，子技能不读写 `.progress.json`。
5. 实际核验题目答案；不可核验时如实标注；跨章只读取约定的轻量上下文。
6. 安装目录和教材工作目录不同的情况下，Word 脚本及素材定位可用，产物写入用户项目。

尚未执行平台上传、后台解析或 WorkBuddy 宿主行为验收，不宣称过审或上线。
后续上传后记录资产 ID、审核状态及实测结果。

## 官方规范

- [专家规范](https://open.workbuddy.cn/docs/expert)：Agent 配置、内置技能、双语字段、分类及头像。
- [技能规范](https://open.workbuddy.cn/docs/skill)：SKILL.md 市场字段及资源组织。

核心写作能力、双 gate、题目核验、状态与上下文隔离仍以包内原技能及交接契约为准。
