# 06：个人文件空间、公共分享与站内管理

## 定位变更

2026-09-06 根据用户反馈，将产品从强制课程分类调整为个人文件空间和共享区。CourseShelf 暂保留为项目名称，不代表学校官方服务。2026-12-04 核对代码后，确认当前版本支持 PDF、Markdown、文本、配置和代码文件，PDF 是主要演示资料类型。

- My files 包括自己所有文件，无论是否公开；个人文件夹只组织本人文件。
- Shared library 展示主动公开或定向授权且未被屏蔽的文件；标签、关键词和排序代替课程目录。
- Saved 仍是独立收藏，不复制 PDF，不授予永久访问权。
- 文件夹始终私有，不支持共享目录、把他人的文件拖进目录或批量改变公开设置。
- 同一文件在个人区和共享区使用同一个 Resource/Attachment。别人下载后获得独立副本；取消共享只能阻止后续在线访问。

## 应用框架与使用方式

桌面黑白灰布局，固定 64px 顶栏，侧栏和主内容各自滚动。头像 DropdownMenu 使用非模态行为，去掉缩放／位移动画，不再通过覆盖 body 滚动锁修补吸顶导航。关闭菜单与弹窗使用 preventScroll 恢复焦点。真正的 Dialog 和手机侧栏仍保留焦点隔离；常规弹窗仅淡入／淡出，不缩放。手机抽屉使用 DialogContent 的独立 drawer 布局，不继承居中位移，也不依赖一组强制 CSS 覆盖。窄屏目录操作按钮保持可见，不要求鼠标悬停。

默认浅色，侧栏底部切换深色并收起侧栏；这些不敏感的设备偏好保存在 localStorage。身份、资料正文、目录与接口缓存不写入 localStorage。首次加载在 React 挂载前应用主题以减少闪白。

路由：`/files`、`/shared`、`/saved`、`/account/profile`、`/account/security`、`/manage/invitations`、`/manage/users`、`/manage/content`；登录和注册使用 `/login`、`/register`。筛选、目录、页码和分页大小进入 URL，支持刷新、前进、后退。`/manage` 与原 Django `/admin` 分开，不用 iframe 或新窗口实现管理页。

资料列表每行 48px，默认 25 条，可选 50、100；同查询后台刷新保留列表。手机隐藏次要列，侧栏变为抽屉。删除原卡片组件，不维护两种视图。My files 资源在同页内联查看，Shared library 和 Saved 使用详情弹窗；上传不要求关联课程。

三个资料区域均有搜索、标签筛选与排序工具栏。Saved 默认按收藏时间排序，亦支持正文搜索、相关性和评分排序；筛选仅基于当前仍有权访问的 Resource，已撤回的标题、标签和正文不能贡献匹配数量。无筛选时保留匿名的不可用收藏行，资料属性排序时将其放到末尾。

## 数据模型与并发边界

```mermaid
erDiagram
    USER ||--o{ FOLDER : owns
    USER ||--o| PROFILE : has
    FOLDER o|--o{ FOLDER : contains
    USER ||--o{ RESOURCE : owns
    COURSE o|--o{ RESOURCE : classifies
    FOLDER o|--o{ RESOURCE : organizes
    RESOURCE ||--|| ATTACHMENT : stores
    RESOURCE ||--|| SEARCH_INDEX : indexes
    RESOURCE ||--|| EXTRACTION_JOB : processes
    RESOURCE ||--o{ RESOURCE_TAG : tagged_with
    TAG ||--o{ RESOURCE_TAG : categorizes
    USER ||--o{ BOOKMARK : saves
    RESOURCE o|--o{ BOOKMARK : referenced_by
    USER ||--o{ RESOURCE_MEMBER : receives_access
    RESOURCE ||--o{ RESOURCE_MEMBER : grants_access
    USER ||--o{ RATING : submits
    RESOURCE ||--o{ RATING : receives
    USER ||--o{ COMMENT : writes
    RESOURCE ||--o{ COMMENT : discusses
    USER ||--o{ INVITATION : issues
```

Folder 以 UUID 标识，保存 owner、name、parent、created_at、updated_at。父目录为空表示根目录，每份 Resource 可选一个 folder。目录最多五层；名称先进行 NFKC 和首尾空白规范化，1–80 字符，不允许斜杠、控制字符、`.` 或 `..`；同一用户同一父目录名称忽略大小写唯一。数据库使用 `NULLS NOT DISTINCT` 约束保证根目录重名也被拦截，并拒绝自引用。

所有目录结构写入首先锁定当前用户行，随后读取父链、后代和涉及资料。上传、元数据修改、单文件删除、批量操作使用相同的用户先行锁顺序；资源行按主键锁定，PDF 解析仍在既有 worker 的独立流程中运行。跨用户父子关系、深度和环通过受锁事务中的服务校验维护，不能把手工 SQL 写表视为安全的目录 API。

移动文件只改变 folder 与修改时间，不复制／移动受控存储中的原件，也不改变公开状态。目录移动携带完整子树，最大深度验证考虑子树高度。非空目录拒绝删除。批量请求最多 100 个不重复 ID，全部先验证归属；任一项失败则整批数据库回滚。PDF 删除在提交后执行，无法删除的磁盘残留通过 `reconcile_storage` 核对。

树按父节点按需分页加载，每批最多 100 个目录；搜索目录内文件时包含所有后代，非搜索浏览仅显示直接子文件。目录树不加载全部文件。

## API 与权限

| 接口 | 行为 |
| --- | --- |
| GET/POST `/api/folders/` | 根目录或 `parent_id` 的直接子目录分页；新建 `{name,parent_id}` |
| GET `/api/bookmarks/` | 收藏分页；支持 `q`、`tag`、`sort`，所有匹配与排序属性来自当前可访问资料 |
| GET/PATCH/DELETE `/api/folders/{id}/` | 读取路径、重命名或移动、删除空目录 |
| GET `/api/resources/` | 增加 `folder_id=UUID/unfiled`（仅 scope=mine）；q 非空时包括后代；page_size 为 25/50/100 |
| POST/PATCH `/api/resources/` | 上传／修改可接受本人 folder_id，不再要求 course_id |
| POST `/api/resources/bulk/` | `{action:move/delete,ids:[...],folder_id:UUID/null}`；move 必须指定目标，null 为未分类 |
| GET/POST `/api/manage/invitations/` | 查询状态、创建七天单次邀请；明文只在创建返回 |
| POST `/api/manage/invitations/{id}/revoke/` | 原子撤销未使用且未过期邀请 |
| GET/PATCH `/api/manage/users/`、`/{id}/` | 查询账号／仅修改 is_active；保护本人和管理员 |
| GET/PATCH `/api/manage/resources/`、`/{id}/` | 仅公开资料，包括 blocked；仅修改 is_blocked |
| GET `/api/manage/resources/{id}/download/`、`comments/` | 在每次请求中重新检查公开状态 |
| DELETE `/api/manage/comments/{id}/` | 锁定所属公开资料后删除评论 |

目录信息只对所有者序列化；管理资源响应也省略 folder_id。资源、评论、下载、收藏与管理接口继续使用会话认证、CSRF 和 no-store。管理能力由 `capabilities` 返回，既要求 active/staff，又要求对应 Django 权限组合：

- 邀请：view/add/change invitation。
- 账号：view/change user。
- 内容：view/change resource 与 view/delete comment。
- 技术后台：仅 superuser，已收紧 Django 后台入口。

管理操作记录在 Django LogEntry：操作者、对象类型／ID、动作、时间和必要布尔前后值；不记录原始邀请码、密码、正文、评论原文。停用账号清除对应现有会话；重新启用不恢复这些会话。当前小规模实现扫描有效会话以找出账号关联；大规模部署需要会话用户索引或版本机制。

## 兼容迁移

迁移 `0003` 新增 Folder 和 Resource.folder，并将旧 Resource.course 改为可空；保留 Course 表及旧关联用于历史兼容，不自动生成课程目录。新界面不调用课程目录 API，历史 API 字段保留以避免破坏旧记录和测试夹具。

已在当前本机库执行迁移前后对比：原有 5 份资料及附件、2 个收藏、3 个评分、3 条评论、12 个资料标签关联、5 条索引、5 个任务、5 个账号和 2 条邀请的选定字段保持一致；密码哈希、全文、共享状态和每份实际 PDF 的 SHA-256 对比一致。该检查是迁移证据，不是备份恢复演练。

## 测试与交付边界

新增后端目录测试覆盖五层深度、子树移动、同级名称、根目录数据库唯一约束、归属隔离、父目录按需查询、目录内后代检索、空目录删除、并发双向移动、删除／移动竞争、100 文件整批移动和分页。

新增管理测试覆盖角色与权限组合、匿名／普通账号拒绝、CSRF、邀请码脱敏与审核日志、使用与撤销并发、账号停用和会话失效、管理员保护、公开／私密边界、被屏蔽资料审核与公开评论删除。

`tests/e2e/workspace.spec.ts` 使用独立 `e2e_` 账号和原创 PDF，不重置现有演示数据。测试通过正规 API 创建 101 份文件、验证列表密度和分页、换页清除选择、真实 100 文件拖放与目录拖放、100 文件确认删除、移动失败保留原位、长列表滚动菜单开关、深浅主题、手机布局，以及站内管理流程。finally 删除自己剩余的测试 PDF／目录；独立测试账号和使用／撤销的邀请保留可辨识记录。曾因抽屉偏移导致测试超时的一组 101 文件与两个目录已按精确测试账号单独清理，没有删除真实资料或账号记录。

连续浏览器测试可能触发同 IP 每分钟 10 次认证限流；新增测试按服务器 Retry-After 等待后重试，不修改登录防护阈值。普通账号每分钟 180 次请求的现有限制也保留。两个新增测试各自最多运行 180 秒，单项交互默认等待不超过 15 秒，防止定位不到控件时无期限等待。

## 本轮实测记录

历史记录：2026-09-06，在当时的 Windows 本机、真实 PostgreSQL 与 Edge 无头浏览器环境完成：

| 检查 | 结果 |
| --- | --- |
| `python backend/manage.py test library.tests --noinput`（项目虚拟环境） | 66 项通过，最后一次 9.263 秒；包括原有权限、解析、互动和并发覆盖 |
| `node node_modules/@playwright/test/cli.js test`（设置本机 DEMO_PASSWORD） | 7 个完整流程通过，最后一次约 2.1 分钟；保留认证限流 |
| `npm --prefix frontend run build` | TypeScript 与 Vite 构建通过，无超大分包警告；账户与管理页分包加载 |
| `makemigrations --check --dry-run`、`showmigrations library` | 无遗漏模型变更，0001–0003 均已应用 |
| `reconcile_storage`、`pip check` | 引用文件、哈希和必要子记录一致；无依赖冲突 |
| 测试清理后核对 | 5 个 Resource、5 个 Attachment、2 个收藏、3 个评分、3 条评论；工作区测试文件／目录及无引用 PDF 均为 0 |

布局断言：1440×900 至少 10 条完整资料行；主内容滚动 450px 后连续开关头像菜单三次，顶栏和侧栏矩形严格相等，主内容 scrollTop 不变；账户路由切换不移动顶栏。收藏成功与模拟失败回滚、20 秒空闲刷新、固定详情尺寸均通过检查。390×844 手机页无页面级横向溢出，抽屉从 `(0,0)` 开始且不透明。

已实际查看本轮生成的浅色／深色桌面、手机列表、手机深色抽屉、个人资料和站内账号管理截图。截图位于 `test-results/` 下对应测试子目录，文件包括 `files-light-desktop.png`、`files-dark-desktop.png`、`files-mobile.png`、`files-mobile-drawer.png`、`profile-mobile.png`、`users-management.png`。该目录是可重建的本机测试产物，下次测试会覆盖，不作为公开样本数据。

### 2026-12-04 当前复测

| 检查 | 本次结果 |
| --- | --- |
| `.venv\\Scripts\\python.exe backend\\manage.py test library.tests --noinput` | 73 项通过，9.906 秒 |
| `node node_modules\\@playwright\\test\\cli.js test` | 8 项浏览器测试全部通过，约 2.7 分钟；包括受限分享授权／撤销、文件夹移动和工作区操作 |
| `npm.cmd --prefix frontend run build` | TypeScript 与 Vite 构建通过。主包约 516 KB，代码编辑器独立包约 715 KB，仍有 Vite 500 KB 大包提示 |
| Django system check、migration check、`pip check` | 通过；无未生成迁移，无依赖冲突 |
| `reconcile_storage` | 引用文件、大小、哈希和必要的一对一数据库记录一致 |
| Synthetic PostgreSQL search benchmark | 10,000 条合成数据、10 个并发线程、50 次请求；最新一次数据库搜索 P95 为 166.486 ms（单次、本机、预热缓存，非端到端 API）。完整参数、执行计划、临时测试库创建／清理逻辑和限制见 `docs/evaluation/search-benchmark.json` |

浏览器回归期间发现并修复了受限资料从列表分享动作意外变为公开的风险；新增完整浏览器流程验证未经授权返回 404、授予成员后可访问、撤销后重新返回 404。也修正了浏览器测试对菜单按钮滚动位置、文件计数参与可访问名称、已移动文件在根目录与子目录中的预期，以及认证限流后的重试和测试清理。最终全套 8 项通过。

## 运行与剩余边界

启动依旧需要数据库、后端、worker 与 Vite。更新后执行 `manage.py migrate`，重启后端；生产前端使用构建产物和现有 Caddy SPA fallback。React Router 官方安装用法与 shadcn/Radix 源码在接入时核对，账户与管理界面按需分包加载。

未宣称完成 10k 数据／10 并发检索性能目标、正式部署、全量恶意文件扫描、全局配额或真实用户试用。最大列表 100 行不等于全文检索性能验收。收回权限在后续后端请求立即生效，已渲染页面通过前台轮询／焦点刷新更新，不是服务端实时推送。

本轮实现、回归测试与文档由 AI 辅助完成，继续记录实际贡献和课程披露。

### 5 December 2026 final local validation

| Check | Result |
| --- | --- |
| Django system check and migration drift check | Passed; no generated migration changes |
| Backend tests | 73 passed |
| Playwright on local Microsoft Edge | All 8 passed, including invitation-based account registration, resource upload and processing, two-account restricted grant/revocation, management, and 100-file workspace behavior |
| Python dependency check and storage reconciliation | Passed; no dependency conflicts or missing/mismatched local resource files |
| Production frontend build | Succeeded. Vite warns about the 515.97 kB application chunk and 714.97 kB code-editor chunk exceeding its 500 kB advisory threshold |
| Synthetic PostgreSQL search run | 10,000 records, 10 concurrent clients, 50 measured requests. Concurrent warm P95 was 174.267 ms. The local database/search-function scope and complete plan are in docs/evaluation/search-benchmark.json |

This validation was performed against the local worktree on 5 December. The browser and database runs use the development database and synthetic demonstration records. The search P95 is one warm-cache local run, not an API-level or production result.
