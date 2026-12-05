# CourseShelf：个人 PDF 空间与公共分享平台

存储、整理、发现和分享学习资料的数据库课程项目。PDF 是主要资料类型，当前版本也支持 Markdown、文本、配置和代码文件。CourseShelf 为暂定名称，系统不代表学校官方服务。课程字段目前保留为可选历史兼容字段，不要求新资料关联课程。

## 当前实现

**已经有可运行的 Django + PostgreSQL 后端和 React/TypeScript 英文界面，不再只有设计文档。**按你的新要求先交付代码，概念讨论可以在实际使用时继续，不作为开发前置考试。

- 邀请注册、会话登录／退出、CSRF 校验；站内邀请、账号启停与公开内容管理。
- shadcn/ui + Tailwind 黑白简约英文界面，深浅色切换、紧凑列表、独立滚动侧栏、右上角头像菜单。
- 私人五层文件夹、按需展开、真实拖放、最多 100 份文件批量移动／删除；目录不改变共享权限。
- 独立登录／注册／个人资料／管理路由，保留昵称、简介、头像配色、修改密码。
- 注册密码确认与显隐；收藏乐观更新／失败回滚，后台刷新保留列表，稳定的详情弹窗尺寸。
- 30 MB 私密文件上传、资料信息编辑、公开／私密／指定成员权限、鉴权下载、删除。
- 标签筛选、中英文关键词检索、目录内含后代的搜索、排序与 25/50/100 分页。
- PostgreSQL 持久化解析任务、独立 PDF 子进程、超时、有限重试、租约恢复、旧结果隔离。
- 收藏、评分、短评；收回公开后旧收藏仅显示不可用，不泄漏原资料信息。
- 自动化 API／数据库／并发测试、真实浏览器双账号流程、桌面与手机页面。

**这是本地开发版，不是已完成真实用户上线验收的产品。**1 万条记录性能目标、真实资料检索质量、Linux 部署和联合备份恢复尚未验证。具体边界见 [个人文件工作区记录](docs/06-files-workspace.md)。

现有账号无需重新注册；升级后执行数据库迁移并重启前后端开发服务。账号功能的早期实现记录保留在 [账号与界面重构](docs/05-account-ui.md)。

**最新修改以 [个人文件工作区记录](docs/06-files-workspace.md) 为准**，此前课程／卡片设计文档保留为设计演进历史。

## 本机直接试用

当前仓库使用隔离的本地演示环境并准备了原创演示资料。服务运行时打开 `http://127.0.0.1:5173/`；本机演示账号和密码保存在 `.local/demo-login.md`，该文件不进入版本控制。

历史演示课程均以 `DEMO-` 开头，演示文件使用 `demo` 标签，不伪装成真实学校课件。管理员 `demo_admin` 通过站内 Administration 创建邀请、管理账号和审核公开资料；`demo_alice`、`demo_bob` 用于互相测试权限。新上传不需要课程。PDF 正文在 Worker 启动后处理。

## 重新启动：Windows / PowerShell

以下命令均从仓库根目录运行。需要 Python 3.14、Node.js 22.12+ 或 24，以及 npm。当前环境已经装好依赖；首次克隆才需要第 1 步。

### 1. 首次安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm.cmd ci
npm.cmd --prefix frontend ci
```

无需激活虚拟环境，直接使用上述解释器路径即可。如果 npm 的安全策略提示安装脚本等待审核，先检查具体包和脚本；不要为了启动项目全局关闭安全策略。

本地配置可以从 `.env.example` 复制为 `.env`，也可以使用默认开发配置。不要把 `.env` 提交到版本控制。开发开关是 `COURSESHELF_DEBUG`，避免与你电脑上其他工具的 `DEBUG` 环境变量冲突。

### 2. 启动本地 PostgreSQL，保持这个终端运行

```powershell
npm.cmd run db
```

它在 `.local/postgres` 初始化真正的 PostgreSQL 18，仅监听 `127.0.0.1:5432`，不会安装或替换系统数据库服务。Ctrl+C 停止，数据保留。开发账号使用文档中的固定本机凭据，禁止暴露到公网；生产 Compose 使用独立的非超级用户应用角色。

若已有 PostgreSQL 占用 5432，可通过 `.env` 配置连接，不要再启动这个实例。该 Node 工具的包装器版本带 beta 标记，仅用于本地开发验证，不用于生产。

### 3. 迁移并准备数据

另开终端：

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py collectstatic --noinput
.\.venv\Scripts\python.exe backend\manage.py seed_demo --allow-demo-data
```

首次执行 `seed_demo` 会生成并显示随机演示密码；再次执行保留现有账号和密码，不覆盖你的资料。也可以在首次执行前设置 `DEMO_PASSWORD`。不要在真实试用数据库导入演示账号。

不使用演示数据时，先运行 `createsuperuser`，然后登录站内 Administration → Invitations 创建邀请，或使用以下命令。无需建立课程：

```powershell
.\.venv\Scripts\python.exe backend\manage.py createsuperuser
.\.venv\Scripts\python.exe backend\manage.py create_invitation your_admin_username
```

### 4. 启动后端、Worker 和前端

分别在三个终端中运行，保持运行：

```powershell
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

```powershell
.\.venv\Scripts\python.exe backend\manage.py runworker
```

```powershell
npm.cmd --prefix frontend run dev
```

打开 `http://127.0.0.1:5173/`，后台为 `http://127.0.0.1:5173/admin/`。不要混用 localhost 与 127.0.0.1 登录，会话 Cookie 按主机区分。前端开发代理已配置 CSRF 可信来源，不需要关闭 CSRF。

## 建议的第一次操作

1. 用 `demo_admin` 浏览共享区，搜 `数据库`，再搜只出现在示例 PDF 正文中的 `eigenvectors`。
2. 用 `demo_alice` 上传自己的 PDF，检查默认私密和正文处理状态。
3. 将它公开，用另一个浏览器隐私窗口登录 `demo_bob`，收藏、评分和评论。
4. Alice 改回私密；Bob 重新访问详情或下载被拒绝，收藏页只显示“Resource unavailable”。
5. 不可提取文字或加密的 PDF 会显示 Metadata only；第一版不执行 OCR。

已经下载到本机的副本以及已呈现在浏览器中的内容无法远程抹除；权限保护针对后续服务端请求。界面定期刷新状态，但它不是权限控制的替代品。

## 验证命令

数据库运行时：

```powershell
.\.venv\Scripts\python.exe backend\manage.py test library.tests --noinput
.\.venv\Scripts\python.exe backend\manage.py check
.\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe backend\manage.py reconcile_storage
npm.cmd --prefix frontend run build
```

后端测试使用临时测试数据库，不是 SQLite；连接用户需要测试库创建权限，本地开发实例具备该权限。不要让测试指向真实试用数据库。

真实浏览器测试需要前端、后端、Worker、PostgreSQL 均已运行，并已导入未修改的演示样本：

```powershell
$env:DEMO_PASSWORD='你首次生成的演示密码'
node node_modules\@playwright\test\cli.js test
```

测试默认用本机 Edge 的无头模式；会在演示库创建并在成功后删除浏览器测试资料，所以只用于开发库。结果与截图写入 `test-results/`。失败中断时可能留下标题以 `Browser test` 开头的测试资料，用作者账号通过正常删除流程清理后重试。

## 代码入口

| 位置 | 职责 |
| --- | --- |
| `backend/library/models.py` | 表、外键、唯一约束、检查约束与索引 |
| `backend/library/services.py` | 文件保存、资料创建／编辑／删除与事务服务 |
| `backend/library/views.py` | API、会话认证、权限范围与互动接口 |
| `backend/library/indexing.py` | 统一语言处理与 PostgreSQL 全文查询 |
| `backend/library/worker.py` | 数据库任务领取、租约、重试和索引提交 |
| `frontend/src/App.tsx` | 学生资料库页面与前后端联动 |
| `frontend/src/components/` | 登录、上传、详情与列表组件 |
| `backend/library/tests/`、`tests/e2e/` | 后端和真实浏览器测试 |

## 设计、报告与部署

- [需求与权限](docs/01-requirements.md)
- [ER 图与关系模式](docs/02-data-model.md)
- [验收与实验计划](docs/03-delivery.md)
- [本轮实现、验证与已知限制](docs/04-implementation.md)
- [个人文件空间与当前验证结果](docs/06-files-workspace.md)
- [部署准备说明](deploy/README.md)

课程交付材料位于 [报告 Markdown](reports/5003-report-draft.md)、[报告 PDF](output/pdf/XXXX-report.pdf)、[英文录屏旁白稿](reports/5003-presentation-script.md)、[旁白 PDF](output/pdf/5003-video-script.pdf)、[中文录屏手册](reports/5003-video-demo-runbook.md) 和 [项目完成方案 PDF](output/pdf/5003-execution-plan-updated.pdf)。搜索基准在独立临时数据库运行，结果保存在 docs/evaluation/search-benchmark.json。报告中的组员、专业、贡献、组号和视频链接留给团队填写。当前 GitHub 仓库为 public，提交前仍应从退出登录的窗口验证教师可访问。

视频演示录制说明见 [中文视频演示手册](reports/5003-video-demo-runbook.md)。它按作业要求规划约 6 分钟的屏幕录制，包含代码窗口安排、数据库只读查询、ER 图讲解、权限流程和上传视频前的检查。

部署文件提供 Linux Docker Compose 起点；当前电脑没有 Docker，不能声称容器和 HTTPS 已经验证。尚未购买服务器或向全校开放。报告应分别陈述已执行的测试与未来目标，保留 AI 辅助和团队贡献记录。
