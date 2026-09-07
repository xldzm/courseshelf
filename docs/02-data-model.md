# 02：ER 图与关系模式初稿

> 历史课程中心模型。本轮新增私人 Folder 自关联树，Resource.course 改为可空，并加入 Resource.folder；当前 ER 增量、约束与锁定策略见 [06：个人文件空间与站内管理](06-files-workspace.md)。下文保留以追踪设计演进。

状态：逻辑设计基线，不是可执行的 SQL。现已生成并执行 Django 迁移，实际字段以 `backend/library/models.py` 与迁移为准；实现差异和验证记录见 [实现记录](04-implementation.md)。业务依据见 [需求与权限](01-requirements.md)，验证方式见 [验收与推进](03-delivery.md)。

## 1. 先分清实体、关系与派生数据

- 用户、课程、资料、附件、标签是需要独立管理的对象。
- 收藏、评分、资料标签连接两个对象，并可能携带自己的属性。
- 短评是可独立修改、删除的内容，不能塞进资料表中的一个大字符串。
- 正文索引和解析任务是为检索与可靠处理服务的数据，不是用户手工维护的内容。

一份资料只有一门课程，但可以有多个标签。第一版不建学院、学期、教师、选课、帖子、聊天、版本历史等表，避免为没有确定的需求建模。

## 2. ER 图

这是带核心属性的逻辑 ER 图，完整字段与约束在下一节。`user_pk` 表示 Django 用户模型的实际主键类型，不自行假定为 UUID 或 bigint。

```mermaid
erDiagram
    USER {
        user_pk id PK
        string username UK
        boolean is_active
    }
    INVITATION {
        uuid id PK
        string token_hash UK
        user_pk created_by_id FK
        user_pk used_by_id FK,UK
    }
    PROFILE {
        bigint id PK
        user_pk user_id FK,UK
        string display_name
        string bio
        string avatar_color
    }
    COURSE {
        bigint id PK
        string code UK
        string name
        boolean is_active
    }
    RESOURCE {
        uuid id PK
        user_pk owner_id FK
        bigint course_id FK
        string title
        string visibility
        boolean is_blocked
    }
    ATTACHMENT {
        uuid id PK
        uuid resource_id FK,UK
        string storage_key UK
        bigint size_bytes
    }
    TAG {
        bigint id PK
        string name UK
    }
    RESOURCE_TAG {
        bigint id PK
        uuid resource_id FK
        bigint tag_id FK
    }
    SEARCH_INDEX {
        uuid resource_id PK,FK
        text extracted_text
        tsvector search_en_vector
        tsvector search_zh_vector
    }
    EXTRACTION_JOB {
        uuid id PK
        uuid resource_id FK,UK
        string status
        int attempts
        uuid lease_token
    }
    BOOKMARK {
        bigint id PK
        user_pk user_id FK
        uuid resource_id FK
    }
    RATING {
        bigint id PK
        user_pk user_id FK
        uuid resource_id FK
        smallint score
    }
    COMMENT {
        bigint id PK
        user_pk author_id FK
        uuid resource_id FK
        text body
    }

    USER ||--o| PROFILE : personalizes
    USER ||--o{ INVITATION : issues
    USER o|--o| INVITATION : redeems
    USER ||--o{ RESOURCE : owns
    COURSE ||--o{ RESOURCE : groups
    RESOURCE ||--|| ATTACHMENT : stores
    RESOURCE ||--|| SEARCH_INDEX : indexes
    RESOURCE ||--|| EXTRACTION_JOB : processes
    RESOURCE ||--o{ RESOURCE_TAG : has
    TAG ||--o{ RESOURCE_TAG : labels
    USER ||--o{ BOOKMARK : creates
    RESOURCE o|--o{ BOOKMARK : references
    USER ||--o{ RATING : submits
    RESOURCE ||--o{ RATING : receives
    USER ||--o{ COMMENT : writes
    RESOURCE ||--o{ COMMENT : receives
```

读图方法：`||` 表示恰好一个，`o|` 表示零个或一个，`o{` 表示零个或多个。收藏到资料允许空，是为了保留删除后的匿名占位。

资料与附件、索引、任务在业务上是一对一。**子表上的唯一外键只保证“最多一个”，不能单独保证每份资料“至少有一个”子记录。**创建服务必须在同一事务中建立这些记录，导入和恢复后也要检查这一不变量。

## 3. 关系模式

约定：业务主键默认不可更改；时间使用带时区时间并按 UTC 保存；创建和更新时间由服务端控制。`PK` 为主键，`FK` 为外键，`UQ` 为唯一约束。这里只使用逻辑表名，后续真实表名由 Django 应用标签与迁移确定。

### 3.1 USER 与 INVITATION

`USER` 使用 Django 用户模型和认证机制。外键通过 `AUTH_USER_MODEL` 引用，不复制密码字段，不手写密码验证。

| INVITATION 字段 | 类型／允许空 | 含义 |
| --- | --- | --- |
| id | UUID，PK | 邀请标识 |
| token_hash | varchar(64)，UQ | 高熵随机邀请原文的 SHA-256 摘要，不是用户密码 |
| created_by_id | user_pk，FK | 发放邀请的管理员 |
| used_by_id | user_pk，FK、UQ，可空 | 实际兑换该邀请的用户 |
| created_at / expires_at | timestamptz | 发放时间与过期时间 |
| used_at / revoked_at | timestamptz，可空 | 兑换时间与撤销时间 |

约束：过期时间晚于创建时间；`used_by_id` 与 `used_at` 同时为空或同时非空。有效性由这些字段推导，不额外保存易不同步的 `is_used`。邀请原文仅发放时展示，不通过查询参数传播，不写入日志。用户密码仍使用 Django 的专用密码哈希机制，不能套用邀请摘要处理方式。

### 3.2 COURSE、RESOURCE 与 ATTACHMENT

| COURSE 字段 | 类型／约束 | 含义 |
| --- | --- | --- |
| id | bigint，PK | 课程标识 |
| code | varchar(32)，UQ | 去除两端空白、统一大写后的课程代码 |
| name | varchar(200) | 课程名称 |
| is_active | boolean，默认 true | 是否允许新资料使用 |
| created_at / updated_at | timestamptz | 维护时间 |

课程代码的规范形态需要数据库检查与唯一约束配合，不能只在 React 中转大写。

| RESOURCE 字段 | 类型／约束 | 含义 |
| --- | --- | --- |
| id | UUID，PK | 资料标识；UUID 不是访问控制 |
| owner_id | user_pk，FK | 作者，一经创建不开放转移 |
| course_id | bigint，FK | 归属课程 |
| title | varchar(200)，非空白 | 资料标题 |
| description | text，默认空字符串 | 简介，设计默认上限 2,000 字符 |
| visibility | varchar，CHECK | 仅 private / public，默认 private |
| is_blocked | boolean，默认 false | 管理员屏蔽共享，与作者的私密选择分开 |
| created_at / updated_at | timestamptz | 创建与修改时间 |

不在资料表保存标签字符串、平均分、评分数或评论列表。屏蔽状态不能由作者更新接口写入。

| ATTACHMENT 字段 | 类型／约束 | 含义 |
| --- | --- | --- |
| id | UUID，PK | 附件标识 |
| resource_id | UUID，FK、UQ | 对应的唯一资料 |
| storage_key | varchar(255)，UQ | 服务端生成的相对存储标识，非公开 URL |
| original_name | varchar(255) | 清理后的原文件名，仅用于显示与下载命名 |
| media_type | varchar(100) | 第一版仅由服务端确认的 application/pdf |
| size_bytes | bigint，CHECK | 大于 0 且不超过 31,457,280 字节 |
| sha256 | varchar(64) | 文件完整性校验值，不做跨用户去重提示 |
| created_at | timestamptz | 保存时间 |

将资料与附件拆开，是因为课程、作者和分享状态描述“学习资料”，文件名、大小和存储标识描述“文件”。未来格式扩展主要发生在附件和处理流程，不需要把这些概念混在一个表里。第一版仍只允许一个 PDF 附件。

### 3.3 TAG 与 RESOURCE_TAG

| 表 | 字段 | 约束 |
| --- | --- | --- |
| TAG | id bigint；name varchar(50) | id 为 PK；name 非空，去除两端空白并统一小写，UQ |
| RESOURCE_TAG | id bigint；resource_id UUID；tag_id bigint | id 为 PK；两列为 FK；UQ(resource_id, tag_id) |

课程代码和标签的规范化要在统一服务入口与管理员入口执行，并在数据库检查规范形态。多对多关联表支持按标签查询、约束重复关系和单独维护标签，不依赖字符串拆分。

标签建议只从当前用户可见的资料中产生。不能把所有私密资料独有的标签直接列进公共选择器；新建同名标签的内部复用也不得暴露他人的资料或使用次数。

### 3.4 BOOKMARK、RATING 与 COMMENT

| 表 | 字段 | 约束与语义 |
| --- | --- | --- |
| BOOKMARK | id bigint PK；user_id FK；resource_id UUID FK，可空；created_at | UQ(user_id, resource_id)；非空引用不得重复；空引用表示原资料已删除 |
| RATING | id bigint PK；user_id FK；resource_id UUID FK；score smallint；created_at / updated_at | UQ(user_id, resource_id)；CHECK(score BETWEEN 1 AND 5) |
| COMMENT | id bigint PK；author_id FK；resource_id UUID FK；body text；created_at / updated_at | body 非空白；设计默认上限 2,000 字符，不含回复或附件字段 |

PostgreSQL 默认唯一约束允许多个含 NULL 的行，因此同一用户可以保留多条“原资料已删除”的收藏占位；这里不使用 `NULLS NOT DISTINCT`。

平均分、评分数与评论数按查询计算。需要同时聚合多种关系时，必须防止多表连接放大行数后重复计数，不通过随意添加冗余计数字段掩盖问题。

**不能把“禁止自评”伪装成单表 CHECK。**评分者与资料作者分属两表；第一版通过统一服务中的父资料行锁、作者检查及并发测试维护该规则。数据导入也必须遵守该检查；直接写库不是受支持的用户操作。

### 3.5 SEARCH_INDEX

| 字段 | 类型／约束 | 含义 |
| --- | --- | --- |
| resource_id | UUID，PK、FK | 一份资料一个索引记录 |
| extracted_text | text，默认空字符串 | 保留提取原文，供摘要与检索效果检查 |
| body_en_vector / body_zh_vector | tsvector，默认空向量 | 已完成处理的正文向量缓存 |
| search_en_vector / search_zh_vector | tsvector，默认空向量 | 标题、简介、标签和正文组合后的查询向量 |
| indexed_at | timestamptz | 最后一次索引提交时间 |

正文缓存向量属于可重建的派生数据：修改标题或标签时复用它们，不重新解析 PDF。组合向量赋予标题 A、简介和标签 B、正文 C 的权重；英文用 english 配置，中文片段经 jieba 分词后使用 simple 配置。

中文和英文片段识别、规范化与分词必须封装为共享流程，供正文、元数据和查询使用。处理纯停用词或无有效词的输入，不能构造条件为空的全量搜索。中英混合查询按有效分支共同匹配，分数按有效分支组合，不重复把英文词放进两个分支加分。

只有实际查询的 `search_en_vector` 与 `search_zh_vector` 建 GIN 索引。摘要在权限过滤与分页之后生成，不提供无权限过滤的正文访问接口。相关性排序增加唯一标识作为稳定的并列排序条件。

### 3.6 EXTRACTION_JOB

| 字段 | 类型／约束 | 含义 |
| --- | --- | --- |
| id | UUID，PK | 任务标识 |
| resource_id | UUID，FK、UQ | 第一版每份不可替换附件的资料保留一个任务状态 |
| status | varchar，CHECK | queued / processing / retry_wait / ready / unavailable / failed |
| attempts | smallint，CHECK | 已领取次数；设计默认 0–3 |
| available_at | timestamptz | 最早可被领取的时间 |
| lease_token | UUID，可空 | 本次领取的唯一令牌，用于拒绝旧进程回写 |
| lease_expires_at | timestamptz，可空 | 当前租约的过期时间 |
| error_code | varchar(64)，默认空字符串 | 可安全映射为用户提示的原因代码 |
| created_at / updated_at | timestamptz | 状态维护时间 |

processing 时必须存在租约令牌和期限，其他状态清空租约。初始最多三次领取，重试仅针对暂时性失败；无文字、加密或明确损坏的文件不无限重试。超时、内存及正文长度限制在阶段 3 根据真实样本配置并记录。

处理流程：短事务领取并提交租约 → 事务外读取 PDF、提取、分词和准备正文向量 → 短事务检查令牌与资料是否仍存在 → 读取当前元数据，组合索引并提交状态。不能在持有资料锁时进行耗时 PDF 解析。

租约过期允许恢复处理。旧 Worker 即使晚到也不能覆盖新结果；资料已删除时不能重新创建资源或索引。ready 与新正文索引在同一事务提交。

## 4. 删除与外键策略

| 被删除对象 | 关联处理 |
| --- | --- |
| USER | 第一版不开放自助注销；管理员默认停用账号，业务外键使用 PROTECT 防止直接级联删除资料 |
| COURSE | 存在资料引用时 PROTECT；使用 is_active 停用 |
| RESOURCE | 附件元数据、标签关联、索引、任务、评分、短评 CASCADE；收藏的 resource_id SET NULL |
| TAG | 已关联资料时 PROTECT，先通过正常资料编辑流程解除引用；第一版不做全局标签改名与合并 |
| BOOKMARK / RATING / COMMENT | 删除这些子记录不删除资料或用户 |

原文件不受数据库 CASCADE 自动管理。删除服务在事务提交后清理文件，失败时由只处理未引用旧文件的对账机制回收。对账与备份恢复时都要校验数据库附件记录与真实文件是否对应。

## 5. 哪些规则交给哪一层

| 规则 | 数据库保证 | 服务层与测试保证 |
| --- | --- | --- |
| 课程／标签规范名不重复 | UNIQUE、规范形态 CHECK | 统一归一化与友好报错 |
| 外键对象存在 | FK | 对象是否当前可用、是否有权限 |
| 一人一收藏／评分 | UNIQUE | 幂等接口、并发冲突处理 |
| 分数与附件大小合法 | CHECK | 输入校验及清晰错误提示 |
| 不给自己评分 | 不用跨表 CHECK 假装保证 | 锁定资料后检查作者；导入也检查 |
| 邀请仅被兑换一次 | 摘要唯一、使用字段一致性 | 锁定邀请，账号创建与邀请消耗原子提交 |
| 私密资料不能泄露 | 第一版不启用数据库行级安全 | 所有查询共用权限范围；覆盖旁路接口测试 |
| 一份资料有附件、索引、任务 | 子表唯一 FK 保证最多一个 | 同一事务建立，恢复后检查是否缺少记录 |
| 数据与文件同时完整 | 数据库事务不能覆盖文件系统 | 临时文件处理、失败清理、存储对账和联合恢复 |

## 6. 关键事务边界

1. **注册：**锁定邀请 → 检查有效性 → 创建账号 → 更新兑换信息 → 提交。任一步失败都不能耗掉邀请却没有账号。
2. **上传：**先保存受控临时文件，不在长事务中等上传 → 短事务确认课程有效并建立资料、附件、初始元数据索引和任务 → 提交。失败清理未引用文件。
3. **编辑、互动、删除：**统一先锁父资料，再检查当前访问权及业务状态，再更新子记录；批量操作按稳定主键顺序获取锁。公开收回与互动写入使用同一锁定约定。
4. **元数据编辑：**锁定资料 → 更新标题／标签等信息 → 复用已保存正文向量重组索引 → 提交，避免旧元数据继续出现在结果中。
5. **任务领取：**`SELECT ... FOR UPDATE SKIP LOCKED` 领取到期任务或恢复租约过期任务，提交后再处理；达到次数上限的中断任务转为 failed。
6. **任务完成：**锁定资料及任务 → 检查当前令牌 → 使用最新元数据提交正文与索引 → 同步提交状态。删除和完成竞争时不允许资源复活。

基础事务隔离使用 PostgreSQL 默认 READ COMMITTED；关键写操作依靠明确行锁与唯一约束，不把全库提升隔离级别当作并发设计的替代品。上面的选择都需要在真实 PostgreSQL 上验证，不能用 SQLite 代替相关测试。

## 7. 索引初稿与验证问题

| 索引 | 目的 |
| --- | --- |
| 主键、唯一约束、实际迁移中的外键索引 | 身份定位、关联与业务唯一性；检查 Django 生成结果，避免重复建相同索引 |
| RESOURCE(owner_id, created_at, id) | 个人资料库的筛选和稳定时间排序 |
| RESOURCE(course_id, created_at, id) 的公开且未屏蔽部分索引 | 按课程浏览共享资料 |
| 两个 search 向量的 GIN | 中英文全文匹配 |
| EXTRACTION_JOB(status, available_at) 与 processing 状态的租约期限索引 | 领取待处理任务与发现过期租约 |

这些是待验证的起点，不是已证明的最优组合。阶段 5 保存代表性 SQL 与 `EXPLAIN (ANALYZE, BUFFERS)`，检查过滤位置、连接行数、扫描方式和索引实际使用情况。小数据量时顺序扫描可能合理，不强迫执行计划使用索引来制造优化结果。

## 8. 评审问题

1. 用户、课程、资料各自的主键和外键分别解决什么问题？
2. 为什么标签、收藏、评分不能全部放成资料表中的字符串或 JSON？
3. 为什么收藏不保存一份资料标题和文件地址？
4. 为什么评分范围可以写 CHECK，而禁止自评不能直接照搬？
5. 为什么解析 PDF 不放在上传请求或持锁事务里？

这些问题保留为后续结合代码学习的材料，不再作为继续开发的前置门槛。术语与行为出现分歧时，同步修订需求、模型和迁移。
