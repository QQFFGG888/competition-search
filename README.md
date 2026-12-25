# 高校竞赛报名表 · Competition Search

把学校发布的学科竞赛目录整理成一张可搜索的报名表。面向本科生和研究生，集中查看哪些竞赛正在报名、下一场何时开放、去哪里报名。

[打开网页版体验](https://qqffgg888.github.io/competition-search/) · [本机运行](#本机运行) · [服务器部署](#服务器部署) · [检索规则](#检索规则)

> 网页体验版可以查看示例、导入目录和提取名称。联网查询最新报名信息需要运行 FastAPI 服务并配置元宝搜索。

## 为什么做这个项目

学校用竞赛认定目录说明哪些赛事可用于综测、推免或创新创业学分认定。学生拿到的往往是一份上百行的表格，真正决定能否赶上报名的时间和入口，却散落在组委会官网、通知附件和公众号里。

| 学生想解决的问题 | 项目怎么做 |
| --- | --- |
| 学校认可哪些比赛？ | 从本校目录提取赛事名称，保留学校给出的选赛范围。具体加分和认定条件以校方文件为准。 |
| 只记得“三创赛”，怎么找全称？ | 支持简称、别名和关键词搜索。点击带 ↗ 的名称直达官网。 |
| 哪些还来得及报？ | 按北京时间判断状态。正在报名显示橙色，已截止显示灰色，未开始正常显示。可勾选「仅看正在报名」。 |
| 今年还没发通知，何时关注？ | 月历优先展示已公布月份。缺少本届时间时，参考前两年的报名月或通知月，取较早月份并标注「预计」。 |
| 查到的日期可信吗？ | 区分全国报名和校内选拔，保留查证来源。无法确认的字段显示「未获取」。 |

例如，某赛事前年 11 月、去年 12 月发布报名通知，今年还没有公告。月历会把它放在 **11 月** 并标注「预计」，方便提前准备。只有确认报名时间后，才会按实际日期判断是否正在报名。

## 如何使用

| 功能 | GitHub Pages 体验版 | FastAPI 服务版 |
| --- | --- | --- |
| 文件格式 | PDF、XLSX | PDF、XLSX、DOCX |
| 文件处理位置 | 当前浏览器 | 运行服务的电脑或服务器 |
| 联网查询 | 不提供 | 配置元宝密钥后可用 |
| 模型辅助识别与查证 | 不提供 | 配置智谱密钥后可用 |

1. 点击「导入竞赛目录」，选择不超过 20 MB 的文件，也可以直接粘贴竞赛名称，每行一项。
2. 服务版上传后先暂存。选择「快速」或「标准」，点击「开始检索」才会解析文件。未配置元宝时，点击「开始解析」仅整理名单。
3. 回到主表查看进度。服务版支持在原标签页刷新后恢复运行中的任务。点击「停止后续检索」后，已发出的请求会继续完成。
4. 搜索感兴趣的竞赛，在「字段配置」中按需显示举办单位、官方简介、参赛要求和查证来源。报名时请复核组委会最新通知及本校截止时间。

## 本机运行

准备 Python 3.12 和 Node.js 18 或更高版本。Node.js 用于执行检索规则，运行 FastAPI 版无需安装 npm 依赖。

```bash
git clone https://github.com/QQFFGG888/competition-search.git
cd competition-search
```

只体验名单解析可跳过密钥配置。需要联网时，将 `.env.example` 复制为 `.env`，用编辑器填写以下变量。已有配置时直接编辑，避免覆盖。

| 变量 | 用途 |
| --- | --- |
| `YUANBAO_KEY` | [元宝搜索 SearchPro](https://search.tencent.com/access) 的 API Key |
| `GLM_API_KEY` | 智谱 API Key，用于解析失败时的辅助识别及标准模式的原文核验 |
| `GLM_MODEL` | 默认使用 `glm-5.3-flashx` |

**Windows PowerShell** 在项目目录启动。首次运行会使用 uv 或 Python 启动器创建虚拟环境。

```powershell
powershell -NoProfile -File .\start.ps1
```

**Linux / macOS** 在项目目录运行以下命令。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 18721
```

打开 [本机报名表](http://127.0.0.1:18721/) 或 [健康检查](http://127.0.0.1:18721/api/health)。修改密钥后重启服务。`search` 和 `glm` 为 `true` 仅表示已加载配置。首次联调建议先用一项赛事验证实际返回结果。

## 检索规则

### 从目录提取名称

服务端优先用 pdfplumber、openpyxl 和 python-docx 读取表格与正文，识别名称列、去重并过滤部分说明条款。解析报错或结果为空时，若已配置智谱，才会将可恢复的文字或 PDF 页面图像提交给模型。每份最多处理六批文字或六页图像。加密、严重损坏或超长的文件建议先重新导出或拆分。

### 从公告核对报名时间

| 解析深度 | 查询范围 | 每项元宝调用上限 |
| --- | --- | ---: |
| 快速 | 当年报名通知，适合先筛查长名单 | 1 次 |
| 标准 | 当年全国报名、官网公告与附件线索、公众号、前两年通知 | 5 次 |

查询词由 [检索规则](search.mjs) 生成。例如，三创赛重点查参赛队报名，避免把高校备案时间当成学生报名时间。数学建模竞赛重点查参赛队注册和资格审查，排除校内选拔安排。

标准模式下，若缺少本届完整日期且存在可核查的候选段落，[搜索 Agent](backend/search_agent.py) 最多额外调用一次智谱。模型从检索片段中选择来源和连续原文，程序再核对引文、报名对象和起止日期。模型失败时保留规则结果。此步骤仅发送赛事名称和相关检索片段。

**结果边界**　检索以元宝返回的网页内容为依据，不能保证下载并读完所有附件。公众号链接供人工查证，账号认证情况需自行核实。往届信息只追溯前两年。校内报名可能早于全国截止时间。

### 额度与缓存

- 元宝全站每天 200 次，按北京时间自然日计数。发出请求前扣减，失败也计数。当天相同名称、相同模式的成功查询缓存 6 小时。
- 无缓存且额度充足时，200 次可完成 40 项标准检索或 200 项快速检索。剩余额度不足时停止后续检索，保留已有结果。
- 智谱单独计费，不受元宝额度约束。公开部署前请设置相应的费用与访问限制。

## 服务器部署

适用于 Ubuntu 24.04。将独立子域名解析到服务器，放通 TCP 80 和 443。后端仅监听本机 18721。上线前请确认域名及备案手续已满足所在地要求。

在项目根目录运行，替换示例域名和证书邮箱。脚本会安装依赖、配置 Nginx 和 systemd，接受 Let's Encrypt 服务条款并申请可自动续期的证书。

```bash
sudo bash deploy/deploy.sh contests.example.edu admin@example.edu
```

首次安装会优先读取项目目录中的 `.env`，没有该文件时提示隐藏输入两把密钥。再次部署沿用已有服务器配置和数据库。修改服务器密钥后执行 `sudo systemctl restart competition-search`。

```bash
sudo nginx -t
sudo systemctl is-active competition-search nginx
curl -fsS https://contests.example.edu/api/health
sudo certbot renew --dry-run
```

| 内容 | 本机 | Ubuntu 脚本部署 |
| --- | --- | --- |
| 服务配置 | `.env` | `/etc/competition-search/.env` |
| 上传原件 | `runtime/uploads/` | `/var/lib/competition-search/uploads/` |
| 任务、结果、缓存与额度 | `runtime/app.sqlite3` | `/var/lib/competition-search/app.sqlite3` |
| 网页目录 | `docs/` | `/opt/competition-search/docs/` |

仅公开网页目录。上传原件和任务没有自动删除策略，请勿上传含个人隐私的材料，勿分享含任务 ID 的链接。维护者应确定数据保留期限，避免提交密钥、数据库和上传文件。

当前使用单个 Uvicorn 进程与 SQLite。仓库中的旧版 Worker 无需同时启用。多个独立实例不会共享额度。

## 开发与测试

前端由 [页面](docs/index.html) 和 [任务交互](docs/app.mjs) 组成。[FastAPI](backend/main.py) 接收上传并创建任务，[文件解析](backend/parse.py)、[检索服务](backend/services.py) 和 [SQLite 存储](backend/store.py) 分别处理名称提取、外部调用与结果保存。

| 接口 | 用法 |
| --- | --- |
| `GET /api/health` | 查看配置状态、每日上限和剩余额度 |
| `POST /api/upload` | 用 multipart 表单字段 `file` 上传，返回暂存 `id` |
| `POST /api/start` | 提交 `id` 或 `names` 数组，指定 `mode` 为 `quick` 或 `standard` |
| `GET /api/jobs/{id}` | 查询任务状态、结果与提示。状态包括 `uploaded`、`running`、`done`、`error` |
| `POST /api/jobs/{id}/stop` | 停止后续检索 |
| `POST /api/search` | 查询单项，例如 `{"name":"中国研究生电子设计竞赛","mode":"quick"}`。该接口还支持 `standard` 和 `wechat` |

在已激活的虚拟环境中执行以下命令。自动化测试使用临时数据库和模拟接口，不消耗实际 API 额度。

```bash
python -m unittest discover -s tests -v
```

## 调整前的快速检索抽测

2026-12-26 使用 3 项公开赛事，逐项比较 2026 年度报名开始日和截止日。只比较日期，缺失或任一日期不符都记为未命中。此次 1 项命中，2 项缺失，准确率 33.3%。这组小样本不能代表全部赛事、标准模式、模型识别或元宝搜索本身的总体准确率。

| 赛事 | 对照报名区间 | 快速检索结果 |
| --- | --- | --- |
| [研电赛](https://cpipc.acge.org.cn/cw/contestNews/detail/6/2c9080179d4d9dbe019d671507b717f5) | 2026-04-03 至 2026-06-20 | 两项命中 |
| [三创赛](https://jwb.bnuzh.edu.cn/docs/2026-11/f65cf0253f3548fca473003959b6f3dd.pdf#page=2) | 2026-11-01 至 2027-01-20 | 未获取 |
| [全国大学生数学建模竞赛](https://www.mcm.edu.cn/upload_cn/node/779/D3txF20S95f4041e22b41b4a1f9e0e22ac8a1389.pdf#page=3) | 2026-05-01 至 2026-09-07 | 未获取 |
