# 05：账号完善与界面重构

> 历史界面迭代记录。当前使用固定应用框架、紧凑列表与黑白双主题，已移除旧滚动锁覆盖；详见 [06：个人文件空间与站内管理](06-files-workspace.md)。

## 范围与设计取舍

本轮响应用户提出的自动跳动、收藏时尺寸变化、缺少个人资料和账户入口不合理的问题。保留 Django / PostgreSQL / React / Vite，不迁移到其他认证服务或 Next.js。

- 接入 shadcn CLI 4.21.0 生成的真实源码组件，使用 Tailwind 4：Button、Input、Textarea、Label、Card、Badge、Avatar、DropdownMenu、Dialog、Separator、Skeleton、Sonner。配置位于 `frontend/components.json`，组件源代码归项目维护。
- 以中性白色与原有低饱和绿色为主题；桌面左侧工作区导航，右上角账户按钮，手机顶部精简导航。没有加入 API key、余额、付费套餐、站外联系等参考网站特有功能。
- 登录仍使用固定用户名与密码，注册仍需单次邀请。没有新增学校身份验证、邮箱收集、邮件发送或虚假的“已发送重置邮件”流程。忘记密码时明确联系课程管理员。
- 昵称可编辑，可含中文，用于资源与评论的作者展示；用户名保持稳定且可辨认。简介仅在本人设置中展示；没有公开主页、姓名／学号等额外身份信息收集。
- 当前头像默认使用昵称／用户名的前两个 Unicode 字符并支持四种配色；也支持受限图片上传。服务端校验 PNG/JPEG/WebP、解码和重编码为 WebP、缩小尺寸并限制上传体积。
- 页面使用 React 状态导航，尚无独立可分享的个人资料 URL；刷新后回到共享区。未引入多余的公开个人主页路由。

## 为什么旧页面会跳

旧 `App.tsx` 每 20 秒增加 revision；查询 effect 每次先设置 loading 并将列表清空。收藏成功也增加 revision，因此整个网格卸载、替换为加载提示，再挂载，页面高度和滚动位置随之变化。自定义居中弹窗和“Save resource / Saved”不同长度进一步放大了视觉变化。

修复不是单纯换 CSS：

1. TanStack Query 管理服务器数据。相同查询的后台刷新保留现有数据；初次查询才显示与卡片同尺寸的骨架。不同筛选不冒用旧结果。
2. 收藏先只更新对应资源的布尔状态；同一资源在请求期间禁止重复提交；失败回滚，权限类失败清除资料信息；结束后后台同步真实结果。
3. 固定卡片高度、标题／简介行数、收藏按钮宽度与详情弹窗外框，滚动限制在弹窗内部。保留浏览器页面滚动条宽度，减少开关 Radix 弹窗和菜单引起的横移。Textarea 不使用自动随内容改变高度的 `field-sizing-content`。
4. 解析进行中用短周期轮询；终态改为较慢的 20 秒权限／内容刷新，隐藏标签页暂停；回到前台重新校验。没有为了消除跳动而停止权限同步。
5. 每次登录创建独立 QueryClient，退出先取消查询并清缓存；会话过期转回登录。缓存不写入 localStorage。资料详情收到 403/404 后不继续展示旧正文或讨论，收藏退化为无标题的不可用占位。

注意：后台鉴权每次请求立即执行，但已经显示在另一位同学浏览器中的内容需要下一次刷新才能移除，通常在前台 20 秒内；本轮没有 WebSocket 服务端推送。已经阅读、复制或下载的内容无法收回。

## 数据库与账号接口

保留已有 Django User，不更换认证主表，也不重置演示账号密码。新增可选 OneToOne `Profile`，迁移为 `0002_profile`。

| 字段 | 约束与含义 |
| --- | --- |
| user_id | 外键、唯一，用户删除时随之删除 |
| display_name | 最多 60 字符；可留空并回退用户名 |
| bio | 最多 500 字符；可留空，仅本人接口返回 |
| avatar_color | sage / blue / violet / amber，API 和数据库 CHECK 双重限制 |

新注册在兑换邀请的同一事务中创建 Profile。旧账号缺少 Profile 时只读接口提供默认值，不在 GET 中写库；首次保存锁定用户行并创建，避免并发产生重复个人资料。

- `GET /api/profile/`：仅本人资料，登录／session 响应也包含此信息。
- `PATCH /api/profile/`：白名单接受 display_name、bio、avatar_color，拒绝 user、username、is_staff、password、email 等非资料字段。
- `POST /api/password/`：校验当前密码、Django 密码规则及新旧不同；锁定用户行防止并发覆盖；使用 update_session_auth_hash 保留当前会话，旧密码和其他会话失效。接口返回新 CSRF token。
- 资源／评论序列化增加独立的显示昵称字段，通过 select_related 获取 Profile，避免逐行查询。不会返回作者简介或密码。

## 回归验证

2026-09-06 本机实际结果：40 个后端测试全部通过（其中 11 个新增账号测试）；5 个 Edge 浏览器测试全部通过，最终一轮耗时 46.5 秒；TypeScript／Vite 生产构建通过；迁移一致性检查为 No changes detected；受控存储对账通过。桌面、手机共享区与个人资料页截图均已检查。

布局测试实际跨过一次 20 秒刷新，确认同一卡片 DOM 没有卸载、边界框不变；收藏成功、模拟服务器失败回滚和详情收藏按钮切换也通过边界框断言。这是指定样本和浏览器的回归证据，不宣称所有设备上的布局偏移都已消除。

测试还暴露了两个开发问题并已处理：Vite 旧进程未加载新增路径别名，需要重启；头像颜色单选框原来的裁剪隐藏方式不便直接点击，改为覆盖整个色块的透明原生控件，保留键盘焦点。原共享区测试假定永远有 5 份演示公开资料，与用户实际修改后的数据不符；现改为创建独立检索样本并在 finally 中删除，不还原或覆盖用户资料。

后端新增 `backend/library/tests/test_accounts.py`：兼容旧账号、中文资料保存、他人资料隔离、字段白名单、长度与颜色范围、匿名拒绝、CSRF、密码强度、当前密码、其他会话失效、注册事务与失败不消耗邀请。

浏览器新增 `tests/e2e/accounts-layout.spec.ts`：账户菜单键盘入口、资料保存与重载、手机布局、退出切换用户、闲置超过 20 秒、收藏成功与模拟失败回滚、卡片 DOM 是否卸载、弹窗／按钮边界框、注册密码确认及修改密码流程。原有双账号 PDF 分享／撤回／下载权限测试保留。

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py test library.tests --noinput
.\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
npm.cmd --prefix frontend run build
$env:DEMO_PASSWORD = '从 .local/demo-login.md 读取'
node node_modules\@playwright\test\cli.js test
```

浏览器测试要求本机前端、后端、数据库和 worker 已启动。注册测试会创建 `e2e_account_` 前缀的独立模拟账号与已使用的测试邀请，不用于真实同学注册；演示账号原资料和收藏会在测试结束时恢复。

## 仍需讨论

是否需要真实头像上传、公开个人主页、验证邮箱与自助密码找回，留待使用反馈决定。本轮不把这些未确认功能悄悄加入范围，也不将基础限流当作生产级反滥用保护。用户可先试用新版布局，再基于实际使用继续讨论视觉密度与个人资料字段。

本轮代码、界面、测试和文档均由 AI 辅助实现，保留贡献披露；不将生成代码量视为用户独立完成的工作量。
