# CP Archive 三仓部署指南

目标地址为 **https://cp-archive.cyx2009.top/**。账号为 `Caylex09`，三个仓库的默认分支均为 `main`。本地只维护一个工作区，在 Ubuntu 24.04 的 WSL Bash 操作。

| GitHub 仓库 | 可见性 | 你在哪里修改 | 保存的内容 |
| --- | --- | --- | --- |
| [cp-archive](https://github.com/Caylex09/cp-archive) | **Private** | `archives/` | `main` 存资料和密码，`build-state` 存加密快照 |
| [cp-archive-builder](https://github.com/Caylex09/cp-archive-builder) | **Public** | 工作区根目录 | `site-src/` 里的 Vue 源码、Python 构建器、测试、工作流 |
| [cp-archive-pages](https://github.com/Caylex09/cp-archive-pages) | **Public** | GitHub App 自动更新 | 编译后的前端、访客目录、加密文件、路由入口、域名配置 |

公开 Builder 使用 [GitHub App 临时令牌](https://github.com/actions/create-github-app-token) 读取私库、写回加密快照，并推送到 [GitHub Pages 发布分支](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)。[私库推送自动发布](#私库推送自动发布)由 GitHub App 和 Cloudflare Worker 触发，测试和构建都在公开仓库运行。

**首次上线**按这个顺序操作，检查资料 → 创建三个空仓库 → 推私有资料 → 推 Builder → 配置个人 App 和凭据 → 手动构建 → 启用 Pages → 绑定域名后再构建。已经完成首次发布时，直接看[日常更新](#日常更新)。

## 1. 本机检查

```bash
cd /home/cyx-oi/cp-archive
git rev-parse --show-toplevel
git -C archives rev-parse --show-toplevel
git status -sb
git -C archives status -sb
git remote -v
git -C archives remote -v
git check-ignore -v archives/
git ls-files -- archives/
.venv/bin/python -m builder.check
```

两个仓库的顶层应分别是 `/home/cyx-oi/cp-archive` 和 `/home/cyx-oi/cp-archive/archives`。当前工作区已初始化好。根仓库应忽略 `archives/`，`git ls-files -- archives/` 应无输出。两个仓库分别提交，子目录不是 Git 子模块。

新电脑安装依赖时按 [本地安装说明](README.md#首次安装) 安装 Python 3.12、Linux 版 Node.js 22 和依赖。用 `type -a node npm` 检查两个命令，若 npm 来自 `/mnt/c/Program Files/nodejs/`，先按 [微软 WSL 指南](https://learn.microsoft.com/en-us/windows/dev-environment/javascript/nodejs-on-wsl) 在 WSL 配置 nvm，再执行 `nvm install 22`、`nvm use 22` 和 `npm --prefix site-src ci`。已有依赖可直接预检，无需每次重装。

### 第一次上传前逐项检查

- **仅内容仓库 `cp-archive` 设为 Private**。它和它的历史中有明文条目密码、题解、标程和原始课件。公开仓库生成的 [Pages 网站仍可公开访问](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site)。外部访客可下载发布到网站的加密文件。若要求逐人授权或撤销已下载内容，当前静态站不提供这种能力。
- **公开目录**包括标题、标签、难度、时间和课件关联信息。首页公告与详情页的 `index.md` 全文公开，锁定正文也不会隐藏备注。检查所有页面备注和外链，特别是 B 站视频、网盘和第三方题面。点开含视频的备注会加载 B 站播放器。
- **公开正文**以本次 `builder.check` 输出为准。检查公开备注内的演示密码，确保正式内容没有复用它。
- 比赛解锁后可读整场题面及附件。公开比赛的快照内只能有公开题目。检查原题、附件、视频的发布权限。管理员可查看全部题目文件和密码。请单独生成管理员长密码，并对需要保密的内容采用难猜的条目密码。
- 预检读取当前源文件，不会复现已发布的历史快照。首次发布后，还需按第 7 步核对线上结果。

在根目录用 `.venv/bin/python -m builder.preview --watch` 启动[本地预览](http://127.0.0.1:4189/)。按提示输入临时管理员密码，改内容或前端后保存并刷新。修改 Python 构建器后重启。预览不读写线上快照，不要将本地服务或项目根目录对外开放。

**公开仓库保留历史版本**。访客可能取得旧目录、过去公开的阅读密钥及旧密文。公开过的内容不能靠改密码或删除最新版来收回。需要彻底保密的原件请勿放到会打包发布的目录中。

## 2. 创建仓库并首次推送

在 [GitHub 新建仓库](https://github.com/new) 中选择个人账号，按上表建立三个**空仓库**，不要创建 README、许可证或 .gitignore。只有 `cp-archive-pages` 需要在首次发布前保持空白，之后由 App 管理。请勿使用已有个人主页仓库。名称与可见性在 [deploy.yml](.github/workflows/deploy.yml) 中固定，工作流会检查并拒绝不匹配的目标。

以下命令适用于本机当前的两个新仓库，要求已配置 [GitHub SSH](https://docs.github.com/en/authentication/connecting-to-github-with-ssh)。若已有 `origin`，先核对 `git remote -v` 与 `git -C archives remote -v`，跳过对应的添加命令。远端非空时先核实已有历史，不要强推。

### 先推私有资料

```bash
cd /home/cyx-oi/cp-archive
git -C archives remote add origin git@github.com:Caylex09/cp-archive.git
git -C archives remote -v
git -C archives add -- .gitattributes .gitignore README.md common problems contests resources home
git -C archives diff --cached --stat
```

确认目标显示 **Private**。根层应直接看到 `problems/`、`contests/`、`resources/` 等，不能再包一层 `archives/`。检查没有 App 私钥、管理员密码或构建密钥。

```bash
git -C archives commit -m "Initialize private CP Archive sources"
git -C archives push -u origin main
```

### 再推公开 Builder

```bash
git remote add origin git@github.com:Caylex09/cp-archive-builder.git
git remote -v
git add -- .gitattributes .gitignore .github README.md DEPLOY.md requirements.txt builder site-src tests webhook
git diff --cached --name-only
git ls-files -- archives/
```

确认 `origin` 指向公开的 `cp-archive-builder`。检查清单中没有私有资料、`.venv/`、`node_modules/`、`dist/` 或密钥，最后一条命令应无输出。若复用旧仓库，先检查整个提交历史和过去的 Actions 日志，避免把曾经提交过的资料一起公开。然后提交。

```bash
git commit -m "Set up CP Archive builder and Pages deployment"
git push -u origin main
```

首次推送时尚未设置 App Client ID，自动发布会跳过。可先看 [Validate builder and frontend](https://github.com/Caylex09/cp-archive-builder/actions/workflows/test.yml) 是否通过。PR 测试用临时样例，不读取内容仓库，也不引用部署环境。合并前审阅工作流、依赖和构建代码。仅授予可信人员写权限，合并到 `main` 的代码有机会接触部署凭据。参见 [GitHub Actions 安全建议](https://docs.github.com/en/actions/reference/security/secure-use)。

## 3. 注册个人 GitHub App

在个人账号的 [Developer settings → GitHub Apps → New GitHub App](https://github.com/settings/apps/new) 建一个独立 App。不要更改训练营组织的 App 或复制组织私钥。参见 [注册 GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app)。

| 表单项 | 建议值 |
| --- | --- |
| GitHub App name | `caylex09-cp-archive-deploy`，如已占用可换名 |
| Homepage URL | `https://github.com/Caylex09/cp-archive-builder` |
| Callback URL | 留空，不使用用户登录 |
| Webhook → Active | 首次部署前可先关闭，部署 Worker 后按下文启用 |
| Repository permissions → Contents | **Read and write** |
| Metadata | 默认只读，其余权限保持关闭 |
| Where can this GitHub App be installed? | **Only on this account** |

创建后按以下顺序操作。

1. 在 General 页复制 **Client ID**。不要复制 App ID、Client secret 或 Installation ID。
2. 在 Private keys 区域[生成一把私钥](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps)，妥善保存下载的 PEM。不要把它放入工作区。
3. 按 [Install App](https://docs.github.com/en/apps/using-github-apps/installing-your-own-github-app) → Caylex09 → **Only select repositories**，只选择 `cp-archive` 和 `cp-archive-pages`。后续启用推送自动发布时再加入 Builder，并接受 Actions 权限。允许 App 读取资料库的 `main`、创建及更新资料库的 `build-state`、向 Pages 仓库的 `main` 推送。若有分支规则，核对是否会拦截，不要全局放开权限。

## 4. 只在 Builder 设置一项变量和三项 Secret

1. 在公开 Builder 的 [Settings → Environments](https://github.com/Caylex09/cp-archive-builder/settings/environments) 中新建 `archive-build`。Deployment branches and tags 选择 **Selected branches and tags**，只添加 **Branch** 类型的 `main`。若要无人值守定时发布，不设置人工审批。GitHub Free 的公开仓库可以使用[部署环境与分支限制](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)。
2. 在该环境的 **Environment secrets** 中保存下面三项 Secret。若之前已经按旧版教程配置了 Repository secrets，先将原值从密码管理器填入环境，再移除同名仓库级副本。保持原 `BUILD_STATE_KEY` 不变。
3. 在同一 Builder 仓库的 Settings → Secrets and variables → Actions → **Variables** 添加一个 **Repository variable**。任务启动前的条件判断会读取 Client ID，所以这一项放在仓库层。

| 入口 | 名称 | 值 |
| --- | --- | --- |
| Environment secrets | `ARCHIVE_APP_PRIVATE_KEY` | 整份 PEM 文本，含首尾标记和真实换行 |
| Environment secrets | `ADMIN_PASSWORD` | 独立、随机的管理员长密码，建议不要与条目共享 |
| Environment secrets | `BUILD_STATE_KEY` | 32 字节随机密钥的标准 Base64，保留末尾的 `=` |
| [Repository variables](https://github.com/Caylex09/cp-archive-builder/settings/variables/actions) | `ARCHIVE_APP_CLIENT_ID` | 最后填个人 App 的 Client ID，单行无引号和首尾空白 |

第一次且没有历史状态时，在可信终端生成一次 `BUILD_STATE_KEY` 并立即存入密码管理器。已有 `build-state` 分支或旧版 `main` 上的 `.training-state/state.enc` 时沿用原密钥。

```bash
python3 -c 'import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())'
```

管理员密码和构建密钥也要独立备份。不要使用预览密码。条目密码仍在私有 YAML 维护，无需创建密码 JSON、仓库名变量、PAT 或 GitHub App Client secret。设置 Client ID 后，定时发布和匹配的代码推送都会启用，请先确认资料可以上线。参见 GitHub 的[仓库变量](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables)和[仓库机密](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)。

## 5. 首次构建与启用 Pages

1. 进入 Builder 的 [Actions → Deploy CP Archive](https://github.com/Caylex09/cp-archive-builder/actions/workflows/deploy.yml)，点 [Run workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)，选择 `main`，**首次将 `refresh_contest` 留空**。发布过程中避免同时推送。
2. 构建通过后，私有 `cp-archive` 的 [build-state 分支](https://github.com/Caylex09/cp-archive/tree/build-state)中应有机器人写回的 `.training-state/state.enc` 及密文，公开 `cp-archive-pages` 应出现 `index.html`、`404.html`、`.nojekyll`、`assets/` 和 `data/`。首次向公开仓库推送成功后文件即公开，不需要等域名生效。
3. 在**公开站点仓库**的 [Settings → Pages](https://github.com/Caylex09/cp-archive-pages/settings/pages) 中选择 **Deploy from a branch → main → / (root) → Save**。只在 `cp-archive-pages` 开启 Pages。
4. 等待 `cp-archive-pages` 的 [Pages 部署任务](https://github.com/Caylex09/cp-archive-pages/actions) 成功。Builder 绿色表示推送完成，Pages 仍有独立的发布过程。默认地址为 `https://caylex09.github.io/cp-archive-pages/`，以 Pages 设置页显示为准。
5. 核对资料库的 `main` 仍是你推送的提交。机器人只写 `build-state`，本地日常编辑继续使用 `main`。

### 从旧版迁移快照

1. 保留私库 `main` 上的 `.training-state/` 和原来的 `BUILD_STATE_KEY`。如果旧版机器人曾写回过提交，先妥善保存本地改动，再执行一次 `git -C archives pull --ff-only`。不要手动从 `main` 新建 `build-state`。
2. 将新版 Builder 推送到 `main` 后，首次部署会把私库旧快照复制到独立目录。构建成功后才推送 `build-state`，新分支只含 `.training-state/`，没有资料库的提交历史。之后每次构建优先读取该分支，快照未变时跳过提交。Worker 只处理 `main` 推送，无需重新部署。
3. 确认 [部署成功](https://github.com/Caylex09/cp-archive-builder/actions/workflows/deploy.yml)，检查新分支的 `state.enc`、`manifests/` 和 `resources/`，并按下文备份。旧版 `main` 上的快照可保留作迁移备份。确认备份有效后，也可自行从 `main` 移除旧目录。不要删除或合并 `build-state`，否则可能回退到过时的旧副本或无法发布。

## 6. 绑定 cp-archive.cyx2009.top

1. 在[个人 Settings → Pages](https://github.com/settings/pages) 验证 `cyx2009.top`，如已验证可跳过。按[域名验证说明](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages) 添加指定 TXT 并保留。
2. 在 **cp-archive-pages** → Settings → Pages → Custom domain 填写 `cp-archive.cyx2009.top` 并保存。分支发布会在站点仓库根目录产生 `CNAME` 文件。构建器会保留它。
3. 在 DNS 面板添加下表中的记录。只修改 `cp-archive` 子域名，避免影响主站和博客。已有同名记录时先确认原用途和冲突。

| 类型 | 主机记录 | 目标 | TTL |
| --- | --- | --- | --- |
| CNAME | `cp-archive` | `caylex09.github.io` | 自动 |

4. 确认站点仓库的 `CNAME` 内容为 `cp-archive.cyx2009.top`，**再次运行 Builder 的 Deploy CP Archive**，刷新参数留空。构建器读取此文件后，将 Vite 根路径从 `/cp-archive-pages/` 切换为 `/`。删除自定义域名时同样需要重建。
5. 等待 DNS 及证书生效，启用 **Enforce HTTPS**。参见 [GitHub 自定义域名说明](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site)。确认 HTTPS 正常后再输入正式密码。

History 路由不带 `#`。直接刷新子页面时 GitHub Pages 用 `404.html` 加载应用，初始 HTML 请求可返回 404，但页面内容应能正常显示。首页、JS、CSS 与真实数据文件应返回 200。

## 7. 上线验收

在无痕窗口使用最终域名。只有 HTTPS 正常后才输入正式密码。

- [ ] [首页](https://cp-archive.cyx2009.top/) 显示公告，深浅主题可切换。导航无 `/#/`，样式和字体加载正常。
- [ ] [题库](https://cp-archive.cyx2009.top/problems) 目录完整。直接访问并刷新 [题目 #2](https://cp-archive.cyx2009.top/problem/2)，检查引用、公式和来源链接。
- [ ] [比赛 #5](https://cp-archive.cyx2009.top/contest/5) 中 B 题与 [题目 #4](https://cp-archive.cyx2009.top/problem/4) 对应，确认背景图和附件可用。
- [ ] [课件 #1](https://cp-archive.cyx2009.top/resource/1) 的 PDF 可预览、下载。点「展开备注」检查 B 站播放器。外链打开后仍受第三方网站的访问规则约束。
- [ ] 用一个锁定条目测试错误密码、正确密码和重新锁定。另开无痕会话确认未授权时看不到正文。演示密码若已公开，不能用它证明正式内容保密。
- [ ] 管理员可登录、查看条目密码、下载一个比赛包。检查结束后锁定管理员。管理员包包含源码和题解，不能当作选手附件分发。

## 私库推送自动发布

推送 `cp-archive/main` 后，GitHub App 把 Push 事件送到 [Cloudflare Worker](webhook/worker.mjs)。Worker 验证签名、仓库、分支和变更路径，用 GitHub App 身份请求公开 Builder 在 `main` 运行 `deploy.yml`。通知只传 `ref=main`，Builder 从私库读取最新资料。私库无需运行 Actions 或保存 PAT。

### 现有部署

- Worker 为 `cp-archive-webhook`，Webhook URL 为 `https://cp-archive-webhook.2176807108.workers.dev/github`。只有已签名的 POST 请求才有效。
- `home/`、`problems/`、`contests/`、`resources/`、`common/` 的新增、删除、修改都会触发构建。`build-state` 的所有推送都会被忽略。`main` 上的强推和包含至少 2048 条提交的大推送保守地触发一次。重复成功请求会在同一 Cloudflare 节点尽量去重。
- 查看 [App 投递记录](https://github.com/settings/apps/caylex09-cp-archive-deploy/advanced)、[Builder 运行记录](https://github.com/Caylex09/cp-archive-builder/actions/workflows/deploy.yml) 和 [Pages 发布记录](https://github.com/Caylex09/cp-archive-pages/actions)。`202` 表示 Builder 已接受请求，`204` 表示忽略本次事件。产物无变化时不产生新 Pages 提交。
- 需要暂停自动通知时关闭 App 的 Webhook → Active。Builder 的定时、代码推送和手动发布仍独立运行。

### 重新部署 Worker

在项目根目录用 Node.js 22 和 Wrangler 4 运行以下命令。单独推送 Worker 源码不会更新 Cloudflare。

```bash
node --test tests/webhook.test.mjs
npx wrangler@4 login
npx wrangler@4 deploy --config webhook/wrangler.toml
```

普通代码更新会保留已有 Secrets。首次创建或换密钥时才需执行下列额外步骤。

1. [Worker 配置](webhook/wrangler.toml) 的 `APP_ID` 使用 GitHub App 数字编号。将下载的 PEM 放在工作区外，通过标准输入转换到 PKCS#8 并写入 [Worker Secrets](https://developers.cloudflare.com/workers/configuration/secrets/)。给 `WEBHOOK_SECRET` 输入密码管理器生成的独立随机值，在 GitHub 填相同值。

```bash
openssl pkcs8 -topk8 -nocrypt -in /path/to/app.private-key.pem | npx wrangler@4 secret put APP_PRIVATE_KEY --config webhook/wrangler.toml
npx wrangler@4 secret put WEBHOOK_SECRET --config webhook/wrangler.toml
```

2. 打开 [GitHub App 设置](https://github.com/settings/apps/caylex09-cp-archive-deploy)，启用 Webhook，填写本次部署的 HTTPS 地址并加上 `/github`。配置同一 Webhook Secret，开启 SSL 验证。Permissions & events 里设置 Actions 读写、Contents 读写、订阅 Push。
3. 在安装设置里接受新权限，只选 `cp-archive`、`cp-archive-builder` 和 `cp-archive-pages`。**App 权限覆盖三个仓库**，Worker 的[临时令牌](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)限定为 Builder 的 Actions 写权限。限制能修改 Worker 的账号。GitHub 会把这三个仓库的推送元数据发到 Worker，包括文件路径和提交信息，避免把敏感内容写进提交说明。
4. 在 Advanced 检查投递结果。若更换 App 私钥，还需更新 Builder 的环境 Secret `ARCHIVE_APP_PRIVATE_KEY`，核实两端可用后再撤销旧钥。

## 日常更新

| 修改 | 在哪个仓库推送 | 何时发布 |
| --- | --- | --- |
| 题目、课件、比赛、公告、公开备注或条目密码 | 根目录下的 `archives/` | 配置通知后推送到 main 自动构建 |
| 前端、Python 构建器、requirements.txt、部署工作流 | 工作区根目录 | 推送到 main 自动构建 |
| Builder 文档或只改测试 | 工作区根目录 | 不触发站点部署 |
| 编译产物和密文 | App 管理 Pages 的 `main` 和资料库的 `build-state` | 文件无变化不会产生新提交 |

通知未配置或失败时，可以手动运行 [Deploy CP Archive](https://github.com/Caylex09/cp-archive-builder/actions/workflows/deploy.yml)，也可以等待每日定时构建。定时构建采用 `23 4 * * *`，即北京时间每天 12:23。GitHub [计划任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) 可能延迟。公开 Builder 连续 60 天没有仓库活动时，GitHub 会自动停用定时任务，届时到 Builder 的 Actions 中重新启用。

### 只更新一份课件备注

```bash
cd /home/cyx-oi/cp-archive
# 编辑 archives/resources/1/index.md 并保存
.venv/bin/python -m builder.check
git -C archives add -- resources/1/index.md
git -C archives diff --cached --stat
git -C archives commit -m "Update lecture 1 notes"
git -C archives push
```

### 修改前端或构建器

```bash
cd /home/cyx-oi/cp-archive
git pull --ff-only
# 编辑后执行
.venv/bin/python -m unittest discover -s tests
node --test tests/*.test.mjs
git add -- site-src builder tests webhook .github/workflows
git diff --cached --stat
git commit -m "Update CP Archive frontend and builder"
git push
```

如果只有你在同一台电脑维护资料库的 `main`，无需为机器人提交执行 `git pull`。若在网页、另一台电脑或通过 PR 修改了 `main`，编辑前仍要先同步该分支。

### 比赛更新与冻结

**日常发布把 `refresh_contest` 留空。** 每次构建自动同步比赛名称、说明、题单、`letters`、时空限制、文件输入输出、题面和引用的附件。修改一道共用题，所有未冻结的相关比赛会在同一次发布中更新。私库推送通知会自动省略该参数。

**从旧版升级时，已有比赛也会自动同步。** 若某场比赛要保留旧版，请在推送新版 Builder 前先把 `frozen: true` 写入私库的 `contests/<编号>/contest.yml` 并推送。保留原有的 `.training-state/` 和构建密钥。

| 需求 | 操作 |
| --- | --- |
| 保留上次构建的比赛内容 | 配置 `frozen: true`。新比赛没有旧快照时，以首次构建的内容为准 |
| 更新一场已冻结的比赛，之后仍保持冻结 | 手动发布时在 `refresh_contest` 填比赛编号，如 `5`，不加 `#` |
| 恢复自动同步 | 删除 `frozen` 字段或改成 `frozen: false`，下次构建会跟上当前版本 |

冻结只影响比赛阅读内容和相应的题目来源。时间、密码、公开开关和公开备注仍按当前配置发布。公开比赛会逐题检查实际发布的快照，含未公开题目时构建失败。管理员构建包与本地预览读取当前源文件。上线后避免复用旧编号。

## 换电脑、备份和回滚

**换电脑**时先克隆 Builder，再将私有内容检出到 `archives/`。不需要克隆公开站点。进入一个没有同名目录的位置执行。

```bash
git clone git@github.com:Caylex09/cp-archive-builder.git cp-archive
cd cp-archive
git clone git@github.com:Caylex09/cp-archive.git archives
```

**备份**时在工作区根目录分别同步两个仓库，确认工作区干净，再执行以下命令。bundle 只覆盖已提交的历史。内容备份包含明文资料和密码，放到加密备份盘，App 私钥和两份密钥另行保管。

```bash
git pull --ff-only
git -C archives pull --ff-only
git -C archives fetch origin refs/heads/build-state:refs/remotes/origin/build-state
git bundle create ../cp-archive-builder.bundle --all
git -C archives bundle create ../../cp-archive-sources.bundle --all
git bundle verify ../cp-archive-builder.bundle
git -C archives bundle verify ../../cp-archive-sources.bundle
```

- **普通改错**。用相应仓库的 `git log --oneline` 找到内容提交，使用 `git -C archives revert <内容提交号>` 或 `git revert <构建器提交号>`，检查后推送并重新发布。若已冻结的比赛保留了错误版本，恢复正确源文件后在 `refresh_contest` 填写对应编号。
- **快照恢复**。将私库 `build-state` 同一提交中的整个 `.training-state/` 和原始 `BUILD_STATE_KEY` 配对保管。先在备份副本核实二者匹配。不要把快照合并进 `main`，也不要随意替换密钥。
- **误公开**。暂停 Builder 的 Deploy CP Archive，必要时先在 `cp-archive-pages` [Unpublish site](https://docs.github.com/en/pages/getting-started-with-github-pages/unpublishing-a-github-pages-site)。撤站后站点仓库仍可访问，若含敏感数据还需立即限制仓库可见性，排查公开历史、旧链接及已披露凭据。修复源文件、处理旧版本和受影响密码后再恢复自动发布。
- **改管理员密码**。在 Builder 更新 `ADMIN_PASSWORD`，保持 `BUILD_STATE_KEY` 不变，再手动构建。旧版本仍可被保存，怀疑泄露时评估所有条目密码和管理员资料。更换 App 私钥时先更新 Secret，验证后撤销旧钥。

## 常见故障

| 症状 | 处理 |
| --- | --- |
| 根目录 `git status` 看不到课件修改 | 使用 `git -C archives status`。两个仓库互相独立。 |
| 本地 503 | 运行 `.venv/bin/python -m builder.check`，先看第一条 Build error。检查空密码、重复字段、附件路径及公开比赛的题目权限。 |
| 没有 Run workflow 或任务跳过 | 核对默认分支 main、仓库名及可见性。检查 Actions 是否启用，自动构建还要先填写 Client ID。 |
| Webhook 投递失败 | `401` 检查两边签名密钥，`502` 检查 App 私钥、安装范围、Actions 写权限和 Builder 的 `deploy.yml`。修复后在 App 的 Advanced 重投失败请求。 |
| 配置检查失败 | 检查 Builder 仓库级变量和 `archive-build` 环境的三个 Secret，确认环境允许 `main` 分支。Client ID 不能有空格或换行，PEM 须完整。 |
| App 令牌失败、404、403 | 确认是个人 App，安装范围包含资料和 Pages 仓库，使用 Webhook 时还需包含 Builder、Contents 为读写、私钥与 Client ID 属于同一 App。检查分支保护及安装权限是否生效。 |
| Private archive build failed | 公开日志会隐藏私有构建的详细输出。在本地更新两个仓库，运行 `.venv/bin/python -m builder.check`。源文件无误时再检查快照密钥、状态目录和刷新编号。不要将私有日志贴到公开 Issue。 |
| 快照写回被拒绝或站点推送冲突 | 核对 App 对资料库 `build-state` 和 Pages `main` 的写权限。若并行提交导致冲突，重新运行部署以获取最新快照，不要强推。 |
| Builder 成功但网站没更新 | 看 `cp-archive-pages` 的 main 和 Pages 部署记录，确认 Source 是分支根目录。首次未触发时可由拥有管理权且已验证邮箱的账号在站点仓库 main 推送一次空提交，详见 [Pages 发布来源](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)。 |
| 域名切换后白屏或资源 404 | 核对站点仓库根目录 `CNAME`，绑定域名后再次运行 Builder，检查 JS、CSS、data 路径。 |
| Cannot decrypt private build state 或 Missing snapshot resource | 暂停发布，找回匹配的构建密钥和完整私有快照。 |

大课件会增加仓库历史和发布体积，注意 [GitHub Pages 站点上限](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits/)。
