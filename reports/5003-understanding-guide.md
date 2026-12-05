# CourseShelf 答辩理解与讲解指南

这份指南用于帮助组员理解项目的数据库主线，再用自己的话录制课程要求的 5–8 分钟视频。它不要求背完整个代码库，也不把前端页面逐个讲一遍。

## 先记住项目主线

CourseShelf 是受邀请成员使用的学习资料库。数据库要解决五个问题：

1. **一份资料是什么**，由 `Resource` 表示。
2. **资料对应哪个文件**，由一对一的 `Attachment` 保存格式、大小、摘要和受控存储键。
3. **文件正文如何搜索**，由一对一的 `SearchIndex` 保存提取文本和 PostgreSQL 全文检索向量。
4. **谁能访问资料**，由 `Resource.visibility`、作者关系和 `ResourceMember` 成员授权决定。
5. **较慢的文件解析怎么可靠地完成**，由一对一的 `ExtractionJob` 排队、领取、重试和记录状态。

一个文件的完整路径是：

```text
上传文件
  -> 保存受控文件和摘要
  -> 一个短数据库事务写 Resource、Attachment、SearchIndex、ExtractionJob 和标签关系
  -> Worker 用 SKIP LOCKED 领取任务并写租约
  -> 事务外提取正文并分词
  -> 验证租约仍有效，再保存正文、搜索向量和 ready 状态
  -> 检索时先过滤当前用户可见的 Resource，再匹配并排序
```

## 四个数据库设计决定

### 1. Resource 和 Attachment 分开

Resource 表示业务对象，例如标题、所有者、可见性和文件夹。Attachment 表示文件本身，例如文件类型、字节数、SHA-256 和存储键。把二者分开后，同一份资源的授权规则由 Resource 管理，文件存储细节则由 Attachment 管理。

代码在 [models.py 的 Resource 和 Attachment](<../backend/library/models.py>)。数据库的一对一唯一外键保证一个 Resource **最多**有一个 Attachment。数据库外键不能保证至少有一个，因此创建服务在事务里同时建记录，对账命令检查是否缺行。

### 2. 多对多关系使用桥接表

一份 Resource 可以有多个 Tag，一个 Tag 也能用于多个 Resource，所以用 `ResourceTag(resource_id, tag_id)` 表示多对多关系，并加唯一约束阻止相同关联重复写入。指定成员分享也是关系表 `ResourceMember(resource_id, user_id)`，并保证同一成员不会对同一资源重复授权。

不要把标签列表或成员用户名塞进 Resource 的字符串字段。桥接表可以用外键保证关联目标存在，也可以直接按标签筛选或检查成员授权。

### 3. 核心业务关系和派生检索数据分开

Resource、Attachment、Rating、Comment、Tag 等保存业务事实。核心业务关系按第三范式组织，避免同一项业务事实在多行重复维护。`SearchIndex` 中的 tsvector 是可重建的派生搜索数据，是有意单独维护的索引材料，不要称它为另一份独立的业务事实。

### 4. 把单表约束和跨表业务规则区分开

PostgreSQL 可以直接保证评分是 1–5 分、同一个用户对同一资源最多一条评分、可见性值有效、附件大小不超上限。这些适合 CHECK 或 UNIQUE 约束。

“作者不能给自己的资源评分”需要同时查看 Rating 和 Resource，不能用普通单表 CHECK 正确表达。代码锁定 Resource，查看 owner，再写入 Rating。答辩时要能说清楚数据库约束和事务服务各自负责的规则。

## 怎么解释搜索

搜索实现位于 [indexing.py](<../backend/library/indexing.py>)。

1. 查询和正文先做 Unicode NFKC 规范化。
2. 英文单词与汉字片段分开。中文片段使用 Jieba 分词，英语使用 PostgreSQL `english` 配置，中文分词结果使用 `simple` 配置。
3. 标题、描述/标签、正文分别使用 A、B、C 权重。
4. 英文和中文搜索向量各有 GIN 索引，用于从更大集合里筛选匹配候选行。
5. `ts_rank` 计算文本相关度，查询还使用创建时间和 ID 稳定处理并列结果。
6. 可见范围也加在数据库查询里。所有者可以看自己的资料，普通成员只能看公开且未屏蔽的资料，受限资料还必须有 ResourceMember 授权。

**现场数据演示的解释重点**

本机演示数据库约有 11 份资料，因此 PostgreSQL 对 `eigenvectors` 查询使用顺序扫描。小表全扫可能比调用 GIN 索引并回表更便宜，这是成本优化器按规模选择计划的合理结果。记录在 `docs/evaluation/search-benchmark.json` 的 10,000 条合成数据基准里，选择性查询使用了 `search_en_gin`。它是本机预热缓存的数据库搜索函数测试，不是 HTTP API 或真实课程资料的质量评估。

不要说“所有查询都会用 GIN”，也不要把 166.486 ms 说成用户看到的网页响应时间。

## 怎么解释事务和 Worker

创建资料的服务在一次数据库事务里创建 Resource、Attachment、SearchIndex、ExtractionJob 和标签关联。如果事务失败，保存好的文件会被清理。文件系统和 PostgreSQL 不共享原子事务，所以系统并没有承诺两边可以同一时刻提交或回滚。

Worker 在短事务里用 `SELECT ... FOR UPDATE SKIP LOCKED` 领取任务并写入租约令牌。随后它在事务外解析 PDF，避免长时间占用行锁。完成时再次检查租约令牌。旧 Worker 如果晚到，令牌已经变化，就不能覆盖新任务的结果。

代码位置在 [services.py](<../backend/library/services.py>) 的 `create_resource` 和 [worker.py](<../backend/library/worker.py>) 的 `claim_job` / `finish_job`。

## 六分钟视频可以怎么讲

截图要求视频 5–8 分钟。下面的短句是理解主线的英文草稿，不必逐字背诵。按操作画面留停顿，完整视频约六分钟。

### 开场

> CourseShelf is an invitation-only learning resource library. Its main database challenge is to connect a resource to its file, search data, processing state, and access rules while keeping those records consistent.

### 模型

> Resource is the business record. Attachment stores file-specific metadata. ResourceTag represents the many-to-many relationship between resources and tags. SearchIndex and ExtractionJob are one-to-one derived records with separate responsibilities.

### 查询

> Search normalizes the input, separates English and Chinese terms, matches the corresponding search vector, and ranks results with ts_rank. The database query applies the user's visibility scope as well as the text condition.

> Our small demo table uses a sequential scan, which is reasonable for eleven rows. In the separate 10,000-record synthetic benchmark, the selective query uses the GIN index. This is a database/search-function measurement, not end-to-end website latency.

### 数据流

> The upload transaction creates the resource record, file metadata, search index, and durable job. A Worker claims the job with SKIP LOCKED, parses outside the transaction, and checks its lease token before saving results.

### 权限

> Before the owner grants access, Bob cannot read Alice's restricted resource. After the owner adds a ResourceMember row, Bob can read it. When the grant is removed, the next request is denied by the server-side visibility query.

### 结果与边界

> The latest recorded run passed 73 backend tests and eight browser tests. We have not completed a real-course search relevance study, production deployment, or a joint database-and-file restore test. These are limitations of the current prototype.

## 答辩问题的简短回答

**为什么要拆 Resource 和 Attachment？**

因为资源业务属性与文件属性描述不同实体。分开存储可独立验证文件格式、大小和摘要，同时让权限仍围绕资源管理。

**为什么要有 ResourceTag？**

标签和资源是多对多关系。桥接表通过两个外键表示关联，并通过唯一约束防止重复配对。

**为什么评分用 CHECK，禁止自评却用服务层检查？**

分值 1–5 是 Rating 单表约束。禁止自评需要比较评分者和另一张表中的资源作者，代码锁定 Resource 后再做检查。

**为什么小数据没用 GIN？**

数据库会估算每条计划的成本。对 11 行的小表，顺序扫描成本可能更低；合成 10,000 条数据时，选择性查询计划使用了 GIN。

**撤销分享后，为什么旧收藏还在？**

Bookmark 是用户和资源之间的收藏关系，不是资源副本或永久授权。后端对每个新请求重新检查访问权。

**项目已经能在学校正式使用吗？**

不能这样描述。当前是本地开发原型。真实用户试用、生产 HTTPS、联合备份恢复、OCR 和全面恶意文件扫描尚未验证或实现。

## 录制检查

- [ ] 成片 5–8 分钟，展示 UI、查询执行、数据流和后端操作。
- [ ] 完整视频用旁白或清晰字幕说明数据库部分，避免只放音乐和快速点击。
- [ ] 上传到 Google Drive、Dropbox、OneDrive 或其他文件共享服务，设置教师可访问权限。
- [ ] 使用未登录窗口测试视频链接，并把链接放入最终 PDF 报告。
- [ ] 报告补齐课程正式名称、组号、组员信息和真实贡献。
- [ ] 检查代码仓库的教师访问权限，最后在提交版本运行测试并更新报告数字。
