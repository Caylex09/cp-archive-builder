# CP Archive 三仓部署指南

目标地址为 **https://cp-archive.cyx2009.top/**。账号为 `Caylex09`，三个仓库的默认分支均为 `main`。本地只维护一个工作区，在 Ubuntu 24.04 的 WSL Bash 操作。

| GitHub 仓库 | 可见性 | 你在哪里修改 | 保存的内容 |
| --- | --- | --- | --- |
| [cp-archive](https://github.com/Caylex09/cp-archive) | **Private** | `archives/` | 题目、比赛、课件、公告、密码、加密快照 |
| [cp-archive-builder](https://github.com/Caylex09/cp-archive-builder) | **Public** | 工作区根目录 | `site-src/` 里的 Vue 源码、Python 构建器、测试、工作流 |
| [cp-archive-pages](https://github.com/Caylex09/cp-archive-pages) | **Public** | GitHub App 自动更新 | 编译后的前端、访客目录、加密文件、路由入口、域名配置 |

工作流从 Builder 运行，用 [GitHub App 临时令牌](https://github.com/actions/create-github-app-token) 分别访问两个目标仓库。快照只写回私有内容仓库。公开仓库用 [GitHub Pages 分支发布](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)，不占用个人主页仓库。个人 GitHub Free 支持[公开仓库的 Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)，Builder 的测试和部署都使用公开仓库的标准 `ubuntu-latest` 运行器，按 [GitHub Actions 计费说明](https://docs.github.com/en/billing/concepts/product-billing/github-actions) 免费且不占用私库计算额度。私有仓库有每月包含的计算额度，超额可能收费。大型运行器、缓存和制品存储有各自的计费规则。无需 PAT、第二套内容目录或单独的服务器。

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
git add -- .gitattributes .gitignore .github README.md DEPLOY.md requirements.txt builder site-src tests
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
| Webhook → Active | 取消勾选 |
| Repository permissions → Contents | **Read and write** |
| Metadata | 默认只读，其余权限保持关闭 |
| Where can this GitHub App be installed? | **Only on this account** |

创建后按以下顺序操作。

1. 在 General 页复制 **Client ID**。不要复制 App ID、Client secret 或 Installation ID。
2. 在 Private keys 区域[生成一把私钥](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps)，妥善保存下载的 PEM。不要把它放入工作区。
3. 按 [Install App](https://docs.github.com/en/apps/using-github-apps/installing-your-own-github-app) → Caylex09 → **Only select repositories**，只选择 `cp-archive` 和 `cp-archive-pages`。App 无需安装到 Builder。两个目标仓库都要允许该 App 向 `main` 推送。若有分支规则，核对是否会拦截，不要全局放开权限。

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

第一次且没有历史状态时，在可信终端生成一次 `BUILD_STATE_KEY` 并立即存入密码管理器。已有 `archives/.training-state/state.enc` 时沿用原密钥。

```bash
python3 -c 'import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())'
```

管理员密码和构建密钥也要独立备份。不要使用预览密码。条目密码仍在私有 YAML 维护，无需创建密码 JSON、仓库名变量、PAT 或 GitHub App Client secret。设置 Client ID 后，定时发布和匹配的代码推送都会启用，请先确认资料可以上线。参见 GitHub 的[仓库变量](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables)和[仓库机密](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)。

## 5. 首次构建与启用 Pages

1. 进入 Builder 的 [Actions → Deploy CP Archive](https://github.com/Caylex09/cp-archive-builder/actions/workflows/deploy.yml)，点 [Run workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)，选择 `main`，**首次将 `refresh_contest` 留空**。发布过程中避免同时推送。
2. 构建通过后，私有 `cp-archive` 中应有机器人写回的 `.training-state/state.enc` 及密文，公开 `cp-archive-pages` 应出现 `index.html`、`404.html`、`.nojekyll`、`assets/` 和 `data/`。首次向公开仓库推送成功后文件即公开，不需要等域名生效。
3. 在**公开站点仓库**的 [Settings → Pages](https://github.com/Caylex09/cp-archive-pages/settings/pages) 中选择 **Deploy from a branch → main → / (root) → Save**。只在 `cp-archive-pages` 开启 Pages。
4. 等待 `cp-archive-pages` 的 [Pages 部署任务](https://github.com/Caylex09/cp-archive-pages/actions) 成功。Builder 绿色表示推送完成，Pages 仍有独立的发布过程。默认地址为 `https://caylex09.github.io/cp-archive-pages/`，以 Pages 设置页显示为准。
5. 在 WSL 根目录执行 `git -C archives pull --ff-only`，同步机器人提交。若私库有未提交的本地修改，先妥善保存。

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

## 日常更新

| 修改 | 在哪个仓库推送 | 何时发布 |
| --- | --- | --- |
| 题目、课件、比赛、公告、公开备注或条目密码 | 根目录下的 `archives/` | 手动运行 Builder 或等每日定时构建 |
| 前端、Python 构建器、requirements.txt、部署工作流 | 工作区根目录 | 推送到 main 自动构建 |
| Builder 文档或只改测试 | 工作区根目录 | 不触发站点部署 |
| 编译产物和密文 | 交给 App | 文件无变化不会产生新提交 |

定时构建采用 `23 4 * * *`，即北京时间每天 12:23，GitHub [计划任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) 可能延迟。公开 Builder 连续 60 天没有仓库活动时，GitHub 会自动停用定时任务。仅在另外两个仓库推送无法保持 Builder 活跃，届时到 Builder 的 Actions 中重新启用工作流。内容仓库推送不会立即触发跨仓库构建。需要立即生效时，前往 [Deploy CP Archive](https://github.com/Caylex09/cp-archive-builder/actions/workflows/deploy.yml) 运行一次。两个仓库都改了时先推资料，再推 Builder。

### 只更新一份课件备注

```bash
cd /home/cyx-oi/cp-archive
git -C archives pull --ff-only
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
git add -- site-src builder tests
git diff --cached --stat
git commit -m "Update CP Archive frontend and builder"
git push
```

发布完成后下次编辑前执行 `git -C archives pull --ff-only`。单独运行根目录的 `git pull` 不会同步私有资料。

### 什么时候填写 refresh_contest

| 改动 | 参数 |
| --- | --- |
| 首次上线、新增比赛、改公告或备注、更新前端和课件 | 留空 |
| 修改密码、比赛时间或公开开关，已有快照仍符合公开条件 | 留空 |
| 更新题库当前题面，保留旧比赛版本 | 留空 |
| 更新已发布比赛的名称、说明、题单、`letters`、时空限制、题面或附件 | 填一个比赛编号，如 `5`，不加 `#` |
| 一道题用于多场比赛，需要全部更新 | 每场单独运行一次，依次等待完成 |

游客的比赛题面和题目来源取自已发布快照。管理员构建包与本地预览读取当前源文件。首次发布会创建全部比赛的快照。上线后避免复用旧编号，确需调整时必须刷新对应旧编号的快照。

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
git bundle create ../cp-archive-builder.bundle --all
git -C archives bundle create ../../cp-archive-sources.bundle --all
git bundle verify ../cp-archive-builder.bundle
git -C archives bundle verify ../../cp-archive-sources.bundle
```

- **普通改错**。用相应仓库的 `git log --oneline` 找到内容提交，使用 `git -C archives revert <内容提交号>` 或 `git revert <构建器提交号>`，检查后推送并重新发布。若错误版本已被固定到比赛快照，恢复正确源文件后手动刷新对应编号。
- **快照恢复**。保留同一提交中的整个 `archives/.training-state/` 和原始 `BUILD_STATE_KEY`。先在备份副本核实二者匹配。不要删除状态、随意替换密钥或直接回退机器人提交。
- **误公开**。暂停 Builder 的 Deploy CP Archive，必要时先在 `cp-archive-pages` [Unpublish site](https://docs.github.com/en/pages/getting-started-with-github-pages/unpublishing-a-github-pages-site)。撤站后站点仓库仍可访问，若含敏感数据还需立即限制仓库可见性，排查公开历史、旧链接及已披露凭据。修复源文件、处理旧版本和受影响密码后再恢复自动发布。
- **改管理员密码**。在 Builder 更新 `ADMIN_PASSWORD`，保持 `BUILD_STATE_KEY` 不变，再手动构建。旧版本仍可被保存，怀疑泄露时评估所有条目密码和管理员资料。更换 App 私钥时先更新 Secret，验证后撤销旧钥。

## 常见故障

| 症状 | 处理 |
| --- | --- |
| 根目录 `git status` 看不到课件修改 | 使用 `git -C archives status`。两个仓库互相独立。 |
| 本地 503 | 运行 `.venv/bin/python -m builder.check`，先看第一条 Build error。检查空密码、重复字段、附件路径及公开比赛的题目权限。 |
| 没有 Run workflow 或任务跳过 | 核对默认分支 main、仓库名及可见性。检查 Actions 是否启用，自动构建还要先填写 Client ID。 |
| 配置检查失败 | 检查 Builder 仓库级变量和 `archive-build` 环境的三个 Secret，确认环境允许 `main` 分支。Client ID 不能有空格或换行，PEM 须完整。 |
| App 令牌失败、404、403 | 确认是个人 App，安装范围包含两个目标仓库、Contents 为读写、私钥与 Client ID 属于同一 App。检查分支保护及安装权限是否生效。 |
| Private archive build failed | 公开日志会隐藏私有构建的详细输出。在本地更新两个仓库，运行 `.venv/bin/python -m builder.check`。源文件无误时再检查快照密钥、状态目录和刷新编号。不要将私有日志贴到公开 Issue。 |
| 快照写回被拒绝或站点推送冲突 | 确认两个仓库默认分支为 main。有并行提交时从最新 main 再运行，避免强推。快照可能已写回，先同步。 |
| Builder 成功但网站没更新 | 看 `cp-archive-pages` 的 main 和 Pages 部署记录，确认 Source 是分支根目录。首次未触发时可由拥有管理权且已验证邮箱的账号在站点仓库 main 推送一次空提交，详见 [Pages 发布来源](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)。 |
| 域名切换后白屏或资源 404 | 核对站点仓库根目录 `CNAME`，绑定域名后再次运行 Builder，检查 JS、CSS、data 路径。 |
| Cannot decrypt private build state 或 Missing snapshot resource | 暂停发布，找回匹配的构建密钥和完整私有快照。 |

大课件会增加仓库历史和发布体积，注意 [GitHub Pages 站点上限](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits/)。
