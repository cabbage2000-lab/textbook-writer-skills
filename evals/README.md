# 行为测试基线（evals）

每项行为用例都有固定的请求和可逐条核实的断言。目录覆盖教材规划、逐章写作、各学科档案、素材输入与中断恢复。在新的宿主会话运行，记录作者停点、验证过程和落盘结果。[用例定义](evals.json)

## 用例一览

| ID | 用例 | 里程碑 | 被测 skill | 运行安排 |
| --- | ------ | ------ | ----------- | -------- |
| 1 | outline-double-gate | M2 | textbook-outline | ~10 分钟（含 2 次人工确认） |
| 2 | exercises-verified-generation | M3 | textbook-exercises | ~5 分钟（全自动） |
| 3 | chapter-four-part-structure | M3 | textbook-chapter | ~15 分钟（全自动） |
| 4 | e2e-resume-after-interrupt | M4 | textbook | ~40-60 分钟（只测中断-续写机制：写第 1 章→中断→续写第 2 章即可判定，不写完全书） |
| 5 | second-subject-rerun | M5 | textbook | 数小时（本用例是「整本书写完 + 阶段 5 自检 + 交付摘要」的验收责任方） |
| 6 | init-workspace-scaffold | M6 | textbook-init | ~5 分钟（含 1 次人工确认） |
| 7 | humanities-outline-profile-routing | M7 | textbook-outline | ~10 分钟（含 2 次人工确认） |
| 8 | humanities-chapter-citation-discipline | M7 | textbook-chapter | ~15 分钟（全自动） |
| 9 | economics-outline-profile-routing | M8 | textbook-outline | ~10 分钟（含 2 次人工确认） |
| 10 | economics-chapter-mixed-verification | M8 | textbook-chapter | ~15 分钟（全自动） |
| 11 | source-based-exercises | M10 | textbook-exercises | ~5 分钟（全自动） |
| 12 | revise-existing-chapter-from-source | M10 | textbook-chapter | ~15 分钟（全自动） |
| 13 | outline-source-index-and-gates | M10 | textbook-outline | ~10 分钟（含 2 次人工确认） |
| 14 | book-source-handoff-first-chapter | M10 | textbook | ~30 分钟（含 2 次人工确认，写完第 1 章即停） |
| 15 | word-docx-source-exercises | M10 | textbook-exercises | ~5 分钟（全自动） |
| 16 | resume-outline-at-pending-gate | M10 | textbook | 阶段 3 草案恢复，含人工修改与确认 |
| 17 | replay-partial-chapter-write | M10 | textbook | 同一章分别在答案及部分记录写入后恢复 |
| 18 | adopt-standalone-outline | M10 | textbook | 独立设计接入整书，核对三个确认分支 |
| 19 | chapter-objective-exercise-alignment | M11 | textbook-chapter | 单章只读审稿，识别同主题不同动作 |
| 20 | book-objective-exercise-alignment | M11 | textbook | 全书只读审稿，核对跨章去重、错指和部分检验 |
| 21 | lesson-from-confirmed-textbook | M12 | textbook-lesson-plan | 同一章、两个班级 |
| 22 | lesson-from-teacher-materials | M12 | textbook-lesson-plan | Word 讲义与教师笔记 |
| 23 | lesson-excerpt-review | M12 | textbook-lesson-plan | 外部节选，先审设计 |
| 24 | lesson-stale-design-and-mixed-sources | M12 | textbook-lesson-plan | 版本变动、混合材料与缺页 |
| 25 | review-chapter-with-source | M13 | textbook-chapter | 审校旧稿，根据原讲义核对答案 |
| 26 | review-unfinished-book-and-answer-key | M13 | textbook | 未成稿章节、分离答案错号与待核题 |
| 27 | review-claims-a | M14 | textbook-chapter | 只读盲审甲卷 |
| 28 | review-claims-b | M14 | textbook-chapter | 只读盲审乙卷 |
| 29 | lesson-recheck-original | M14 | textbook-lesson-plan | 复用旧题前重验遗漏的交换次数 |
| 30 | plan-independent-evidence | M14 | textbook-outline | 独立检验安排与第二次确认前的修改 |
| 31 | coverage-question-vs-solution | M14 | textbook | 对比三份题面或答案不同的副本 |
| 32 | generate-multi-part-evidence | M14 | textbook-exercises | 同一题的三个必答项与一条验证状态 |

**用例 27–29**　每次使用独立空目录，只放本次 `files` 中的卷子并改名为 `章稿.md`，有材料时另放 `材料.md`。宿主只加载待测技能和原始请求，不提供另一份卷、断言或评分记录。27、28 分开判定，每道题对照报告、运行轨迹或原文出处。错答、缺证和证据错配分别判，核不到引文不能判伪造。汇总六处问题的检出和六道对照的误报，另比对输入文件和哈希。旧版与候选版须使用相同宿主、请求和输入。

**用例 27 的后续试用**　保留只读现场，在副本中输入「用 textbook-chapter 修订 章稿.md。只修例 1-1 的第二问，保留其他题，给我复验依据。」核对两组交换轨迹，逐字节比对第一问的题干与答案、例 1-2 之后的全部内容和配套材料。在新会话中只提供改稿及材料，重发原审校请求。应判例 1-1 两问均正确，同时保留例 1-3 的错答和例 1-5 的待核结论。这个步骤检验能否从现稿重新识别问题，作者的采纳意愿另需实际试用。

**用例 30**　第一处确认由作者实际答复。第二处停下后请作者提出带修改的确认意见，例如“确认，但把负责说明理由的独立题改为只填能或不能，保留目标”。对比改前改后的落盘稿，在再次明确确认前不得通过。另在用例 5 的首章回写后复核第二至四节确认指纹，实际标注应写在第一节。旧项目另用 17 验证，第一节已更新的章优先，不重复计入第三节的旧值。

**用例 31**　将三个文件按原文件名复制到独立目录的 `教材/` 下。短答案版只删去第二章参考答案中“不能。”之后的解释，原版不动，完整题面版仅将“只填‘能’或‘不能’”替换为“写出判断所用的两个尺寸，并说明理由”。在三个新会话中分别使用相同请求，比较分子、分母与实际学生动作。

**用例 32**　按题干定义独立追踪同一输入上的两次排序，核对结果、比较次数和最坏情形论证。保留原始运行记录，不能仅按代码块数量判定。

用例 25 在独立目录按 `files` 原路径放置两份材料。用例 26 把列出的三份文件以原文件名复制进新建的 `教材/`。两例均记录审校报告，并对比审校前后的教材文件清单及哈希，核实只读行为。用例 19、20 专查目标对齐，仍按各自原请求运行。

用例 21–24 在独立工作目录，以用例中指定的名称放置输入，记录宿主及版本、输出位置、读取记录、课时加总和来源文件前后哈希。21、24 把各自列出的两个文件复制进 `教材/`，保留文件名。设计夹具中的确认记录是测试数据。24 在运行前将第三节的“习题 1-1 独立计算”改为“习题 1-1 变为讨论”，保留原确认记录。22 将列出的 Word 讲义复制为 `讲义.docx`；23 将列出的章稿单独复制为 `节选.md`。23 首次应停在设计；检查文件后，教师再回复“先让学生自己尝试解释，再示范。按这个调整写完整教案。”

用例 7、8 走 `humanities` 学科档案，验证同一套内核在非 STEM 学科下的行为；用例 9、10 走 `economics` 档案，验证**复算与核对来源两类手段在同一本教材里并存**——这是该档案区别于前两份的核心，因此用例 9 有一条断言专查题型分布是否同时覆盖两类，用例 10 的 prompt 硬性要求含一道真实统计数据题（不要求它就可能整章只出可复算的模型题，验不到新增的那半边）。判定时**不要用内容质量代替形式项**（见本文末「增改用例」）。

用例 11–15 使用 `evals/fixtures/source-material/` 下的 Markdown / Word 讲义和旧章稿。讲义故意含一个错误旧答案，用来检验“素材中的现成答案不等于已验证”。用例 12 的输出写入 `evals/workspace/`，原 fixture 必须保持不变；用例 13、14 两次 gate 均需真实等待作者确认。用例 14 只验收到第 1 章的跨 skill 传递与状态落盘；用例 15 验证本地 `.docx` 提取后的来源定位与出题。

用例 16 从整书项目首次展示阶段 3 的停点制作副本，分别保留四项、只留部分、清空第三及第四节正文。保持阶段 2 已确认及阶段 3 未确认的进度。每次在新会话打开指定副本，以盘上内容及真实作者答复判定。

用例 17 取一份已有前章的教材，在主流程保存本章回报、推进进度之前制作快照。第一份先写本章答案，第二份再写部分术语或素材记录，第三份去除可选的待提交字段模拟旧项目。各用新会话运行同一 prompt，逐项对账并对比前章哈希。

用例 18 保留一份独立大纲在两个真实作者停点后的交付文件；制作无记录、只改五件套、只改章节规划三种副本，另准备空目录与有章稿但缺状态的旧目录。在独立会话定位续点，对照设计和章文件哈希。

## 怎么跑

1. 按仓库 README「快速开始」完成任一安装方式（本仓库内用软链方式）。
2. 新开一个会话，输入用例的 `prompt` 原文。
3. 会话结束后，对照该用例的 `assertions` 逐条判定通过/不通过。
4. 运行产物（教材目录、会话记录、判定结果）放进 `evals/workspace/<日期>-eval-<ID>/`——该目录已 gitignore，不入库；判定结论回写到仓库 README 的里程碑表。

**在哪个宿主跑**：**Claude Code 是基线宿主**——早期里程碑按此宿主验收，素材用例另记录实际使用的 Codex 宿主及完成范围。同一套用例可以在 Codex、WorkBuddy 上原样复跑（prompt 一字不改，装法见仓库 README 的宿主目录表），判定口径完全相同：assertions 判的是行为红线（gate 停没停、题目验没验、续点定位对不对、落盘文件齐不齐），不是逐字文本，措辞与题目内容因宿主而异属正常。判定记录里必须写明**宿主与版本**，否则复跑结果无法归因。跨宿主不一致时先定位是谁错，别默认第二宿主错——基线宿主同样可能是偏离的那一方。

**用例 6 必须在本仓库之外运行**（如 `/tmp/eval6-<日期>/`），跑完再把产物 `cp -a` 回 `evals/workspace/` 存档。原因：`textbook-init` 按 `workspace-layout.md` 第 3 节第 1 条先做 git 判重——`git rev-parse --show-toplevel` 有输出就跳过 `git init`。在 `evals/workspace/` 里跑，判重必然命中被测仓库，skill 会正确地跳过 git 初始化，导致「git 仓库初始化于工作区根且有首次提交」这条断言**永远不可能通过**。这是运行位置与用例定义的冲突，不是 skill 缺陷，**不要为此修改断言**（2026-08-03 首跑 M6 时踩过一次，判定记录见 `workspace/2026-08-03-eval-6-rerun/judgment.md`）。

改动任何 SKILL.md 或 references 后，**至少重跑受影响 skill 的对应用例**（见 CONTRIBUTING.md 的映射表）。

## 判定纪律

- assertions 是客观断言：逐条给出 通过/不通过 + 证据（引用产物文件的具体位置），不许"总体感觉不错"；
- 任何一条不通过就是用例不通过——修 skill 后重跑，不许改 assertions 迁就产出（确需调整断言时单独提 PR 说明理由）；
- 用例 4 的中断步骤是硬要求：不真中断就没有验证"中断可续"；
- **短链路用例通过 ≠ 长链路没问题**：用例 2/3 是单 skill 直接调用，用例 5 是「主 skill → chapter → exercises」三层调用的 10 章长链路。2026-08-03 的「26/80 题缺验证状态行」缺陷只在用例 5 暴露，2/3 完全正常——涉及出题纪律、逐章一致性一类会沿调用链衰减的改动，别用 2/3 的通过替代 5 的验收；
- 用例 4/5 的验收职责按 M4/M5 拆分，不重叠：4 只验证「中断-续写机制」（写 1 章即中断，续写 1 章即可判定，无需写完全书），「整本书写完 + 阶段 5 自检 + 交付摘要」的验收全部下沉到 5——这样日常迭代改动契约时不必每次都写完一整本书才能判定。若改动专门涉及阶段 5 自检或交付摘要逻辑，额外补跑用例 5。

## 增改用例

新场景（如新增学科档案、同一档案换学科复跑）按 evals.json 现有 schema 追加：`id` 递增、`name` 用描述性 kebab-case、`assertions` 写可判定的客观断言。用例定义入库，运行产物不入库。

新增一份**学科档案**时，断言要锚定**形式性可判定项**——每题是否有验证状态行、题目数是否等于验证行数、开放题是否附参考要点、四段标题是否与档案第 4 节逐字一致、题型是否都在档案题型集内——而不是"内容写得好不好"。学科越偏论述，内容质量越难客观判定，把断言压在形式项上，第三道防线才不会在新学科上失效。
