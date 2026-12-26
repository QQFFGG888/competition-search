"""检索规则（纯 Python 实现，与 search.mjs / docs/aliases.mjs 等价，免除 Node 依赖）。"""
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

KNOWN = [
    (r"电子商务.*创新.*创意.*创业", ["三创赛", "三创", "电商三创", "3chuang"], "www.3chuang.net"),
    (r"全国大学生数学建模竞赛", ["数模国赛", "高教社杯", "CUMCM", "国赛数模"], "www.mcm.edu.cn"),
    (r"研究生电子设计竞赛", ["研电赛", "研电", "研究生电赛"], "cpipc.acge.org.cn/cw/hp/6"),
    (r"研究生数学建模", ["华为杯", "研数模", "研究生数模"], "cpipc.acge.org.cn/cw/hp/4"),
    (r"挑战杯.*创业计划", ["小挑", "挑战杯创业赛"], None),
    (r"挑战杯.*课外学术", ["大挑", "挑战杯学术赛"], None),
    (r"中国国际大学生创新大赛", ["互联网+", "国创赛"], None),
    (r"美国大学生数学建模", ["美赛", "MCM", "ICM"], None),
    (r"大学生电子设计竞赛", ["电赛", "NUEDC"], None),
    (r"计算机设计大赛", ["计设", "4C"], None),
    (r"国际大学生程序设计", ["ICPC", "ACM"], None),
    (r"蓝桥杯", ["蓝桥", "蓝桥杯"], None),
]


def entry(name):
    for pattern, names, home in KNOWN:
        if re.search(pattern, name):
            return (pattern, names, home)
    return None


def normalized(s):
    s = unicodedata.normalize("NFKC", s).lower()
    return "".join(c for c in s if unicodedata.category(c)[0] in ("L", "N"))


def short(name):
    return name.split("——")[-1]


EXCLUDE = "exclude:baike.baidu.com|news.qq.com|sohu.com|163.com|weibo.com|zhihu.com"


def queries(name, mode, today):
    y = int(today[:4])
    q = short(name)

    def make(text, rng, cnt=30):
        # 年份 + 竞赛名称置于最前，全网检索，排除聚合/百科噪声域名。
        return {"Query": text, "Mode": 0, "Cnt": cnt, "Freshness": rng,
                "NeedContent": True, "Deeplinks": True, "Site": EXCLUDE}

    def rng(n):
        return f"{n}-01-01," + (today if n == y else f"{n}-12-31")

    all_time = f"{y - 2}-01-01,{today}"
    if mode == "wechat":
        return [make(f"{y} {q} 报名通知 公众号", all_time, 20)]
    first = make(f"{y} {q}", rng(y))
    if mode == "quick":
        return [first]
    return [first,
            make(f"{y} {q} 报名通知 参赛要求 附件", rng(y)),
            make(f"{y - 1} {q} 报名通知", rng(y - 1), 20)]


def pad(n):
    return str(n).zfill(2)


def stamp(y, m, d, h, mi):
    try:
        date = datetime(y, m, d, tzinfo=timezone.utc)
    except ValueError:
        return ""
    hn = int(h) if h else 0
    mn = int(mi) if mi else 0
    if hn > 24 or mn > 59 or (hn == 24 and mn):
        return ""
    if hn == 24:
        date += timedelta(days=1)
    return date.strftime("%Y-%m-%d") + (f" {pad(hn % 24)}:{pad(mn)}" if h else "")


DATE_RE = re.compile(r"(?:(20\d\d)[年./-])?(\d{1,2})[月./-](\d{1,2})日?(?:[（(]周.[）)])?(?:(\d{1,2})[:时](\d{1,2})?分?)?")
FUZZY_RE = re.compile(r"(?:(20\d\d)[年./-])?(\d{1,2})月(上旬|中旬|下旬|初|底|末)?")
WINDOW_RE = re.compile(r"(?:参赛队伍?|参赛团队|选手|学生|团队|网上|线上|统一|开放|开始|正式|校内|学校|院校|高校)?报名(?:注册|时间|日期|阶段|通道|起止|截止|入口|方式|安排|延期|延长)?")
SPLIT_RE = re.compile(r"[。；;]|作品提交|决赛时间|比赛时间|初赛时间|缴费时间|学校报名|校内报名|公示时间")


def _month_day(m, part):
    return {"上旬": 1, "初": 1, "中旬": 11, "下旬": 21, "底": 21, "末": 21}.get(part, 1)


def window_of(content, year):
    s = re.sub(r"[\s\u200b]", "", unicodedata.normalize("NFKC", content))
    windows = []
    for hit in WINDOW_RE.finditer(s):
        h = hit.group(0)
        if re.search(r"校内|学校|院校|高校", h) or re.search(
                r"校赛|校内|校级|学校|院校|高校|省赛|校选", s[max(0, hit.start() - 12):hit.start()]):
            continue
        piece = SPLIT_RE.split(s[hit.start():hit.start() + 85])[0]
        dates = list(DATE_RE.finditer(piece))
        quality = 3 if re.search(r"参赛队|参赛团队|选手|学生", h) else 1
        if dates:
            a = dates[0]
            b = dates[1] if len(dates) > 1 else None
            ay = int(a.group(1) or year)
            if not ay:
                continue
            first = stamp(ay, int(a.group(2)), int(a.group(3)), a.group(4), a.group(5))
            if not first:
                continue
            if b and re.search(r"至|到|[-—~]|截止|结束", piece[a.end():b.start()]):
                by = int(b.group(1) or (ay + (1 if int(b.group(2)) < int(a.group(2)) else 0)))
                end = stamp(by, int(b.group(2)), int(b.group(3)), b.group(4), b.group(5))
                if end >= first and by <= ay + 1:
                    windows.append({"start": first, "end": end, "quality": quality + 4})
            elif re.search(r"截止|截至|延长至|延期至|前完成", piece):
                windows.append({"end": first, "quality": quality})
            elif re.search(r"开启|开始|开通|启动|开放", piece):
                windows.append({"start": first, "quality": quality})
            continue
        # 模糊日期兜底：如「五月中旬」「4月初」，质量分低于精确日期
        f = FUZZY_RE.search(piece)
        if f and 1 <= int(f.group(2)) <= 12:
            fy = int(f.group(1) or year)
            day = _month_day(int(f.group(2)), f.group(3))
            d = stamp(fy, int(f.group(2)), day, "", "")
            if d:
                if re.search(r"截止|截至|前完成|结束", piece):
                    windows.append({"end": d, "quality": 1})
                elif re.search(r"开启|开始|开通|启动|开放|报名", piece):
                    windows.append({"start": d, "quality": 1})
    return sorted(windows, key=lambda w: -w["quality"])[0] if windows else {}


def safe(s):
    try:
        u = urlsplit(s)
        if u.scheme not in ("https", "http") or u.username or u.password:
            return None
        path = re.sub(r";jsessionid=[^/;]*", "", u.path, flags=re.I)
        query = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
                 if not re.match(r"^(token|sessionid|jsessionid|access_token|authkey)$", k, re.I)]
        res = urlunsplit((u.scheme, u.netloc, path, urlencode(query), u.fragment))
        if len(res) <= 1200:
            return res
    except (ValueError, TypeError):
        pass
    return None


def phrase(text, pattern):
    m = re.search(pattern, text)
    return m.group(1).strip() if m else ""


def summarize(name, pages, year):
    ent = entry(name) or (None, [], None)
    names, home = ent[1], ent[2]
    row = {"name": name, "aliases": list(names), "past": False, "months": {}, "sources": []}
    key = normalized(short(name))
    docs = []
    seen = set()
    for page in pages:
        if not page or not isinstance(page.get("title"), str):
            continue
        url = safe(page.get("url", ""))
        if not url or url in seen:
            continue
        title = page["title"]
        body = re.sub(r"<[^>]*>", " ", str(page.get("content") or ""))[:36000]
        relevant = normalized(title + " " + body[:2500])
        if key not in relevant and not any(n and len(n) >= 3 and normalized(n) in relevant for n in names):
            continue
        pub = re.search(r"(20\d\d)[年./-](\d{1,2})", str(page.get("date") or ""))
        if pub and not (year - 2 <= int(pub.group(1)) <= year):
            continue
        host = urlsplit(url).hostname or ""
        official = bool(home and host == home.split("/")[0])
        university = bool(re.search(r"\.(edu|gov|ac)\.cn$", host, re.I))
        wx = host == "mp.weixin.qq.com"
        campus = bool(re.search(r"校内选拔|校级选拔|校赛|本校|我校|校选|选拔赛|院内|院级|本院|校区|预报名|各学院|各院系|报名群|学校实际", title))
        national = bool(re.search(r"全国组委会|全国统一报名|参赛队报名注册|全国报名系统|全国竞赛组委会|报名通知|参赛通知|参赛邀请|启动报名", title + body))
        # 放宽：高校/政府/学会域名 + 报名相关词即可作为可核验来源
        evidence = official or (not campus and ((university and national) or bool(re.search(r"\.org\.cn$", host)) or bool(re.search(r"\.(edu|gov|ac)\.cn$", host, re.I))))
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", body))
        period = {}
        if evidence or page.get("selectedEvidence") is True:
            ymatch = re.search(r"20\d\d", title)
            py = int(pub.group(1)) if pub else (int(ymatch.group(0)) if ymatch else year)
            period = window_of(text, py)
        ymatch = re.search(r"20\d\d", title)
        y = int((period.get("start") or period.get("end") or "")[:4] or
                (pub.group(1) if pub else (ymatch.group(0) if ymatch else year)))
        if not (year - 2 <= y <= year):
            continue
        seen.add(url)
        docs.append({"url": url, "title": title, "text": text, "y": y, "pub": pub,
                     "period": period, "wx": wx, "evidence": evidence, "official": official,
                     "links": page.get("deeplinks") if isinstance(page.get("deeplinks"), list) else [],
                     "score": (period.get("quality", 0)) * 10 + (15 if official else (3 if evidence else 0))})
    docs.sort(key=lambda d: (-d["y"], -d["score"]))
    chosen = next((d for d in docs if d["period"].get("start") or d["period"].get("end")), None)
    if chosen is None:
        chosen = next((d for d in docs if d["evidence"]), None)
    if chosen is None and docs:
        chosen = docs[0]
    sources = set()
    if home:
        row["site"] = "https://" + home + "/"
    if not chosen:
        return row
    for d in docs:
        y, period, pub, url, title = d["y"], d["period"], d["pub"], d["url"], d["title"]
        if not row.get("wechat") and d["wx"]:
            row["wechat"] = url
        if row["months"].get(str(y), {}).get("kind") != "报名" and period.get("start"):
            row["months"][str(y)] = {"month": int(period["start"][5:7]), "kind": "报名", "url": url}
        elif (str(y) not in row["months"] and d["evidence"] and pub and y < year
              and int(pub.group(1)) == y and re.search(r"报名通知|报名启动|启动报名", title)
              and 1 <= int(pub.group(2)) <= 12):
            row["months"][str(y)] = {"month": int(pub.group(2)), "kind": "通知", "url": url}
    row["past"] = chosen["y"] < year and (not chosen["period"].get("end") or int(chosen["period"]["end"][:4]) < year)
    row["start"] = chosen["period"].get("start", "")
    row["end"] = chosen["period"].get("end", "")
    same = [d for d in docs if d["y"] == chosen["y"]]
    for d in same:
        if len(sources) < 8 and (d["evidence"] or d["wx"] or re.search(r"\.(edu|gov|ac)\.cn$", urlsplit(d["url"]).hostname or "", re.I)):
            sources.add(d["url"])
        for item in d["links"]:
            url = safe((item or {}).get("url", ""))
            if url and re.search(r"通知|章程|报名|附件|\.pdf|\.docx?", (item or {}).get("title", "") + urlsplit(url).path, re.I) and len(sources) < 8:
                sources.add(url)
        if d["url"] not in sources:
            continue
        t = d["text"]
        alias = phrase(t, r'简称[“"「: ]*([\u4e00-\u9fa5A-Za-z0-9+]{2,10})[”"」),，]')
        if alias and alias not in row["aliases"]:
            row["aliases"].append(alias)
        if not row.get("site"):
            link = safe(phrase(t, r"(?:赛事官网|大赛官网|竞赛官网|官方网站|报名网址|大赛网站|竞赛网站|官网)[(:为 ]{0,8}(https?://[a-zA-Z0-9./_-]+)"))
            if not link:
                m = re.search(r"https?://[a-zA-Z0-9./_-]+", t)
                cand = safe(m.group(0)) if m else None
                if cand and not re.search(r"\.(edu|gov|ac)\.cn$", urlsplit(cand).hostname or "", re.I):
                    link = cand
            if link:
                row["site"] = link
        if not row.get("host"):
            row["host"] = (phrase(t, r"主办(?:单位|方|机构) *[:：] *([^。；;:\n]{3,70}?)(?=承办|协办|指导|。|；|;|$)")
                           or phrase(t, r"由([^。；;:]{3,60}?)主办"))
        if not row.get("eligibility"):
            row["eligibility"] = phrase(t, r"(?:报名条件|参赛对象|参赛资格|参赛要求) *[:：] *([^。；;]{4,100})")
        if not row.get("intro"):
            row["intro"] = phrase(t, r"(?:竞赛简介|赛事简介|大赛简介) *[:：] *([^。；;]{5,110})")
    if row.get("host"):
        row["host"] = re.sub(r"\s*[(（][一二三四五六七八九十\d]+[)）]\s*$", "", row["host"]).strip()
    if not row.get("edition"):
        for d in docs:
            ed = phrase(d["title"], r"((?:第)[一二三四五六七八九十百零〇\d]+届)")
            if ed:
                row["edition"] = ed
                break
    if row.get("edition") or row.get("start") or row.get("end"):
        row["year"] = str(chosen["y"])
    if row.get("start") and row.get("end") and row["start"][:4] != row["end"][:4]:
        row["year"] += "–" + row["end"][:4]
    row["sources"] = sorted(sources)
    return row


def dispatch(req):
    if req.get("pages"):
        return summarize(req["name"], req["pages"], int(str(req["day"])[:4]))
    return queries(req["name"], req["mode"], req["day"])
