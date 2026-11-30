#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Company Deep Research - Primary Filings Fetcher & Downloader
Zero-dependency (Python 3.7+ standard library only) script for Stage 1.

Routes tickers automatically to official primary disclosure sources:
  - A-share  -> CNINFO (巨潮资讯, static.cninfo.com.cn PDFs)
  - HK-share -> HKEXnews (港交所披露易, www1.hkexnews.hk PDFs)
  - US-share -> SEC EDGAR (data.sec.gov / Archives/edgar/data)
"""

import argparse
import datetime
import html
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_TIMEOUT = 15
WEB_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
SEC_UA = "CompanyDeepResearch/1.0 (contact: local-research-tool@example.com)"


def http_request(
    url: str,
    headers: Dict[str, str],
    data: Optional[bytes] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> bytes:
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_json(
    url: str,
    headers: Dict[str, str],
    data: Optional[bytes] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Any:
    raw = http_request(url, headers=headers, data=data, timeout=timeout)
    return json.loads(raw.decode("utf-8", errors="replace"))


def parse_ticker(raw: str) -> Dict[str, str]:
    s = raw.strip().upper()
    if not s:
        raise ValueError("Empty ticker symbol")

    # Explicit Eastmoney secid format
    if re.match(r"^(0|1|105|106|107|116)\.[A-Z0-9]+$", s):
        prefix, code = s.split(".", 1)
        if prefix == "116":
            return {"market": "HK", "code": code.zfill(5)}
        if prefix in ("105", "106", "107"):
            return {"market": "US", "code": code}
        return {"market": "CN", "code": code}

    if s.endswith(".HK") or s.startswith("HK"):
        digits = re.sub(r"\D", "", s).zfill(5)
        return {"market": "HK", "code": digits}

    if s.endswith((".SH", ".SS", ".SZ", ".BJ")):
        return {"market": "CN", "code": s.split(".")[0]}

    if s.startswith(("SH", "SZ", "BJ")) and len(s) == 8 and s[2:].isdigit():
        return {"market": "CN", "code": s[2:]}

    if s.isdigit():
        if len(s) == 6:
            return {"market": "CN", "code": s}
        if 1 <= len(s) <= 5:
            return {"market": "HK", "code": s.zfill(5)}

    us_clean = re.sub(r"^US\.", "", s)
    us_clean = re.sub(r"\.US$", "", us_clean)
    if re.match(r"^[A-Z][A-Z0-9\.\-]{0,9}$", us_clean):
        return {"market": "US", "code": us_clean}

    raise ValueError("Unrecognized ticker format: " + raw)


def clean_html_tags(text: str) -> str:
    unescaped = html.unescape(text or "")
    no_tags = re.sub(r"<[^>]+>", "", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", name).strip(" ._")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" ._")
    return cleaned or "filing"


# ---------------------------------------------------------------------------
# 1. A-share: CNINFO (巨潮资讯)
# ---------------------------------------------------------------------------
def cninfo_lookup_org(code: str) -> Tuple[str, str, str]:
    headers = {
        "User-Agent": WEB_UA,
        "Referer": "https://www.cninfo.com.cn/",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    }
    payload = urllib.parse.urlencode({"keyWord": code, "maxNum": "10"}).encode("utf-8")
    rows = http_json(
        "https://www.cninfo.com.cn/new/information/topSearch/query",
        headers=headers,
        data=payload,
    )
    if isinstance(rows, list):
        for r in rows:
            if str(r.get("code") or "") == code:
                return str(r.get("orgId") or ""), str(r.get("zwjc") or code), str(r.get("category") or "")
        if rows:
            r = rows[0]
            return str(r.get("orgId") or ""), str(r.get("zwjc") or code), str(r.get("category") or "")
    raise RuntimeError("巨潮资讯未找到 A 股代码: {}".format(code))


def fetch_cninfo(code: str, scope: str, limit: int) -> Dict[str, Any]:
    org_id, name, _ = cninfo_lookup_org(code)
    if code.startswith(("6", "9")):
        column = "sse"
    elif code.startswith(("4", "8", "92")):
        column = "bj"
    else:
        column = "szse"

    category = (
        "category_ndbg_szsh;category_bndbg_szsh;category_yjdbg_szsh;category_sjdbg_szsh"
        if scope == "periodic"
        else ""
    )
    end_dt = datetime.date.today()
    start_dt = end_dt - datetime.timedelta(days=730)

    params = {
        "pageNum": "1",
        "pageSize": str(max(limit * 2, 20)),
        "column": column,
        "tabName": "fulltext",
        "plate": "",
        "stock": "{},{}".format(code, org_id),
        "searchkey": "",
        "secid": "",
        "category": category,
        "trade": "",
        "seDate": "{}~{}".format(start_dt.strftime("%Y-%m-%d"), end_dt.strftime("%Y-%m-%d")),
        "sortName": "",
        "sortType": "",
        "isHLtitle": "true",
    }
    headers = {
        "User-Agent": WEB_UA,
        "Referer": "https://www.cninfo.com.cn/",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    }
    data = http_json(
        "https://www.cninfo.com.cn/new/hisAnnouncement/query",
        headers=headers,
        data=urllib.parse.urlencode(params).encode("utf-8"),
    )
    items = data.get("announcements") or []
    filings: List[Dict[str, Any]] = []
    for it in items:
        title = clean_html_tags(str(it.get("announcementTitle") or ""))
        # Skip summary-only or English duplicates in periodic mode if full report exists
        if scope == "periodic" and ("摘要" in title or "英文" in title):
            continue
        ts_ms = it.get("announcementTime")
        dt_str = ""
        if ts_ms:
            dt_str = datetime.datetime.fromtimestamp(ts_ms / 1000.0).strftime("%Y-%m-%d")
        adj = str(it.get("adjunctUrl") or "").lstrip("/")
        url = "https://static.cninfo.com.cn/" + adj if adj else ""
        ext = pathlib.Path(adj).suffix.lower() or ".pdf"
        filings.append({
            "date": dt_str,
            "type": "定期报告" if scope == "periodic" else "公告",
            "title": title,
            "url": url,
            "ext": ext,
        })
        if len(filings) >= limit:
            break

    return {
        "source": "CNINFO (巨潮资讯)",
        "market": "CN",
        "code": code,
        "name": name,
        "filings": filings,
    }


# ---------------------------------------------------------------------------
# 2. HK-share: HKEXnews (港交所披露易)
# ---------------------------------------------------------------------------
def hkex_lookup_stock_id(code: str) -> Tuple[str, str]:
    headers = {
        "User-Agent": WEB_UA,
        "Referer": "https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh",
    }
    url = (
        "https://www1.hkexnews.hk/search/prefix.do?&callback=callback&lang=ZH&type=A&"
        + urllib.parse.urlencode({"name": code, "market": "SEHK"})
    )
    raw = http_request(url, headers=headers).decode("utf-8", errors="replace").strip()
    m = re.search(r"callback\((.*)\)\s*;?$", raw, re.S)
    if not m:
        raise RuntimeError("港交所股票代码解析失败: {}".format(code))
    obj = json.loads(m.group(1))
    infos = obj.get("stockInfo") or []
    for info in infos:
        if str(info.get("code") or "").zfill(5) == code:
            return str(info.get("stockId")), str(info.get("name") or code)
    if infos:
        return str(infos[0].get("stockId")), str(infos[0].get("name") or code)
    raise RuntimeError("港交所披露易未找到港股代码: {}".format(code))


def fetch_hkex(code: str, scope: str, limit: int) -> Dict[str, Any]:
    stock_id, name = hkex_lookup_stock_id(code)
    end_dt = datetime.date.today()
    start_dt = end_dt - datetime.timedelta(days=540)

    headers = {
        "User-Agent": WEB_UA,
        "Referer": "https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh",
    }

    def _query_hkex(t1code: str, row_range: str) -> List[Dict[str, Any]]:
        params = {
            "sortDir": "0",
            "sortByOptions": "DateTime",
            "category": "0",
            "market": "SEHK",
            "stockId": stock_id,
            "documentType": "-1",
            "fromDate": start_dt.strftime("%Y%m%d"),
            "toDate": end_dt.strftime("%Y%m%d"),
            "title": "",
            "searchType": "0",
            "t1code": t1code,
            "t2Gcode": "-2",
            "t2code": "-2",
            "rowRange": row_range,
            "lang": "Z",
        }
        url = "https://www1.hkexnews.hk/search/titleSearchServlet.do?" + urllib.parse.urlencode(params)
        data = http_json(url, headers=headers)
        res_str = data.get("result")
        return json.loads(res_str) if isinstance(res_str, str) and res_str else (res_str or [])

    if scope == "periodic":
        # Merge dedicated Financial Statements (t1code=40000) + recent announcements (t1code=-2)
        # so high-frequency buyback issuers (e.g. 00700) never crowd out Annual/Interim Reports.
        seen_links = set()
        rows: List[Dict[str, Any]] = []
        for batch in (_query_hkex("40000", "30"), _query_hkex("-2", "120")):
            for r in batch:
                lk = str(r.get("FILE_LINK") or "")
                if lk and lk not in seen_links:
                    seen_links.add(lk)
                    rows.append(r)
    else:
        rows = _query_hkex("-2", "80")

    periodic_keywords = (
        "年報", "中期報告", "季度報告", "全年業績", "中期業績", "季度業績",
        "年度業績", "業績公告", "財務報表", "Annual Report", "Interim Report", "Results"
    )
    exclude_keywords = ("翌日披露", "月報表", "代表委任", "股東週年大會通告", "環境、社會及管治")

    filings: List[Dict[str, Any]] = []
    for row in rows:
        title = clean_html_tags(str(row.get("TITLE") or ""))
        long_text = clean_html_tags(str(row.get("LONG_TEXT") or ""))
        combined = title + " " + long_text
        if scope == "periodic":
            if any(ex in combined for ex in exclude_keywords):
                continue
            if not any(kw in combined for kw in periodic_keywords):
                continue

        raw_dt = str(row.get("DATE_TIME") or "")
        m_dt = re.match(r"(\d{2})/(\d{2})/(\d{4})", raw_dt)
        dt_str = "{}-{}-{}".format(m_dt.group(3), m_dt.group(2), m_dt.group(1)) if m_dt else raw_dt

        link = str(row.get("FILE_LINK") or "")
        full_url = ("https://www1.hkexnews.hk" + link) if link.startswith("/") else link
        ext = pathlib.Path(link).suffix.lower() or ".pdf"
        filings.append({
            "date": dt_str,
            "type": long_text or "港交所公告",
            "title": title,
            "url": full_url,
            "ext": ext,
        })

    filings.sort(key=lambda x: x["date"], reverse=True)
    filings = filings[:limit]

    return {
        "source": "HKEXnews (港交所披露易)",
        "market": "HK",
        "code": code,
        "name": name,
        "filings": filings,
    }


# ---------------------------------------------------------------------------
# 3. US-share: SEC EDGAR
# ---------------------------------------------------------------------------
def sec_lookup_cik(code: str) -> Tuple[str, str]:
    headers = {"User-Agent": SEC_UA, "Accept": "application/json"}
    data = http_json("https://www.sec.gov/files/company_tickers.json", headers=headers)
    sym = code.upper()
    sym_dash = sym.replace(".", "-")
    for _, row in data.items():
        tk = str(row.get("ticker") or "").upper()
        if tk == sym or tk == sym_dash:
            cik10 = str(int(row["cik_str"])).zfill(10)
            return cik10, str(row.get("title") or sym)
    raise RuntimeError("SEC EDGAR 未找到美股代码: {}".format(code))


def fetch_sec(code: str, scope: str, limit: int) -> Dict[str, Any]:
    cik10, name = sec_lookup_cik(code)
    headers = {"User-Agent": SEC_UA, "Accept": "application/json"}
    url = "https://data.sec.gov/submissions/CIK{}.json".format(cik10)
    data = http_json(url, headers=headers)
    recent = (data.get("filings") or {}).get("recent") or {}

    forms = recent.get("form") or []
    dates = recent.get("filingDate") or []
    report_dates = recent.get("reportDate") or []
    acc_nums = recent.get("accessionNumber") or []
    prim_docs = recent.get("primaryDocument") or []
    descs = recent.get("primaryDocDescription") or []

    periodic_forms = {"10-K", "10-Q", "20-F", "6-K", "10-K/A", "10-Q/A", "20-F/A"}
    cik_int = str(int(cik10))
    filings: List[Dict[str, Any]] = []
    eight_k_kept = 0

    for i in range(len(forms)):
        form = str(forms[i] or "")
        if scope == "periodic":
            if form == "8-K":
                if eight_k_kept >= 2:
                    continue
                eight_k_kept += 1
            elif form not in periodic_forms:
                continue

        acc_clean = str(acc_nums[i] or "").replace("-", "")
        doc = str(prim_docs[i] or "")
        filing_url = (
            "https://www.sec.gov/Archives/edgar/data/{}/{}/{}".format(cik_int, acc_clean, doc)
            if (acc_clean and doc)
            else ""
        )
        rep_d = str(report_dates[i] or "")
        desc = str(descs[i] or "").strip()
        if desc and desc.upper() != form.upper():
            title = "{} ({})".format(form, desc)
        elif rep_d:
            title = "{} (period {})".format(form, rep_d)
        else:
            title = form
        ext = pathlib.Path(doc).suffix.lower() or ".htm"
        filings.append({
            "date": str(dates[i] or ""),
            "type": form,
            "title": title,
            "url": filing_url,
            "ext": ext,
        })
        if len(filings) >= limit:
            break

    return {
        "source": "SEC EDGAR",
        "market": "US",
        "code": code,
        "name": name,
        "cik": cik10,
        "filings": filings,
    }


def download_filings(
    res: Dict[str, Any],
    download_dir: str,
    count: int,
) -> List[Dict[str, Any]]:
    out_dir = pathlib.Path(download_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    market = res["market"]
    if market == "US":
        headers = {"User-Agent": SEC_UA}
    elif market == "HK":
        headers = {"User-Agent": WEB_UA, "Referer": "https://www1.hkexnews.hk/"}
    else:
        headers = {"User-Agent": WEB_UA, "Referer": "https://www.cninfo.com.cn/"}

    downloaded: List[Dict[str, Any]] = []
    for item in res["filings"][:count]:
        url = item.get("url")
        if not url:
            continue
        ext = item.get("ext") or ".pdf"
        fname = "{}_{}{}".format(
            item.get("date") or "unknown",
            sanitize_filename(item.get("title") or "filing"),
            ext,
        )
        target = out_dir / fname
        try:
            content = http_request(url, headers=headers, timeout=30)
            target.write_bytes(content)
            downloaded.append({
                "date": item.get("date"),
                "title": item.get("title"),
                "local_path": str(target),
                "size_bytes": len(content),
                "url": url,
            })
        except Exception as exc:
            downloaded.append({
                "date": item.get("date"),
                "title": item.get("title"),
                "local_path": None,
                "error": str(exc),
                "url": url,
            })
    return downloaded


def render_markdown(res: Dict[str, Any]) -> str:
    lines = [
        "### 一手官方财报与公告清单：{}（{} | {}）".format(res["name"], res["code"], res["market"]),
        "- **官方披露源**：{} ｜ **查询时间**：{} ｜ **返回条数**：{}".format(
            res["source"], res["fetched_at"], len(res["filings"])
        ),
        "",
        "| 日期 | 类型 | 标题 | 官方原文直链 |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for f in res["filings"]:
        lines.append("| {} | {} | {} | [查看原文]({}) |".format(
            f["date"],
            str(f["type"]).replace("|", "/"),
            str(f["title"]).replace("|", "/"),
            f["url"],
        ))

    if res.get("downloaded"):
        lines.extend([
            "",
            "#### 已下载归档的原始文件",
        ])
        for d in res["downloaded"]:
            if d.get("local_path"):
                lines.append("- `{}` ({} bytes)".format(d["local_path"], d["size_bytes"]))
            else:
                lines.append("- 下载失败：{}（{}）".format(d["title"], d.get("error")))
    return "\n".join(lines)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="Fetch and optionally download official primary filings (CNINFO / HKEXnews / SEC EDGAR)."
    )
    parser.add_argument("ticker", help="Stock ticker, e.g. 600519, 00700, AAPL")
    parser.add_argument("--scope", choices=["periodic", "all"], default="periodic",
                        help="periodic (annual/interim/quarterly reports) or all (default: periodic)")
    parser.add_argument("--limit", type=int, default=10, help="Max filings to list (default: 10)")
    parser.add_argument("--download", default=None, help="Optional directory to download top N filings")
    parser.add_argument("--download-count", type=int, default=3, help="Number of filings to download (default: 3)")
    parser.add_argument("--format", choices=["json", "md"], default="json", help="Output format (default: json)")
    args = parser.parse_args()

    try:
        meta = parse_ticker(args.ticker)
        if meta["market"] == "CN":
            res = fetch_cninfo(meta["code"], args.scope, args.limit)
        elif meta["market"] == "HK":
            res = fetch_hkex(meta["code"], args.scope, args.limit)
        else:
            res = fetch_sec(meta["code"], args.scope, args.limit)

        res["fetched_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if args.download:
            res["downloaded"] = download_filings(res, args.download, args.download_count)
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
