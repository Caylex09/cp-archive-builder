# CP Archive

个人算法竞赛归档。**本地只有一个工作区，日常内容全部放在 `archives/`**。项目根目录是公开构建仓库 `cp-archive-builder`，含 Vue 源码、Python 构建器和工作流。`archives/` 是单独的私有内容仓库 `cp-archive`，由根目录的 Git 忽略。公开的 `cp-archive-pages` 只存发布产物，交给 GitHub App 更新。

下表中的私库链接仅供有权限的维护者使用。公开 Builder 的测试使用临时样例，独立运行无需访问私库。

| 要维护的内容 | 位置 |
| --- | --- |
| [首页公告](https://github.com/Caylex09/cp-archive/blob/main/README.md#首页公告) | [archives/home/](https://github.com/Caylex09/cp-archive/tree/main/home) |
| [页面公开备注](https://github.com/Caylex09/cp-archive/blob/main/README.md#页面公开备注) | 题目、比赛、课件编号目录里的 `index.md` |
| 题目、题解、标程、数据生成器 | [archives/problems/](https://github.com/Caylex09/cp-archive/tree/main/problems) |
| 比赛题单、时间、密码和说明 | [archives/contests/](https://github.com/Caylex09/cp-archive/tree/main/contests) |
| 个人讲课课件 | [archives/resources/](https://github.com/Caylex09/cp-archive/tree/main/resources) |
| 共用依赖 | [archives/common/](https://github.com/Caylex09/cp-archive/tree/main/common) |

[内容维护指南](https://github.com/Caylex09/cp-archive/blob/main/README.md) · [三仓部署指南](DEPLOY.md)

[配置私库推送通知](DEPLOY.md#私库推送自动发布)后，推送资料到 `cp-archive/main` 即可触发公开 Builder 构建并更新 Pages。机器人只向私库的 `build-state` 分支写回加密快照，不会更新资料分支 `main` 或重复触发发布。旧版升级请看[快照迁移](DEPLOY.md#从旧版迁移快照)。

首次上线先确认[哪些内容会公开](DEPLOY.md#第一次上传前逐项检查)。内容提交用 `git -C archives`，构建器和前端源码用根目录的 `git`。表格中的内容路径相对于本地工作区。仅在本机使用时可直接按下方步骤预览。

## 本地预览

### 日常修改

在 WSL 终端进入项目根目录，运行以下命令（已装好依赖时只需这一步）。

```bash
.venv/bin/python -m builder.preview --watch
```

按提示输入本次预览的管理员密码，保持终端运行，打开[本地首页](http://127.0.0.1:4189/)。修改 `archives/` 中的题目、比赛、课件或公告，或者修改 `site-src/` 中的 Vue、CSS、JS 文件，**保存后在浏览器按 F5**。刷新时只重建有改动的部分，无需手动执行 npm。归档重新构建后可能需要重新解锁。报错时查看终端提示，修正文件再刷新。

按 `Ctrl+C` 停止预览。修改 `builder/` 中的 Python 代码后请重启预览。临时构建不会修改正式比赛快照，也不会发布到线上。

### 首次安装

在项目根目录执行，建议在 WSL 内使用 Linux 版 Python 3.12、Node.js 22 和 npm。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm --prefix site-src ci
python -m builder.check
python -m builder.preview --watch
```

运行 `python -m unittest discover -s tests -v` 可以检查构建器。

## 权限

游客可以浏览、搜索所有题目、比赛和课件。带锁条目需要在详情页输入对应密码。解锁后，当前标签页内该条目的锁标记消失，刷新也能继续阅读。点击“重新锁定”只锁定当前条目。比赛密码允许阅读本场题面快照，题库中的单题和课件仍单独解锁。

在 `problem.yml`、`contest.yml` 和 `resource.yml` 中分别填写 `problem_password`、`contest_password` 和 `resource_password`。每项都要填写密码，可以跨题目、比赛和课件重复使用，无需声明关联。相同密码不会联动解锁，修改一处也不会同步修改其他条目。登录管理员后，进入详情页点击“查看题目密码”“查看比赛密码”或“查看课件密码”，即可查看和复制。

默认锁定正文。显式设置 `public: true` 后该项免密阅读。内容仓库应始终保持私有，详见[公开设置](https://github.com/Caylex09/cp-archive/blob/main/README.md#公开设置)。

## 题目难度

在各题的 `problem.yml` 中填写 `rating: 1600`。难度从 800 起，不设上限，省略时显示“未评级”。题库支持按[难度分段](https://github.com/Caylex09/cp-archive/blob/main/README.md#难度与配色)筛选，题目详情和比赛题单同步显示分数。

## 添加课件

将下次讲课的 PDF 和 `resource.yml` 放到 `archives/resources/3/`。填写标题、文件名和密码，日期可省略。

```yaml
title: 课程名称
date: "2026-09-24"
file: slides.pdf
resource_password: "替换为课件独立随机密码"
public: false
```

课件按讲课日期倒序显示。公开题解通过顶栏的[博客](https://blog.cyx2009.top/)访问。题库内部题解仍放在每题的 `editorials/` 中，继续参与比赛题解汇总。参见[课件配置](https://github.com/Caylex09/cp-archive/blob/main/README.md#讲课课件)。

## 从比赛归档题目

在项目根目录填写 `archives/contests/0/contest.yml`，同目录的 `contest.md` 写比赛说明。下面是示例时段。

```yaml
title: 测试赛
start_at: "2026-01-03T09:00:00+08:00"
end_at: "2026-01-03T11:00:00+08:00"
problems: [0]
contest_password: "替换为本场独立随机密码"
```

解锁题目后，题面上方会列出收录该题的比赛和对应题号，点击比赛名即可进入比赛页。公开题目可直接查看。题库只按题号和题名搜索。来源表示本站已发布的收录记录，不推断最初的出题方。

比赛列表和题目来源均按比赛编号从小到大排列。支持只写开始时间，两个时间都省略时显示「时间不详」。时间仅供展示，不控制何时允许解锁。

每次发布自动同步比赛说明、题单、题号、题面和引用的附件，Actions 的 `refresh_contest` 通常留空。要保留某场比赛上次发布的内容，在该场 `contest.yml` 写入 `frozen: true`。详见[比赛更新与冻结](DEPLOY.md#比赛更新与冻结)。
