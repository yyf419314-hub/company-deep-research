#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Company Deep Research - Retail Sentiment Sample Collector
Zero-dependency (Python 3.7+ standard library only) script for Stage 4.

Design principle:
  This script is a deterministic DATA COLLECTOR, not a sentiment judge.
  It fetches 20-80+ public retail posts from Eastmoney Guba (A/HK/US), provides
  transparent full-sample vs directional keyword pre-checks with a low-confidence
  guardrail, and leaves final sentiment interpretation strictly to the LLM after
  reading the top high-engagement posts.
"""

import argparse
import datetime
import json
import re
import sys
import urllib.request
from typing import Any, Dict, List


DEFAULT_TIMEOUT = 12
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://guba.eastmoney.com/",
}

# Pure directional sentiment words only (neutral/corporate-action words like 定增/配股/分红/红利 excluded)
BULL_WORDS = (
    "看多", "加仓", "抄底", "起飞", "主升", "突破", "涨停", "翻倍", "低估",
    "牛市", "反转", "大涨", "利好", "增持", "回购", "价值回归", "新高",
    "黄金坑", "买进", "补仓", "满仓干", "冲啊"
)
BEAR_WORDS = (
    "看空", "割肉", "清仓", "暴雷", "套牢", "被套", "崩盘", "崩了", "跌停",
    "腰斩", "高估", "见顶", "减持", "利空", "跑路", "快跑", "赶紧跑", "垃圾",
    "骗局", "大跌", "破位", "阴跌", "泡沫", "出货", "砸盘", "失眠", "绝望",
    "亏麻", "完蛋"
)


def parse_ticker(raw: str) -> Dict[str, str]:
    s = raw.strip().upper()
    if not s:
        raise ValueError("Empty ticker symbol")

    if re.match(r"^(0|1|105|106|107|116)\.[A-Z0-9]+$", s):
        prefix, code = s.split(".", 1)
        if prefix == "116":
            c5 = code.zfill(5)
            return {"market": "HK", "code": c5, "guba_code": "hk" + c5}
        if prefix in ("105", "106", "107"):
            return {"market": "US", "code": code, "guba_code": "us" + code}
        return {"market": "CN", "code": code, "guba_code": code}

    if s.endswith(".HK") or s.startswith("HK"):
        c5 = re.sub(r"\D", "", s).zfill(5)
        return {"market": "HK", "code": c5, "guba_code": "hk" + c5}

    if s.endswith((".SH", ".SS", ".SZ", ".BJ")):
        c6 = s.split(".")[0]
        return {"market": "CN", "code": c6, "guba_code": c6}

    if s.startswith(("SH", "SZ", "BJ")) and len(s) == 8 and s[2:].isdigit():
        c6 = s[2:]
        return {"market": "CN", "code": c6, "guba_code": c6}

    if s.isdigit():
        if len(s) == 6:
            return {"market": "CN", "code": s, "guba_code": s}
        if 1 <= len(s) <= 5:
            c5 = s.zfill(5)
            return {"market": "HK", "code": c5, "guba_code": "hk" + c5}

    us_clean = re.sub(r"^US\.", "", s)
    us_clean = re.sub(r"\.US$", "", us_clean)
    if re.match(r"^[A-Z][A-Z0-9\.\-]{0,9}$", us_clean):
        return {"market": "US", "code": us_clean, "guba_code": "us" + us_clean}

    raise ValueError("Unrecognized ticker format: " + raw)


def fetch_guba_page(guba_code: str, page: int = 1) -> Dict[str, Any]:
    if page <= 1:
        url = "https://guba.eastmoney.com/list,{},f.html".format(guba_code)
    else:
        url = "https://guba.eastmoney.com/list,{},f_{}.html".format(guba_code, page)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    m = re.search(r"var\s+article_list\s*=\s*(\{.*?\});", body, re.S)
    if not m:
        raise RuntimeError("未能从东方财富股吧页面解析帖子列表: {}".format(url))
    return json.loads(m.group(1))


def precheck_title(title: str) -> str:
    """Coarse keyword pre-check only; questions are routed to neutral to reduce false positives."""
    t = title.strip()
    if t.endswith(("?", "？", "吗", "呢")) or "？" in t or "?" in t:
        return "疑问/未定"
    bull_hit = any(w in t for w in BULL_WORDS)
    bear_hit = any(w in t for w in BEAR_WORDS)
    if bull_hit and not bear_hit:
        return "命中偏多词"
    if bear_hit and not bull_hit:
        return "命中偏空词"
    if bull_hit and bear_hit:
        return "多空词同现"
    return "未命中方向词"


def build_secondary_queries(code: str, name: str, market: str) -> List[Dict[str, str]]:
    kw = name if (name and name != code) else code
    queries = [
        {
            "platform": "雪球（专业分歧池）",
            "query": 'site:xueqiu.com "{}" 财报 OR 估值 OR 风险'.format(kw),
        },
        {
            "platform": "B 站（深度拆解视频）",
            "query": 'site:bilibili.com "{}" 财报 OR 深度分析 OR 估值'.format(kw),
        },
    ]
    if market == "CN":
        queries.insert(0, {
            "platform": "互动易 / 上证e互动（官方辟谣问答）",
            "query": '(site:irm.cninfo.com.cn OR site:sns.sseinfo.com) "{}"'.format(kw),
        })
        queries.append({
            "platform": "集思录 / 知乎（理性价值讨论）",
            "query": '(site:jisilu.cn OR site:zhihu.com) "{}" 估值 OR 风险'.format(kw),
        })
    elif market == "HK":
        queries.append({
            "platform": "集思录 / 知乎（港股红利与折价讨论）",
            "query": '(site:jisilu.cn OR site:zhihu.com) "{}" 港股 OR 估值'.format(kw),
        })
    else:
        queries.append({
            "platform": "Reddit / Seeking Alpha（海外散户与独立分析）",
            "query": '(site:reddit.com/r/ValueInvesting OR site:reddit.com/r/stocks OR site:seekingalpha.com) "{}"'.format(code),
        })
    return queries


def analyze_sentiment(ticker_raw: str, pages: int = 1, top_n: int = 20) -> Dict[str, Any]:
    meta = parse_ticker(ticker_raw)
    all_rows: List[Dict[str, Any]] = []
    bar_name = meta["code"]
    seen_ids = set()

    for p in range(1, max(1, min(pages, 3)) + 1):
        data = fetch_guba_page(meta["guba_code"], page=p)
        if p == 1 and data.get("bar_name"):
            bar_name = str(data.get("bar_name")).replace("吧", "")
        for row in data.get("re") or []:
            pid = row.get("post_id")
            if not pid or pid in seen_ids:
                continue
            if row.get("post_type", 0) != 0:
                continue
            title = str(row.get("post_title") or "").strip()
            if not title:
                continue
            seen_ids.add(pid)
            clicks = int(row.get("post_click_count") or 0)
            comments = int(row.get("post_comment_count") or 0)
            tag = precheck_title(title)
            all_rows.append({
                "post_id": pid,
                "title": title,
                "clicks": clicks,
                "comments": comments,
                "engagement_score": comments * 20 + clicks,
                "publish_time": str(row.get("post_publish_time") or ""),
                "last_reply_time": str(row.get("post_last_time") or ""),
                "keyword_precheck": tag,
                "url": "https://guba.eastmoney.com/news,{},{}.html".format(meta["guba_code"], pid),
            })

    total = len(all_rows)
    counts = {
        "命中偏多词": 0,
        "命中偏空词": 0,
        "多空词同现": 0,
        "疑问/未定": 0,
        "未命中方向词": 0,
    }
    for r in all_rows:
        counts[r["keyword_precheck"]] = counts.get(r["keyword_precheck"], 0) + 1

    bull_n = counts["命中偏多词"]
    bear_n = counts["命中偏空词"]
    neutral_n = counts["疑问/未定"] + counts["未命中方向词"]
    directional_n = bull_n + bear_n

    full_bull_pct = round(bull_n / float(total) * 100.0, 1) if total > 0 else 0.0
    full_bear_pct = round(bear_n / float(total) * 100.0, 1) if total > 0 else 0.0
    full_neutral_pct = round(neutral_n / float(total) * 100.0, 1) if total > 0 else 0.0

    dir_bull_pct = round(bull_n / float(directional_n) * 100.0, 1) if directional_n > 0 else None
    dir_bear_pct = round(bear_n / float(directional_n) * 100.0, 1) if directional_n > 0 else None

    if total < 15:
        confidence = "insufficient_sample"
        precheck_note = "有效样本不足 15 条（当前 {} 条），请加 --pages 2 并结合雪球/B站/互动平台样本再判读".format(total)
    elif full_neutral_pct > 70.0 or directional_n < 10:
        confidence = "low"
        precheck_note = (
            "关键词粗筛置信度低（中性/疑问占比 {}%，仅 {} 条命中明确方向词），"
            "严禁直接引用比例下结论，请模型通读下方 Top {} 热帖正文自行判读"
        ).format(full_neutral_pct, directional_n, min(top_n, total))
    else:
        confidence = "medium_precheck_only"
        precheck_note = (
            "仅作关键词粗筛参考（全样本看多 {}% / 看空 {}% / 中性及疑问 {}%；方向帖 n={} 内看多 {}%），"
            "最终情绪温度仍须由模型通读 Top {} 热帖排除反讽与跨标的闲聊后自行给出"
        ).format(full_bull_pct, full_bear_pct, full_neutral_pct, directional_n, dir_bull_pct, min(top_n, total))

    top_posts = sorted(all_rows, key=lambda x: x["engagement_score"], reverse=True)[:top_n]

    return {
        "fetched_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": "Eastmoney Guba (东方财富股吧公开页)",
        "market": meta["market"],
        "code": meta["code"],
        "name": bar_name,
        "sample_size": total,
        "keyword_precheck": {
            "confidence": confidence,
            "counts": counts,
            "full_sample_pct": {
                "bull_pct": full_bull_pct,
                "bear_pct": full_bear_pct,
                "neutral_or_question_pct": full_neutral_pct,
            },
            "directional_only_pct": {
                "directional_count": directional_n,
                "bull_pct": dir_bull_pct,
                "bear_pct": dir_bear_pct,
            },
            "precheck_note": precheck_note,
            "usage_rule": "脚本只负责采数与粗筛，严禁直接将粗筛标签当作报告情绪结论；请通读 top_posts 后由模型独立判读。",
        },
        "top_posts": top_posts,
        "secondary_search_queries": build_secondary_queries(meta["code"], bar_name, meta["market"]),
    }


def render_markdown(res: Dict[str, Any]) -> str:
    kp = res["keyword_precheck"]
    c = kp["counts"]
    fs = kp["full_sample_pct"]
    do = kp["directional_only_pct"]
    lines = [
        "### 阶段 4 散户舆情样本采集：{}（{} | {}）".format(res["name"], res["code"], res["market"]),
        "- **信源**：{} ｜ **取数时间**：{} ｜ **有效散户帖样本数**：**{} 条**".format(
            res["source"], res["fetched_at"], res["sample_size"]
        ),
        "- **全样本粗筛分布（n={}）**：命中偏多词 {} 条（{}%）/ 命中偏空词 {} 条（{}%）/ 多空词同现 {} 条 / 疑问及未命中 {} 条（{}%）".format(
            res["sample_size"],
            c["命中偏多词"], fs["bull_pct"],
            c["命中偏空词"], fs["bear_pct"],
            c["多空词同现"],
            c["疑问/未定"] + c["未命中方向词"], fs["neutral_or_question_pct"],
        ),
        "- **方向帖内比例（n={}）**：偏多 {}% / 偏空 {}% ｜ **置信度**：`{}`".format(
            do["directional_count"],
            do["bull_pct"] if do["bull_pct"] is not None else "N/A",
            do["bear_pct"] if do["bear_pct"] is not None else "N/A",
            kp["confidence"],
        ),
        "- **粗筛提示（非最终结论）**：{}".format(kp["precheck_note"]),
        "",
        "#### 高互动热帖 Top {}（请模型通读原帖后独立判读情绪温度）".format(len(res["top_posts"])),
        "| 发布时间 | 标题 | 阅读 | 评论 | 词表粗筛 | 链接 |",
        "| :--- | :--- | :---: | :---: | :---: | :--- |",
    ]
    for p in res["top_posts"]:
        title_clean = p["title"].replace("|", "/").replace("\n", " ")
        lines.append("| {} | {} | {} | {} | {} | [查看]({}) |".format(
            p["publish_time"][:16], title_clean, p["clicks"], p["comments"], p["keyword_precheck"], p["url"]
        ))

    lines.extend([
        "",
        "#### 建议继续执行的精准站内检索（补充专业分歧与官方问答）",
    ])
    for q in res["secondary_search_queries"]:
        lines.append("- **{}**：`{}`".format(q["platform"], q["query"]))
    return "\n".join(lines)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="Collect Eastmoney Guba public retail discussion samples (A/HK/US, zero-dependency)."
    )
    parser.add_argument("ticker", help="Stock ticker, e.g. 601398, 00700, AAPL")
    parser.add_argument("--pages", type=int, default=1, help="Pages to fetch (1-3, default: 1 ~60-80 posts)")
    parser.add_argument("--top", type=int, default=20, help="Top high-engagement posts to output (default: 20)")
    parser.add_argument("--format", choices=["json", "md"], default="json", help="Output format (default: json)")
    args = parser.parse_args()

    try:
        res = analyze_sentiment(args.ticker, pages=args.pages, top_n=args.top)
    except Exception as exc:
        err = {"error": str(exc), "ticker": args.ticker}
        sys.stderr.write(json.dumps(err, ensure_ascii=False) + "\n")
        return 1

    if args.format == "md":
        print(render_markdown(res))
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
