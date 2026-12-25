# 高校竞赛报名表

## 本机运行

使用 Python 3.12 和 Node.js 18 或以上版本。Node.js 仅执行现有的检索规则，不需要 npm install。Windows 在项目目录运行 `powershell -NoProfile -File .\start.ps1`，然后访问 http://127.0.0.1:18721/ 。首次启动会用 uv 或 Python 启动器准备虚拟环境。需要配置时，复制 .env.example 为 .env 并填入密钥。修改配置后重启。直接双击 HTML 不会启动后端。

点击「导入竞赛目录」选择文件，上传后只暂存，不自动解析。也可粘贴名称，每行一项。选择解析深度并点「开始检索」后，弹窗关闭，服务端先解析，再按名单顺序检索。主表显示进度和已完成的结果。原标签页刷新可恢复执行中的任务。「停止后续检索」会等待已发出的请求完成，剩余赛事标为待检索。

支持 PDF、XLSX、DOCX，最大 20 MB。优先使用 pdfplumber、openpyxl 和 python-docx。文件解析阶段正常提取出名称时不调用模型。出错或结果为空时才调用 GLM-5.3-FlashX，提交可恢复的文字或 PDF 页面图像。每份最多处理六个文字批次或六页图片。无法恢复的损坏、加密文件请重新导出。模型结果需对照原文检查。上传文件和解析结果会保存，请勿上传隐私材料。

## 搜索 Agent

快速模式只用元宝和规则。标准模式查询当年全国报名、官网公告与附件线索、公众号以及前两年通知。若缺少本届完整日期且元宝正文含可复核的候选段落，最多额外调用一次智谱，系统提示词在 backend/search_agent.py。只发送赛事名称和检索所得相关片段，不向检索模型发送上传原件。此调用与文件识别分开计费，不扣元宝次数。

模型只选来源编号和连续原文。代码复核原文是否存在、有无校内限制，再从同一段提取起止日期。不会仅凭附件标题或摘要填入时间。模型无响应时保留原规则结果。

## 额度和数据

- 元宝按北京时间自然日计数。全站 200 次，标准检索近三年公告和公众号，每项最多 5 次。快速检索只查今年报名通知，每项最多 1 次。每次请求发出前扣减，失败也计数。相同名称和模式的成功查询缓存 6 小时，不跨自然日。额度不足时保留现有结果并停止。
- 复用 search.mjs 生成查询并处理元宝返回的网页内容及附件链接。没有单独下载所有附件。排除疑似校内安排，不能确认的时间显示未获取。公众号链接仅供核查，不能据此断言账号已认证。预计报名月不表示已开放。提交报名请复核最新官方原文。
- 本机 runtime/uploads 保存原件，runtime/app.sqlite3 保存任务、结果、额度和缓存。原件和任务没有自动删除策略。仅 docs 目录作为静态站点。任务链接含随机 ID，不要分享。不要将 .env、runtime 或整个工作目录公开。
- 本部署只运行一个 Uvicorn 进程和一个 SQLite 库。不要并行启用旧 Worker 或多台服务器，否则各自的额度独立。每日限额仅约束元宝。开放给校外人员前，应结合智谱控制台设置费用与访问限制，并确定上传文件的保留期限。

## Ubuntu 24.04 部署

使用独立主机或不冲突的域名。将 DNS 指向服务器，确保 HTTP 80、HTTPS 443 可从公网访问，端口 18721 仅本机使用。解压后进入 competition-search 目录。使用下面命令时替换域名和邮箱。脚本会安装系统依赖、配置站点、接受 Let's Encrypt 服务条款，申请证书并开启续期。首次部署若不存在 .env，脚本将隐藏输入两把密钥。留空会关闭对应服务。

```bash
sudo bash deploy/deploy.sh contests.example.edu admin@example.edu
```

配置保存在 /etc/competition-search/.env，原件与数据库在 /var/lib/competition-search/。服务安装到 /opt/competition-search。重复部署会保留服务配置和数据库。更换密钥后执行 `sudo systemctl restart competition-search`。用 `sudo nginx -t`、`sudo systemctl status competition-search` 和 `sudo certbot renew --dry-run` 检查部署。

## 接口与测试

- GET /api/health 查看服务配置状态与当天剩余额度。响应不含密钥。
- POST /api/upload 仅提交表单字段 file，返回暂存 id。POST /api/start 提交 JSON，包含 id、mode（standard 或 quick）和可选的 names 数组。只粘贴名称可不传 id。GET /api/jobs/{id} 查询 uploaded、running、done 或 error，POST /api/jobs/{id}/stop 请求停止。
- POST /api/search 接收 JSON，例如 {"name":"中国研究生电子设计竞赛","mode":"quick"}。mode 可选 standard、quick、wechat。
- 在虚拟环境执行 `python -m unittest discover -s tests -v`。测试使用临时数据库和模拟模型与搜索接口，不消耗真实额度。

## 调整前的快速检索抽测

2026-12-26 使用 3 项公开赛事，逐项比较 2026 年度报名开始日和截止日。只比较日期，缺失或任一日期不符都记为未命中。此次 1 项命中，2 项缺失，准确率 33.3%。这组小样本不能代表全部赛事、标准模式、模型识别或元宝搜索本身的总体准确率。

| 赛事 | 对照报名区间 | 快速检索结果 |
| --- | --- | --- |
| [研电赛](https://cpipc.acge.org.cn/cw/contestNews/detail/6/2c9080179d4d9dbe019d671507b717f5) | 2026-04-03 至 2026-06-20 | 两项命中 |
| [三创赛](https://jwb.bnuzh.edu.cn/docs/2026-11/f65cf0253f3548fca473003959b6f3dd.pdf#page=2) | 2026-11-01 至 2027-01-20 | 未获取 |
| [全国大学生数学建模竞赛](https://www.mcm.edu.cn/upload_cn/node/779/D3txF20S95f4041e22b41b4a1f9e0e22ac8a1389.pdf#page=3) | 2026-05-01 至 2026-09-07 | 未获取 |
