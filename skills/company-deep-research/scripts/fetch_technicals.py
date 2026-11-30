#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Company Deep Research - Quantitative Technicals Fetcher
Zero-dependency (Python 3.7+ standard library only) script for Stage 1.

Supports A-share, HK-share, and US-share tickers:
  - A-share: 600519, 000001, 300750, 600519.SH, 000001.SZ, 830799.BJ
  - HK-share: 00700, 9926, 00700.HK, HK00700
  - US-share: AAPL, NVDA, BABA, US.AAPL

Primary data source: Eastmoney (push2 / push2his) with required Referer header.
Fallback K-line source: Tencent (web.ifzq.gtimg.cn) forward-adjusted daily K-lines.
"""

import argparse
import datetime
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_TIMEOUT = 12
EM_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://quote.eastmoney.com/",
    "Accept": "application/json, text/plain, */*",
}
TX_HEADERS = {
    "User-Agent": EM_HEADERS["User-Agent"],
    "Referer": "https://gu.qq.com/",
}


def http_get_json(url: str, headers: Dict[str, str], timeout: int = DEFAULT_TIMEOUT) -> Any:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw)


def safe_float(val: Any) -> Optional[float]:
    if val is None or val == "" or val == "-":
        return None
    try:
        num = float(val)
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    except (TypeError, ValueError):
        return None


def round_opt(val: Optional[float], ndigits: int = 2) -> Optional[float]:
    if val is None:
        return None
    return round(val, ndigits)


def resolve_us_secid(symbol: str) -> Tuple[str, str, bool]:
    """Resolve US ticker to Eastmoney secid (105/106/107.<SYMBOL>) via suggest API.

    Returns (secid, code, resolved). When the suggest API cannot confirm the listing
    exchange, `resolved` is False and NASDAQ (105) is assumed as a last resort.
    """
    sym = symbol.upper()
    url = (
        "https://searchapi.eastmoney.com/api/suggest/get?"
        + urllib.parse.urlencode({"input": sym, "type": "14", "count": "15"})
    )
    try:
        data = http_get_json(url, EM_HEADERS)
        rows = (data.get("QuotationCodeTable") or {}).get("Data") or []
        us_prefixes = ("105.", "106.", "107.")
        for row in rows:
            code = str(row.get("Code") or "").upper()
            qid = str(row.get("QuoteID") or "")
            if code == sym and qid.startswith(us_prefixes):
                return qid, code, True
        for row in rows:
            qid = str(row.get("QuoteID") or "")
            if qid.startswith(us_prefixes):
                return qid, str(row.get("Code") or sym).upper(), True
    except Exception:
        pass
    # Fallback default to NASDAQ (105) if suggest API fails
    return "105." + sym, sym, False


def parse_ticker(raw: str) -> Dict[str, str]:
    """
    Parse user ticker into normalized metadata:
      secid, code, market (CN/HK/US), currency (CNY/HKD/USD), tx_code
    """
    s = raw.strip().upper()
    if not s:
        raise ValueError("Empty ticker symbol")

    # Explicit Eastmoney secid format like 1.600519, 116.00700, 105.AAPL
    if re.match(r"^(0|1|105|106|107|116)\.[A-Z0-9]+$", s):
        prefix, code = s.split(".", 1)
        if prefix == "116":
            code = code.zfill(5)
            return {
                "secid": "116." + code,
                "code": code,
                "market": "HK",
                "currency": "HKD",
                "tx_code": "hk" + code,
            }
        if prefix in ("105", "106", "107"):
            return {
                "secid": s,
                "code": code,
                "market": "US",
                "currency": "USD",
                "tx_code": "us" + code,
            }
        ex = "sh" if prefix == "1" else ("bj" if code.startswith(("4", "8", "92")) else "sz")
        return {
            "secid": s,
            "code": code,
            "market": "CN",
            "currency": "CNY",
            "tx_code": ex + code,
        }

    # Suffix formats: .HK / .SH / .SS / .SZ / .BJ / .US
    if s.endswith(".HK") or s.startswith("HK"):
        digits = re.sub(r"\D", "", s).zfill(5)
        return {
            "secid": "116." + digits,
            "code": digits,
            "market": "HK",
            "currency": "HKD",
            "tx_code": "hk" + digits,
        }

    if s.endswith((".SH", ".SS")):
        code = s.split(".")[0]
        return {
            "secid": "1." + code,
            "code": code,
            "market": "CN",
            "currency": "CNY",
            "tx_code": "sh" + code,
        }
    if s.endswith(".SZ"):
        code = s.split(".")[0]
        return {
            "secid": "0." + code,
            "code": code,
            "market": "CN",
            "currency": "CNY",
            "tx_code": "sz" + code,
        }
    if s.endswith(".BJ"):
        code = s.split(".")[0]
        return {
            "secid": "0." + code,
            "code": code,
            "market": "CN",
            "currency": "CNY",
            "tx_code": "bj" + code,
        }
    if s.startswith(("SH", "SZ", "BJ")) and len(s) == 8 and s[2:].isdigit():
        ex = s[:2].lower()
        code = s[2:]
        prefix = "1" if ex == "sh" else "0"
        return {
            "secid": prefix + "." + code,
            "code": code,
            "market": "CN",
            "currency": "CNY",
            "tx_code": ex + code,
        }

    # Pure digits: 6 digits -> A-share; 1-5 digits -> HK-share
    if s.isdigit():
        if len(s) == 6:
            if s.startswith(("6", "9")):
                prefix, ex = "1", "sh"
            elif s.startswith(("4", "8", "92")):
                prefix, ex = "0", "bj"
            else:
                prefix, ex = "0", "sz"
            return {
                "secid": prefix + "." + s,
                "code": s,
                "market": "CN",
                "currency": "CNY",
                "tx_code": ex + s,
            }
        if 1 <= len(s) <= 5:
            code = s.zfill(5)
            return {
                "secid": "116." + code,
                "code": code,
                "market": "HK",
                "currency": "HKD",
                "tx_code": "hk" + code,
            }

    # US ticker (letters, optional .US or US. prefix, or class like BRK.B / BRK-B)
    us_clean = re.sub(r"^US\.", "", s)
    us_clean = re.sub(r"\.US$", "", us_clean)
    if re.match(r"^[A-Z][A-Z0-9\.\-]{0,9}$", us_clean):
        secid, code, resolved = resolve_us_secid(us_clean)
        return {
            "secid": secid,
            "code": code,
            "market": "US",
            "currency": "USD",
            "tx_code": "us" + code,
            "us_exchange_resolved": resolved,
        }

    raise ValueError("Unrecognized ticker format: " + raw)


def fetch_em_quote(secid: str) -> Optional[Dict[str, Any]]:
    fields = (
        "f43,f44,f45,f46,f47,f48,f50,f57,f58,f60,"
        "f84,f85,f116,f117,f162,f164,f167,f168,f170,f171"
    )
    url = (
        "https://push2.eastmoney.com/api/qt/stock/get?"
        + urllib.parse.urlencode({"secid": secid, "fltt": "2", "invt": "2", "fields": fields})
    )
    data = http_get_json(url, EM_HEADERS)
    d = data.get("data")
    if not isinstance(d, dict):
        return None
    return {
        "name": d.get("f58"),
        "code": d.get("f57"),
        "price": safe_float(d.get("f43")),
        "high": safe_float(d.get("f44")),
        "low": safe_float(d.get("f45")),
        "open": safe_float(d.get("f46")),
        "prev_close": safe_float(d.get("f60")),
        "volume": safe_float(d.get("f47")),
        "amount": safe_float(d.get("f48")),
        "volume_ratio_live": safe_float(d.get("f50")),
        "total_shares": safe_float(d.get("f84")),
        "float_shares": safe_float(d.get("f85")),
        "market_cap": safe_float(d.get("f116")),
        "float_market_cap": safe_float(d.get("f117")),
        "pe_dynamic": safe_float(d.get("f162")),
        "pe_ttm": safe_float(d.get("f164")),
        "pb": safe_float(d.get("f167")),
        "turnover_pct": safe_float(d.get("f168")),
        "change_pct": safe_float(d.get("f170")),
        "amplitude_pct": safe_float(d.get("f171")),
    }


def fetch_em_klines(secid: str, limit: int) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    params = {
        "secid": secid,
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "klt": "101",
        "fqt": "1",
        "end": "20500101",
        "lmt": str(limit),
    }
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urllib.parse.urlencode(params)
    data = http_get_json(url, EM_HEADERS)
    d = data.get("data") or {}
    name = d.get("name")
    raw_lines = d.get("klines") or []
    bars: List[Dict[str, Any]] = []
    for line in raw_lines:
        parts = line.split(",")
        if len(parts) < 11:
            continue
        bars.append({
            "date": parts[0],
            "open": safe_float(parts[1]),
            "close": safe_float(parts[2]),
            "high": safe_float(parts[3]),
            "low": safe_float(parts[4]),
            "volume": safe_float(parts[5]),
            "amount": safe_float(parts[6]),
            "amplitude_pct": safe_float(parts[7]),
            "change_pct": safe_float(parts[8]),
            "change_amt": safe_float(parts[9]),
            "turnover_pct": safe_float(parts[10]),
        })
    return name, bars


def fetch_tx_klines(tx_code: str, limit: int) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    url = (
        "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?"
        + urllib.parse.urlencode({"param": "{},day,,,{},qfq".format(tx_code, limit)})
    )
    data = http_get_json(url, TX_HEADERS)
    root = (data.get("data") or {}).get(tx_code) or {}
    raw_lines = root.get("qfqday") or root.get("day") or []
    qt = root.get("qt") or {}
    name = None
    qt_row = qt.get(tx_code)
    if isinstance(qt_row, list) and len(qt_row) > 1:
        name = qt_row[1]
    bars: List[Dict[str, Any]] = []
    prev_close: Optional[float] = None
    for row in raw_lines:
        if not isinstance(row, list) or len(row) < 6:
            continue
        c = safe_float(row[2])
        chg_pct = None
        if prev_close and c is not None and prev_close != 0:
            chg_pct = (c - prev_close) / prev_close * 100.0
        bars.append({
            "date": str(row[0]),
            "open": safe_float(row[1]),
            "close": c,
            "high": safe_float(row[3]),
            "low": safe_float(row[4]),
            "volume": safe_float(row[5]),
            "amount": None,
            "amplitude_pct": None,
            "change_pct": round_opt(chg_pct, 2),
            "change_amt": round_opt(c - prev_close, 4) if (prev_close is not None and c is not None) else None,
            "turnover_pct": None,
        })
        prev_close = c
    return name, bars


def calc_sma(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    return sum(values[-period:]) / float(period)


def calc_ema_series(values: List[float], period: int) -> List[float]:
    if not values:
        return []
    alpha = 2.0 / (period + 1.0)
    out = [values[0]]
    for v in values[1:]:
        out.append(alpha * v + (1.0 - alpha) * out[-1])
    return out


def calc_macd(closes: List[float]) -> Dict[str, Any]:
    if len(closes) < 35:
        return {"dif": None, "dea": None, "bar": None, "status": "insufficient_data"}
    ema12 = calc_ema_series(closes, 12)
    ema26 = calc_ema_series(closes, 26)
    dif_series = [a - b for a, b in zip(ema12, ema26)]
    dea_series = calc_ema_series(dif_series, 9)
    bar_series = [(d - e) * 2.0 for d, e in zip(dif_series, dea_series)]

    dif, dea, bar = dif_series[-1], dea_series[-1], bar_series[-1]
    prev_dif, prev_dea, prev_bar = dif_series[-2], dea_series[-2], bar_series[-2]

    if prev_dif <= prev_dea and dif > dea:
        cross = "金叉（刚形成）"
    elif prev_dif >= prev_dea and dif < dea:
        cross = "死叉（刚形成）"
    elif dif > dea:
        cross = "多头区间（DIF > DEA）"
    else:
        cross = "空头区间（DIF < DEA）"

    bar_trend = "红柱放大" if (bar > 0 and bar > prev_bar) else (
        "红柱缩短" if bar > 0 else (
            "绿柱缩短（跌势收敛）" if bar > prev_bar else "绿柱放大"
        )
    )
    return {
        "dif": round(dif, 4),
        "dea": round(dea, 4),
        "bar": round(bar, 4),
        "status": cross,
        "bar_trend": bar_trend,
        "formula": "MACD(12,26,9), BAR = 2*(DIF-DEA)",
    }


def calc_rsi(closes: List[float], period: int) -> Optional[float]:
    """Wilder / Tongdaxin SMA-smoothed RSI matching mainstream CN/HK terminals."""
    if len(closes) <= period:
        return None
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    ups = [d if d > 0 else 0.0 for d in deltas]
    downs = [-d if d < 0 else 0.0 for d in deltas]

    avg_up = sum(ups[:period]) / float(period)
    avg_down = sum(downs[:period]) / float(period)
    for u, d in zip(ups[period:], downs[period:]):
        avg_up = (avg_up * (period - 1) + u) / float(period)
        avg_down = (avg_down * (period - 1) + d) / float(period)

    denom = avg_up + avg_down
    if denom == 0:
        return 50.0
    return round(100.0 * avg_up / denom, 2)


def classify_ma_alignment(price: float, ma5: Optional[float], ma10: Optional[float],
                          ma20: Optional[float], ma60: Optional[float]) -> str:
    if None in (ma5, ma10, ma20, ma60):
        return "数据不足"
    if ma5 > ma10 > ma20 > ma60:
        return "多头排列"
    if ma5 < ma10 < ma20 < ma60:
        return "空头排列"
    if price > ma20 and ma5 > ma20:
        return "站上MA20/缠绕偏多"
    if price < ma20 and ma5 < ma20:
        return "跌破MA20/缠绕偏弱"
    return "均线缠绕震荡"


def period_high_low(bars: List[Dict[str, Any]], window: int, ref_price: float) -> Dict[str, Any]:
    sub = bars[-window:] if len(bars) >= window else bars
    highs = [(b["high"], b["date"]) for b in sub if b.get("high") is not None]
    lows = [(b["low"], b["date"]) for b in sub if b.get("low") is not None]
    if not highs or not lows:
        return {}
    max_h, max_d = max(highs, key=lambda x: x[0])
    min_l, min_d = min(lows, key=lambda x: x[0])
    drawdown = (ref_price - max_h) / max_h * 100.0 if max_h else None
    rebound = (ref_price - min_l) / min_l * 100.0 if min_l else None
    return {
        "window_days": len(sub),
        "high": round_opt(max_h, 3),
        "high_date": max_d,
        "drawdown_from_high_pct": round_opt(drawdown, 2),
        "low": round_opt(min_l, 3),
        "low_date": min_d,
        "rebound_from_low_pct": round_opt(rebound, 2),
    }


def analyze(ticker_raw: str, days: int = 120, recent_n: int = 10) -> Dict[str, Any]:
    meta = parse_ticker(ticker_raw)
    warnings: List[str] = []

    if meta.get("us_exchange_resolved") is False:
        warnings.append(
            "未能从搜索接口确认美股交易所，已默认按纳斯达克(105)查询；"
            "若为纽交所标的可能取不到数据，可改用 106.<代码> 显式指定"
        )

    quote = None
    try:
        quote = fetch_em_quote(meta["secid"])
    except Exception as exc:
        warnings.append("东方财富实时快照获取失败: {}".format(exc))

    fetch_limit = max(days + 80, 200)
    kline_source = "eastmoney_qfq"
    kline_name = None
    bars: List[Dict[str, Any]] = []

    try:
        kline_name, bars = fetch_em_klines(meta["secid"], fetch_limit)
    except Exception as exc:
        warnings.append("东方财富前复权K线获取失败，降级至腾讯源: {}".format(exc))

    if not bars:
        kline_source = "tencent_qfq"
        try:
            kline_name, bars = fetch_tx_klines(meta["tx_code"], fetch_limit)
            if meta["market"] == "HK":
                warnings.append("当前使用腾讯备援源，港股盘中可能存在约15分钟延迟且不含成交额/换手率")
        except Exception as exc:
            raise RuntimeError("主源与备援源均无法获取K线数据: {}".format(exc))

    if not bars:
        raise RuntimeError("未获取到有效K线数据，请检查代码: {}".format(ticker_raw))

    closes = [b["close"] for b in bars if b.get("close") is not None]
    vols = [b["volume"] for b in bars if b.get("volume") is not None]
    last_bar = bars[-1]

    ref_price = (quote.get("price") if quote and quote.get("price") is not None else last_bar["close"])
    name = (quote.get("name") if quote and quote.get("name") else None) or kline_name or meta["code"]

    ma5 = calc_sma(closes, 5)
    ma10 = calc_sma(closes, 10)
    ma20 = calc_sma(closes, 20)
    ma60 = calc_sma(closes, 60)

    def bias(ma_val: Optional[float]) -> Optional[float]:
        if ma_val is None or ma_val == 0 or ref_price is None:
            return None
        return round((ref_price - ma_val) / ma_val * 100.0, 2)

    bias5 = bias(ma5)
    overheat_flag = False
    overheat_note = "正常区间"
    if bias5 is not None and bias5 >= 5.0:
        overheat_flag = True
        overheat_note = "短期显著偏离MA5（+{:.2f}% >= 5%），严禁追高".format(bias5)
    elif bias5 is not None and bias5 >= 3.0:
        overheat_flag = True
        overheat_note = "偏离MA5达 +{:.2f}%（3%-5%警示区），注意追高风险".format(bias5)

    macd = calc_macd(closes)
    rsi6 = calc_rsi(closes, 6)
    rsi12 = calc_rsi(closes, 12)
    rsi24 = calc_rsi(closes, 24)
    if rsi6 is not None and rsi6 > 70:
        overheat_flag = True
        overheat_note = (overheat_note + "；" if overheat_note != "正常区间" else "") + "RSI6={:.2f} > 70（短线超买）".format(rsi6)

    # Volume structure: last bar vs prior 5-day average & 20/60-day peak
    vol_ratio_5d = None
    if len(vols) >= 6:
        avg5_prev = sum(vols[-6:-1]) / 5.0
        if avg5_prev > 0:
            vol_ratio_5d = round(vols[-1] / avg5_prev, 2)
    peak_vol_20 = max(vols[-20:]) if len(vols) >= 1 else None
    peak_vol_60 = max(vols[-60:]) if len(vols) >= 1 else None
    vol_vs_20_peak = round(vols[-1] / peak_vol_20, 2) if (vols and peak_vol_20) else None
    vol_vs_60_peak = round(vols[-1] / peak_vol_60, 2) if (vols and peak_vol_60) else None

    view_bars = bars[-days:] if len(bars) > days else bars
    hl20 = period_high_low(view_bars, 20, ref_price)
    hl60 = period_high_low(view_bars, 60, ref_price)
    hl120 = period_high_low(view_bars, days, ref_price)

    result = {
        "fetched_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": {
            "quote": "eastmoney_live" if quote else "unavailable",
            "kline": kline_source,
            "kline_bars_used": len(bars),
            "last_bar_date": last_bar["date"],
        },
        "profile": {
            "ticker_input": ticker_raw,
            "secid": meta["secid"],
            "code": meta["code"],
            "name": name,
            "market": meta["market"],
            "currency": meta["currency"],
            "price": round_opt(ref_price, 3),
            "change_pct": round_opt(quote["change_pct"], 2) if (quote and quote.get("change_pct") is not None) else last_bar.get("change_pct"),
            "total_shares": quote.get("total_shares") if quote else None,
            "market_cap": quote.get("market_cap") if quote else None,
            "pe_ttm": round_opt(quote.get("pe_ttm"), 2) if quote else None,
            "pe_dynamic": round_opt(quote.get("pe_dynamic"), 2) if quote else None,
            "pb": round_opt(quote.get("pb"), 2) if quote else None,
            "high_120d": hl120.get("high"),
            "high_120d_date": hl120.get("high_date"),
            "drawdown_from_120d_high_pct": hl120.get("drawdown_from_high_pct"),
        },
        "moving_averages": {
            "ma5": round_opt(ma5, 3),
            "ma10": round_opt(ma10, 3),
            "ma20": round_opt(ma20, 3),
            "ma60": round_opt(ma60, 3),
            "bias_ma5_pct": bias5,
            "bias_ma10_pct": bias(ma10),
            "bias_ma20_pct": bias(ma20),
            "bias_ma60_pct": bias(ma60),
            "alignment": classify_ma_alignment(ref_price, ma5, ma10, ma20, ma60),
            "overheat_warning": overheat_flag,
            "overheat_note": overheat_note,
        },
        "momentum": {
            "macd": macd,
            "rsi6": rsi6,
            "rsi12": rsi12,
            "rsi24": rsi24,
        },
        "volume_structure": {
            "last_volume": last_bar.get("volume"),
            "last_amount": quote.get("amount") if (quote and quote.get("amount") is not None) else last_bar.get("amount"),
            "turnover_pct": quote.get("turnover_pct") if (quote and quote.get("turnover_pct") is not None) else last_bar.get("turnover_pct"),
            "volume_ratio_live": round_opt(quote.get("volume_ratio_live"), 2) if quote else None,
            "volume_ratio_vs_5d_avg": vol_ratio_5d,
            "volume_vs_20d_peak_ratio": vol_vs_20_peak,
            "volume_vs_60d_peak_ratio": vol_vs_60_peak,
        },
        "key_levels": {
            "d20": hl20,
            "d60": hl60,
            "d120": hl120,
        },
        "recent_bars": bars[-recent_n:],
        "warnings": warnings,
    }
    return result


def fmt_cap(val: Optional[float]) -> str:
    if val is None:
        return "N/A"
    if abs(val) >= 1e8:
        return "{:.2f}亿".format(val / 1e8)
    if abs(val) >= 1e4:
        return "{:.2f}万".format(val / 1e4)
    return "{:.2f}".format(val)


def fmt_num(val: Optional[float], suffix: str = "") -> str:
    if val is None:
        return "N/A"
    return "{}{}".format(val, suffix)


def render_markdown(res: Dict[str, Any]) -> str:
    p = res["profile"]
    ma = res["moving_averages"]
    mom = res["momentum"]
    macd = mom["macd"]
    vol = res["volume_structure"]
    kl = res["key_levels"]

    lines = [
        "### 阶段 1 量化技术面体检：{}（{} | {}）".format(p["name"], p["code"], p["market"]),
        "- **取数时间**：{} ｜ **最新K线日**：{} ｜ **信源**：quote={} / kline={}".format(
            res["fetched_at"], res["source"]["last_bar_date"], res["source"]["quote"], res["source"]["kline"]
        ),
        "- **基础档案**：现价 **{} {}**（{}）｜ 总市值 **{} {}** ｜ PE(TTM/动) **{} / {}** ｜ PB **{}** ｜ 近120日高点 **{}**（{}，当前回撤 **{}**）".format(
            fmt_num(p["price"]), p["currency"], fmt_num(p["change_pct"], "%"),
            fmt_cap(p["market_cap"]), p["currency"],
            fmt_num(p["pe_ttm"]), fmt_num(p["pe_dynamic"]), fmt_num(p["pb"]),
            fmt_num(p["high_120d"]), p.get("high_120d_date") or "-", fmt_num(p["drawdown_from_120d_high_pct"], "%")
        ),
        "",
        "#### 1. 均线排列与乖离率（{}）".format(ma["alignment"]),
        "| 均线 | MA5 | MA10 | MA20 | MA60 |",
        "| :--- | :---: | :---: | :---: | :---: |",
        "| 均线价 | {} | {} | {} | {} |".format(
            fmt_num(ma["ma5"]), fmt_num(ma["ma10"]), fmt_num(ma["ma20"]), fmt_num(ma["ma60"])
        ),
        "| 现价乖离率 | {} | {} | {} | {} |".format(
            fmt_num(ma["bias_ma5_pct"], "%"), fmt_num(ma["bias_ma10_pct"], "%"),
            fmt_num(ma["bias_ma20_pct"], "%"), fmt_num(ma["bias_ma60_pct"], "%")
        ),
        "- **追高/超买提示**：{}".format(ma["overheat_note"]),
        "",
        "#### 2. 动量与量能结构",
        "- **MACD(12,26,9)**：DIF={} / DEA={} / BAR={} → {}，{}".format(
            fmt_num(macd.get("dif")), fmt_num(macd.get("dea")), fmt_num(macd.get("bar")),
            macd.get("status"), macd.get("bar_trend")
        ),
        "- **RSI**：RSI6={} / RSI12={} / RSI24={}".format(
            fmt_num(mom["rsi6"]), fmt_num(mom["rsi12"]), fmt_num(mom["rsi24"])
        ),
        "- **量能**：最新成交额 {} {} ｜ 换手率 {} ｜ 实时量比 {} ｜ 5日量比 {} ｜ 相对20日/60日放量峰值 {} / {}".format(
            fmt_cap(vol["last_amount"]), p["currency"], fmt_num(vol["turnover_pct"], "%"),
            fmt_num(vol["volume_ratio_live"]), fmt_num(vol["volume_ratio_vs_5d_avg"]),
            fmt_num(vol["volume_vs_20d_peak_ratio"]), fmt_num(vol["volume_vs_60d_peak_ratio"])
        ),
        "",
        "#### 3. 阶段关键价位",
        "| 窗口 | 区间高点（日期） | 距高点回撤 | 区间低点（日期） | 距低点反弹 |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for label, key in (("近20日", "d20"), ("近60日", "d60"), ("近120日", "d120")):
        d = kl.get(key) or {}
        lines.append("| {} | {} ({}) | {} | {} ({}) | {} |".format(
            label,
            fmt_num(d.get("high")), d.get("high_date") or "-", fmt_num(d.get("drawdown_from_high_pct"), "%"),
            fmt_num(d.get("low")), d.get("low_date") or "-", fmt_num(d.get("rebound_from_low_pct"), "%"),
        ))

    lines.extend([
        "",
        "#### 4. 近 {} 日量价明细".format(len(res["recent_bars"])),
        "| 日期 | 开盘 | 收盘 | 最高 | 最低 | 涨跌幅 | 成交额 | 换手率 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for b in res["recent_bars"]:
        lines.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
            b["date"], fmt_num(b["open"]), fmt_num(b["close"]), fmt_num(b["high"]), fmt_num(b["low"]),
            fmt_num(b["change_pct"], "%"), fmt_cap(b["amount"]), fmt_num(b["turnover_pct"], "%")
        ))

    if res["warnings"]:
        lines.append("")
        lines.append("> **数据提醒**：" + "；".join(res["warnings"]))

    return "\n".join(lines)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="Fetch A/HK/US stock live quote and 120-day technical indicators (zero-dependency)."
    )
    parser.add_argument("ticker", help="Stock ticker, e.g. 600519, 00700, 00700.HK, AAPL")
    parser.add_argument("--days", type=int, default=120, help="Lookback trading days for high/low window (default: 120)")
    parser.add_argument("--recent", type=int, default=10, help="Number of recent daily bars to include (default: 10)")
    parser.add_argument("--format", choices=["json", "md"], default="json", help="Output format: json or md (default: json)")
    args = parser.parse_args()

    try:
        res = analyze(args.ticker, days=args.days, recent_n=args.recent)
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
