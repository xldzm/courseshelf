# Linux 部署准备

这是尚未在 Docker 环境运行的配置起点，不是已经完成上线的证明。本轮仅验证了 Windows 本地应用与真实 PostgreSQL。真实试用前必须处理 `docs/04-implementation.md` 中的上线条件。

## 组件

- `db`：PostgreSQL 18，数据库端口不对公网开放；首次初始化时建立非超级用户 `courseshelf` 和同名数据库。
- `web`：Django + Gunicorn，使用同源会话与安全 Cookie；不暴露宿主机端口。
- `worker`：单个 PDF 处理进程，独立容器资源限制，共享受控 PDF 卷。
- `gateway`：Caddy 提供构建后的 React 文件并代理 `/api/`、`/admin/`、`/static/`，使用域名配置 HTTPS。

PostgreSQL 18 的数据卷挂载在 `/var/lib/postgresql`。不要把不同主版本的数据目录直接替换使用。数据库初始化脚本仅首次创建空卷时执行，修改密码环境变量不会自动修改已有角色密码。

## 首次启动顺序

1. 准备 Linux 主机、Docker Compose、你控制的域名和 DNS；确认预算，不使用开发演示密码。
2. 将 `deploy/.env.production.example` 复制成根目录 `.env`，替换全部占位值。生成至少 50 字符的随机 `SECRET_KEY`，为数据库管理员和应用角色分别设置不同强密码。
3. `ALLOWED_HOSTS` 填实际域名，`CSRF_TRUSTED_ORIGINS` 填相同域名的完整 HTTPS origin，`DOMAIN` 填域名。防火墙仅允许必要的管理入口与 80／443。
4. 执行以下命令，先迁移再启动 Web 和 Worker：

```sh
docker compose config --quiet
docker compose build
docker compose up -d db
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py createsuperuser
docker compose up -d web worker gateway
docker compose exec web python manage.py check --deploy
docker compose exec web python manage.py reconcile_storage
```

不要在生产执行 `seed_demo`。默认开启安全 Cookie、HTTPS 重定向和 HSTS，因此 HTTP 裸 IP 访问不是可用的生产登录方式。代理应是 Web 的唯一网络入口，防止伪造转发头。

配置中的内存上限只是初始预算，尚未通过 2 GB 主机实测，必须观察数据库、Web 和 PDF 子进程峰值。不能因为写了 mem_limit 就声称机器一定够用。

## 备份与恢复演练清单

第一版先使用维护窗口，不承诺数据库与文件的在线热一致快照。备份文件可能包含私密资料、密码哈希和会话信息，按敏感数据保护。

1. 暂停外部访问、Web 写入和 Worker，确认没有正在执行的上传／删除／解析；暂停孤立文件清理。
2. 在这个无写入窗口中保存 `courseshelf` 数据库的 `pg_dump --format=custom` 和完整 `private_files` 卷，使用同一个备份批次标识。
3. 记录应用迁移版本、数据库主版本、文件数量、哈希清单；保护需要单独保存的密钥。只有备份与校验成功后才恢复服务。
4. 在全新隔离数据库和空文件卷中恢复，禁止覆盖当前运行库。使用 `pg_restore --no-owner` 等与目标角色相匹配的参数，确保迁移版本一致。
5. 暂不启动对账删除，先运行 `reconcile_storage` 核对每个附件的存在性、大小、哈希和必要子记录；执行跨账号搜索、收藏不可用与鉴权下载测试。
6. 保存命令、输出、耗时与问题，明确恢复点和恢复时长。完成演练后才在报告中写“恢复已验证”。

`reconcile_storage` 默认只读审计。`--delete-orphans` 会删除没有数据库引用且超过 24 小时的 PDF；只有确认不是备份／恢复窗口并完成核对后，才允许操作。不要把清理命令作为修复丢失文件的办法。
