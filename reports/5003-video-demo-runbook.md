# 5003 数据库课程项目视频演示录制手册

## 录屏主线

本作业要求提交一段视频，不要求你进行现场实时演示。截图给 Track 1 的视频要求是 5–8 分钟，录制屏幕展示应用界面、查询执行、数据流和后端操作，并将可访问的视频链接写入最终 PDF 报告。

建议做成约 6 分钟的旁白屏幕录制。视频主线讲清楚一份资料如何创建、组织、索引、授权、被查询以及撤销访问。界面操作用于说明数据库如何支撑这些流程，避免把大部分时间花在逐个介绍按钮。

| 时间 | 讲述重点 | 画面与动作 | 关键数据库内容 |
|---|---|---|---|
| 0:00–0:35 | 项目目标 | 标题和架构图 | React 是展示层，Django API 连接 PostgreSQL，Worker 单独处理文件 |
| 0:35–1:25 | 关系模型与规范化 | 放大 ER 图，指向 Resource、Attachment、标签桥接表、互动表 | 主外键、1:1、1:N、M:N、派生 SearchIndex |
| 1:25–2:20 | 查询与索引 | 展示可见资料查询、英文/中文搜索、EXPLAIN 和基准 JSON | 查询先按权限过滤，再用 tsvector、GIN 和 `ts_rank` 检索与排序 |
| 2:20–3:20 | 数据流和 Worker | 展示一行资源关联信息及上传处理代码 | PostgreSQL 短事务、受控文件存储、`SKIP LOCKED`、租约 token |
| 3:20–4:35 | 权限案例 | Alice 与 Bob 两个预先登录的浏览器环境，演示未授权、授权、撤销 | `visible_to()` 和 ResourceMember 从服务端约束后续请求 |
| 4:35–5:25 | 测试证据和限制 | 终端或报告结果页 | 73 个后端、8 个浏览器测试，合成 benchmark 的适用范围 |
| 5:25–6:00 | 收尾 | 回到架构图或 ER 图 | 强调关系设计、完整性和查询是核心贡献 |

整段流程约 6 分钟。可以在切换画面和展示查询计划时停留片刻，将成片控制在 5–8 分钟内。

这是旁白屏幕录制，不需要现场 Q&A 或现场操作。视频中可以展示真实运行的浏览器和终端，也可以编辑后剪掉启动等待、输入密码和无信息量的加载过程。

## 录制前的准备

1. **核实课程代码和名称。** 已提交的 TeamForming 文件标题写的是 `DSC5003 - Storing and Retrieving Data`，文件夹叫 SDSC5003。以 Blackboard/课程网页的正式名称为准，不要在录制旁白继续写 COMP5003。
2. **更新交付材料。** 报告首页填写课程正式代码、组号、组员姓名、专业和实际贡献。proposal 表格里 Team No. 还是待导师分配。视频链接也要用教师能打开的链接。
3. **提交最终代码。** 当前修复和报告文件还在本地工作区，没有提交到 Git。先 review `git diff`，通过测试，再 commit 并 push。之前远端仓库匿名访问返回 404，确认教师有仓库权限。
4. **录制前确认资料。** 本机测试数据库里的 101 条 `e2e_files_...` 测试资源及两个空测试目录已清理。只展示演示账号和获准录制的原创样本，不展示学生个人数据。
5. **预备两个独立浏览器环境。** Alice 作为资源拥有者，Bob 作为被邀请成员。不要两边复用同一个浏览器 session。
6. **预先等待全文抽取完成。** 演示用 PDF 状态先确认是 `Full text ready`。否则搜索演示可能发生在 Worker 尚未完成任务时。
7. **桌面窗口提前排好。** ER 图、代码编辑器、浏览器和终端分别留在可快速切换的窗口或标签。隐藏 `.env`、密码、邀请链接中的原始令牌和终端历史。
8. **录制软件和备用画面。** 使用 OBS、Zoom、Loom 或其他屏幕录制工具。可准备最近一次成功测试的结果截图作为备用画面，旁白准确说明它来自测试结果，不要把静态图说成当前运行状态。

## 启动顺序

以下命令均在仓库根目录 `E:\5003 project` 执行。三个服务在三个终端运行，数据库在第四个终端保持运行。

**终端 1**

```powershell
npm.cmd run db
```

**终端 2**

```powershell
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

**终端 3**

```powershell
.\.venv\Scripts\python.exe backend\manage.py runworker
```

**终端 4**

```powershell
npm.cmd --prefix frontend run dev
```

打开 `http://127.0.0.1:5173/`，登录本地演示账号。密码只在本机 `.local/demo-login.md` 查看，不要投屏或录入讲稿。课程页面的筛选、受限分享授权和撤销都在录制前至少完整排练一次。

## 只读数据库演示

运行已检查过的只读演示脚本。它读取 PostgreSQL 版本、主要关系行数、一份 Resource 与 Attachment/SearchIndex/ExtractionJob 的关联记录、指定约束和索引，检查 Bob 是否看得到 Alice 的 private 资源，并输出搜索查询计划。

```powershell
.\.venv\Scripts\python.exe backend\manage.py shell -c "exec(open('scripts/presentation_db_demo.py', encoding='utf-8').read())"
```

建议指着输出讲下面几件事。

- `Resource` 是资料的业务主体。`Attachment` 用唯一外键实现一份资源最多一个附件。`SearchIndex` 和 `ExtractionJob` 也是一对一。
- `ResourceTag` 是多对多桥接表，`ResourceMember` 是指定成员授权表。
- 一个关系表显示零行不代表模型没有实现。演示库当前 `ResourceMember` 可能为空，授权案例用 Alice/Bob 浏览器完成。
- 演示库目前约十余条资料。PostgreSQL 对 `eigenvectors` 选了 `Seq Scan`，这是小表的合理计划。对照 benchmark JSON 的 10,000 条数据查询计划显示 GIN 参与。说清楚数据规模变化后计划不同，展示成本优化器的选择。
- 目前权限过滤由 Django ORM 生成的服务器端 SQL 条件实现，不要说项目配置了 PostgreSQL Row-Level Security。

## 代码窗口应该怎么走

把这些文件提前在 VS Code 打开并设好书签，录屏中不要临时 `rg` 搜索或大量滚动。

| 代码位置 | 讲解点 | 建议话术 |
|---|---|---|
| [models.py](../backend/library/models.py) | `Resource`、`Attachment`、`ResourceTag`、`ResourceMember`、`SearchIndex`、`ExtractionJob` | “业务事实和文件事实分开存，标签 M:N 通过桥接表，检索向量是可重建的派生数据。” |
| [models.py](../backend/library/models.py) 中 `ResourceQuerySet.visible_to` | 所有者、public、restricted 三类权限 | “UI 隐藏按钮不是安全边界。详情、下载、评论、搜索都重新执行服务器端可见范围。” |
| [models.py](../backend/library/models.py) 中 `Meta.constraints` | 唯一性和检查约束 | “评分范围、每人每资源最多一个评分由数据库约束兜底；禁止自评属于跨表规则，由锁定 Resource 后检查。” |
| [services.py](../backend/library/services.py) 中 `create_resource` | 原始文件、数据库事务、错误清理 | “文件系统与 PostgreSQL 没有共同事务，所以先受控保存文件，再在短事务中写 Resource、Attachment、索引、任务；数据库失败时删除未引用文件。” |
| [indexing.py](../backend/library/indexing.py) 中 `language_parts`、`refresh_index`、`apply_search` | 英中拆分、加权向量、SearchRank | “标题 A、描述和标签 B、正文 C，向量分别用 english 与 simple 配置，搜索排序通过 `ts_rank`。” |
| [worker.py](../backend/library/worker.py) 中 `claim_job`、`finish_job` | `SKIP LOCKED`、lease、旧任务隔离 | “Worker 先领取短租约，事务外解析，再用 lease token 验证身份，避免慢任务覆盖新结果。” |
| [test_concurrency.py](../backend/library/tests/test_concurrency.py) | 并发评分、邀请兑换、Worker claim、权限收回竞争 | “测试使用真实 PostgreSQL 独立连接，不把顺序请求冒充并发。” |

## 数据模型应该怎么讲

```text
USER 1 --- N RESOURCE 1 --- 1 ATTACHMENT
                     | 1 --- 1 SEARCH_INDEX
                     | 1 --- 1 EXTRACTION_JOB
                     | N --- M TAG       通过 RESOURCE_TAG
                     | N --- M USER      通过 RESOURCE_MEMBER
                     | 1 --- N RATING / COMMENT / BOOKMARK
```

正式展示用 [当前 ER 图](current-er-diagram.svg)，并以 `backend/library/models.py` 为最终事实来源。

重点解释四个选择。

1. **为什么不把标签写进字符串列。** Tag/ResourceTag 能约束重复关系并支持关系查询，也让一份资源可以有多个标签，一个标签可以关联多份资源。
2. **为什么拆 Attachment。** Resource 保存作者、标题和可见性。Attachment 保存存储键、文件格式、大小和摘要，两者描述不同实体职责。
3. **为什么 SearchIndex 和 ExtractionJob 分开。** 提取正文和 tsvector 是可以重建的检索数据。任务状态、重试、租约是处理过程状态，不应与资源业务元数据混成一列。
4. **3NF 说法要有边界。** 说“核心业务关系按 3NF 建模”。SearchIndex 是刻意保存的派生索引，不应把它说成纯规范化事实表。

还有一个容易被追问的限制。`OneToOneField` 的唯一外键保证一份 Resource **最多**一个 Attachment/SearchIndex/ExtractionJob，并不能单靠外键保证**至少**各有一个。业务创建服务在一个事务中创建这些记录，`reconcile_storage` 负责检查缺失项。按实际实现回答，不要把服务保证夸大成数据库自身约束。

## 三个可直接使用的讲述段落

**关系设计**

> Resource is the business record. Attachment stores file-specific metadata. Tags, ratings, comments, bookmarks, and member grants are separate relations because each has its own cardinality and integrity rules. SearchIndex and ExtractionJob are one-to-one derived records with different responsibilities. The canonical business data is modelled around third normal form, while search vectors are deliberately stored as rebuildable derived data.

**查询和执行计划**

> Search normalizes the input, separates English and Chinese tokens, matches the corresponding weighted tsvector, and ranks the results with ts_rank. GIN can reduce candidate rows on a larger table. In our small demo dataset PostgreSQL chooses a sequential scan, which is a reasonable cost-based decision. In the 10,000-record synthetic benchmark the selective query plan used the English GIN index. That benchmark measures local database/search-function latency, not end-to-end API latency or real-document search quality.

**事务和 Worker**

> Upload creates the resource metadata, attachment row, search-index row, and durable job in a short transaction. The file itself is on controlled filesystem storage, so we do not claim atomic commit across PostgreSQL and the filesystem. A Worker claims jobs with SKIP LOCKED, commits a lease, parses outside the transaction, and verifies the lease token before saving the result. This separates expensive parsing from web requests and prevents a stale worker from overwriting a newer result.

## 视频中展示的三个片段

**流程一，关系与约束，约 90 秒**

- 先打开 ER 图，指 Resource、Attachment 和 ResourceTag。
- 打开 `models.py` 看 Resource visibility CHECK、Rating UNIQUE/CHECK、ResourceTag UNIQUE。
- 终端运行只读演示脚本，显示一行 Resource 与 Attachment、SearchIndex、ExtractionJob 的连接结果，再展示生成的 SQL 和 EXPLAIN 计划。

**流程二，搜索与索引，约 60 秒**

- 浏览器搜索 `eigenvectors`，确保当前样本正文已 ready。
- 打开 `indexing.py` 展示语言处理和 vector 权重。
- 终端看小数据库计划的 Seq Scan，再指出 10k benchmark JSON 里的 GIN 计划。不要把两种规模的耗时混成一个指标。

**流程三，访问控制，约 75 秒**

- Alice 创建或选择一份受限资料。
- Bob 未授权时打开同一 URL，展示 API 404。
- Alice 在详情中授权 Bob。Bob 页面刷新后可访问。
- Alice 撤销权限。Bob 下一次请求被拒绝。
- 指向 `Resource.objects.visible_to()` 和 `ResourceMember`，说明访问控制由后端查询执行。

若时间不足，跳过头像、深浅主题、文件拖拽动画和账户管理，不要压缩数据库解释和权限撤销这两个核心案例。

## 必须说实话的结果和修改清单

- 最近一次记录是 73 个后端测试、8 个浏览器测试通过。最终录制前在提交 revision 再运行，不能把旧记录当成新代码的测试证据。
- 前端构建会提示大 chunk。它不是数据库错误，也不影响当前视频范围。若有余力再拆包优化，不要为了这个提示牺牲数据库内容的讲解和录屏准备。
- 10k benchmark 只有合成英文文本、一个本机、暖缓存和一次记录。它不能证明真实课程资料搜索质量或生产吞吐量。
- 当前没有真实学生用户实验、正式部署、HTTPS 验收或联合数据库/附件备份恢复演练。
- OCR 没实现。加密 PDF 或扫描 PDF 可能无法进行正文检索，应展示 metadata-only 状态或在限制中说明。
- 报告中的正式课程名/代码需核实。proposal 首页写 DSC5003，而资料目录使用 SDSC5003。组号在 proposal 中仍待导师指定。
- GitHub 仓库匿名请求曾返回 404。确认老师已获得仓库访问权限，并在推送后用另一个浏览器验证链接。
- 报告初稿保留成员姓名、专业、实际贡献、视频链接等待填项。不要把 AI 生成代码或团队未做的工作写成个人独立贡献。
- POSTGRES 论文是 proposal 中的背景参考，不是 replication 目标。不要说本项目“实现了 POSTGRES”。

## 可能被问到的问题

**为什么评分分值有 CHECK，但禁止自评不使用 CHECK？**

分值 1–5 是 Rating 单表范围，可用 CHECK。自评要比较 Rating.user_id 和 Resource.owner_id，是跨表条件，服务层先锁 Resource 再验证；唯一约束保证每个用户每份资料只有一条评分。

**为什么收藏不复制 Resource 标题和文件？**

收藏是用户对 Resource 的关系，不是副本。作者撤销分享后，后续请求要重新做授权。删除资源后留下 resource_id 为 NULL 的匿名收藏占位，避免泄露被删除的标题和正文。

**为什么上载不直接在 HTTP request 里解析 PDF？**

解析耗时且可能失败。PostgreSQL 持久化任务，独立 Worker 执行，租约超时后可重试；web request 不需要等待整份文件解析。

**为什么这次小数据使用 Seq Scan？**

表只有约 11 条资源时，读取整张小表可能比访问 GIN 和回表更便宜。优化器按统计信息和估算成本选择。10k benchmark 的选择性查询用 GIN，不能要求小表强制使用索引。

**这个系统是否已经生产可用？**

不是。当前是本地开发原型。部署、HTTPS、联合备份恢复、真实课程文件质量评估、OCR、恶意文件扫描和实际用户试用还没有完成。

## 录制后检查

- 使用 OBS、Zoom、Loom 等录屏工具，成片时长 5–8 分钟，音量清楚，英文术语可听懂。
- 演示屏幕不显示密码、邀请码、真实个人文件或 `.env`。
- 将视频上传到 Google Drive、Dropbox、OneDrive 等文件分享服务，设置教师可访问权限。
- 用未登录浏览器检查视频链接确实可打开。
- 源代码和视频链接都能由教师访问。
- 报告组员表、贡献表、课程代码、组号和视频链接已填写。
- 完整后端和浏览器测试在最终提交 revision 上通过。
- 报告性能数字与对应 benchmark JSON revision/hash 相符，并注明其测量范围。
