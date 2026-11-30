#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Company Deep Research - SOTP Four-Scenario & Street Consensus SVG Chart Generator
Zero-dependency (Python 3.7+ standard library only) script for Stage 5 / Stage 7.

Generates a clean, print-friendly horizontal bar chart comparing:
  - Bear / Conservative / Base / Bull SOTP target prices
  - Optional Sell-Side / Investment Bank consensus target price (and low-high range)
  - Dashed vertical current-price benchmark line
"""

import argparse
import html
import json
import pathlib
import sys
from typing import Any, Dict, Optional, Tuple


def fmt_pct(target: float, current: float) -> str:
    if current <= 0:
        return ""
    pct = (target - current) / current * 100.0
    sign = "+" if pct >= 0 else ""
    return "{}{:.1f}%".format(sign, pct)


def fmt_price(val: float) -> str:
    if val >= 100:
        return "{:.1f}".format(val)
    return "{:.2f}".format(val)


def build_svg(
    current: float,
    bear: float,
    conservative: float,
    base: float,
    bull: float,
    currency: str = "CNY",
    consensus: Optional[float] = None,
    street_low: Optional[float] = None,
    street_high: Optional[float] = None,
    title: str = "",
    note: str = "",
    wrap_card: bool = False,
) -> str:
    label_x = 122
    bar_x = 132
    max_bar_w = 355.0  # leaves ~293px on right for clear labels + range text

    candidates = [current, bear, conservative, base, bull, 1e-6]
    if consensus is not None:
        candidates.append(consensus)
    if street_high is not None:
        candidates.append(street_high)
    scale_max = max(candidates) * 1.06

    def x_pos(v: float) -> float:
        return bar_x + (max(v, 0.0) / scale_max) * max_bar_w

    rows = [
        ("悲观底线", bear, "#fca5a5", "#b91c1c", 34),
        ("保守情景", conservative, "#fcd34d", "#b45309", 68),
        ("中性情景", base, "#60a5fa", "#1d4ed8", 102),
        ("乐观情景", bull, "#34d399", "#047857", 136),
    ]
    has_street = consensus is not None
    svg_h = 216 if has_street else 172
    axis_bottom = 200 if has_street else 160

    cur_x = x_pos(current)
    cur_label = "现价 {} {}".format(fmt_price(current), currency)
    badge_w = max(92, len(cur_label) * 7 + 16)
    badge_x = max(bar_x - 20, min(cur_x - badge_w / 2.0, 770 - badge_w))

    halo = 'paint-order="stroke" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round"'

    svg_lines = [
        '<svg viewBox="0 0 780 {h}" role="img" aria-label="SOTP 四档情景与投行一致目标价对比图">'.format(h=svg_h),
        '  <line x1="{bx}" y1="26" x2="{bx}" y2="{ab}" stroke="#cbd5e1" stroke-width="1"/>'.format(
            bx=bar_x, ab=axis_bottom
        ),
        # Current price dashed benchmark line behind text labels so it never cuts across digits
        '  <line x1="{cx:.1f}" y1="22" x2="{cx:.1f}" y2="{ab}" stroke="#0f2942" stroke-width="1.5" stroke-dasharray="4 3" opacity="0.85"/>'.format(
            cx=cur_x, ab=axis_bottom + 2
        ),
    ]

    for label, val, fill, text_color, y in rows:
        w = max(4.0, (max(val, 0.0) / scale_max) * max_bar_w)
        pct_str = fmt_pct(val, current)
        val_text = "{} {} ({})".format(fmt_price(val), currency, pct_str)
        svg_lines.append(
            '  <text x="{lx}" y="{ty}" text-anchor="end" font-size="11.5" fill="{tc}" font-weight="700">{lb}</text>'.format(
                lx=label_x, ty=y + 13, tc=text_color, lb=html.escape(label)
            )
        )
        svg_lines.append(
            '  <rect x="{bx}" y="{ry}" width="{w:.1f}" height="19" rx="4" fill="{fl}" fill-opacity="0.92"/>'.format(
                bx=bar_x, ry=y, w=w, fl=fill
            )
        )
        svg_lines.append(
            '  <text x="{tx:.1f}" y="{ty}" font-size="11" fill="{tc}" font-weight="700" {hl}>{vt}</text>'.format(
                tx=bar_x + w + 8, ty=y + 13.5, tc=text_color, hl=halo, vt=html.escape(val_text)
            )
        )

    if has_street and consensus is not None:
        y = 172
        svg_lines.append(
            '  <line x1="{bx}" y1="163" x2="766" y2="163" stroke="#e5e7eb" stroke-width="1" stroke-dasharray="2 2"/>'.format(
                bx=bar_x
            )
        )
        w = max(4.0, (max(consensus, 0.0) / scale_max) * max_bar_w)
        mean_x = bar_x + w
        pct_str = fmt_pct(consensus, current)
        if street_low is not None and street_high is not None:
            val_text = "均值 {} ({}) · 区间 {}~{}".format(
                fmt_price(consensus), pct_str, fmt_price(street_low), fmt_price(street_high)
            )
        else:
            val_text = "均值 {} {} ({})".format(fmt_price(consensus), currency, pct_str)

        svg_lines.append(
            '  <text x="{lx}" y="{ty}" text-anchor="end" font-size="11.5" fill="#6d28d9" font-weight="700">投行一致预期</text>'.format(
                lx=label_x, ty=y + 13
            )
        )
        svg_lines.append(
            '  <rect x="{bx}" y="{ry}" width="{w:.1f}" height="19" rx="4" fill="#ddd6fe" fill-opacity="0.92"/>'.format(
                bx=bar_x, ry=y, w=w
            )
        )
        # Optional low-high whisker overlay + explicit dot at consensus mean
        if street_low is not None and street_high is not None and street_high > street_low:
            lx_p = x_pos(street_low)
            hx_p = x_pos(street_high)
            mid_y = y + 9.5
            svg_lines.append(
                '  <line x1="{lx:.1f}" y1="{my}" x2="{hx:.1f}" y2="{my}" stroke="#7c3aed" stroke-width="1.8" stroke-dasharray="3 2"/>'.format(
                    lx=lx_p, hx=hx_p, my=mid_y
                )
            )
            svg_lines.append(
                '  <line x1="{lx:.1f}" y1="{y1}" x2="{lx:.1f}" y2="{y2}" stroke="#7c3aed" stroke-width="2"/>'.format(
                    lx=lx_p, y1=y + 4, y2=y + 15
                )
            )
            svg_lines.append(
                '  <line x1="{hx:.1f}" y1="{y1}" x2="{hx:.1f}" y2="{y2}" stroke="#7c3aed" stroke-width="2"/>'.format(
                    hx=hx_p, y1=y + 4, y2=y + 15
                )
            )
            text_x = max(mean_x, hx_p) + 10
        else:
            text_x = mean_x + 10

        # Explicit marker dot at consensus mean so viewer never confuses mean with whisker max
        svg_lines.append(
            '  <circle cx="{mx:.1f}" cy="{my}" r="4.5" fill="#6d28d9" stroke="#ffffff" stroke-width="1.5"/>'.format(
                mx=mean_x, my=y + 9.5
            )
        )
        svg_lines.append(
            '  <text x="{tx:.1f}" y="{ty}" font-size="10.8" fill="#6d28d9" font-weight="700" {hl}>{vt}</text>'.format(
                tx=text_x, ty=y + 13.5, hl=halo, vt=html.escape(val_text)
            )
        )

    # Current price badge at top
    svg_lines.extend([
        '  <rect x="{bx:.1f}" y="2" width="{bw:.1f}" height="19" rx="4" fill="#0f2942"/>'.format(
            bx=badge_x, bw=badge_w
        ),
        '  <text x="{tx:.1f}" y="15" text-anchor="middle" font-size="10.2" fill="#ffffff" font-weight="700">{cl}</text>'.format(
            tx=badge_x + badge_w / 2.0, cl=html.escape(cur_label)
        ),
        '</svg>',
    ])

    svg_code = "\n".join(svg_lines)
    if not wrap_card:
        return svg_code

    chart_title = title or (
        "SOTP 四档情景 + 投行一致目标价 vs 当前现价（{} {}）".format(fmt_price(current), currency)
        if has_street
        else "SOTP 四档情景合理股价区间 vs 当前现价（{} {}）".format(fmt_price(current), currency)
    )
    note_html = '\n  <div class="chart-note">{}</div>'.format(html.escape(note)) if note else ""
    return (
        '<div class="chart-card">\n'
        '  <div class="chart-title">{}</div>{}\n'
        '  {}\n'
        '</div>'
    ).format(html.escape(chart_title), note_html, svg_code)


def compute_scenarios_from_json(raw_input: str) -> Tuple[Dict[str, Any], str]:
    """Deterministically compute 4-scenario SOTP valuation to eliminate LLM mental-math errors.

    Expected JSON structure (either inline JSON string or path to a .json file):
    {
      "current": 358.6,
      "shares": 90.05,            # total shares in 100M (亿股)
      "fx_rate": 0.8506,          # 1 trade_currency = fx_rate report_currency (default 1.0)
      "report_currency": "RMB",
      "currency": "HKD",
      "consensus": 568.9,         # optional
      "street_low": 359.9,        # optional
      "street_high": 739.3,       # optional
      "scenarios": {
        "bear":         {"profit": 2250, "pe": 8.5,  "investments": 5000, "net_cash": -200},
        "conservative": {"profit": 2600, "pe": 11.0, "investments": 6200, "net_cash": -120},
        "base":         {"profit": 2800, "pe": 12.5, "investments": 6800, "net_cash": -20},
        "bull":         {"profit": 3050, "pe": 15.5, "investments": 7500, "net_cash": 80}
      }
    }
    Each scenario may supply either ("profit" + "pe") or "core_value" directly (all in 亿元 / 100M).
    """
    p = pathlib.Path(raw_input)
    if p.exists() and p.is_file():
        spec = json.loads(p.read_text(encoding="utf-8-sig"))
    else:
        spec = json.loads(raw_input)

    current = float(spec["current"])
    shares = float(spec["shares"])
    if shares <= 0:
        raise ValueError("shares must be > 0")
    fx_rate = float(spec.get("fx_rate", 1.0))
    if fx_rate <= 0:
        raise ValueError("fx_rate must be > 0")

    rep_ccy = str(spec.get("report_currency") or spec.get("currency") or "CNY")
    trd_ccy = str(spec.get("currency") or rep_ccy)
    scenarios_in = spec.get("scenarios") or {}

    order = [
        ("bear", "悲观底线"),
        ("conservative", "保守情景"),
        ("base", "中性情景"),
        ("bull", "乐观情景"),
    ]
    computed: Dict[str, Dict[str, float]] = {}
    table_lines = [
        "| 情景 | 核心业务估值({rc}亿) | 投资/其他({rc}亿) | 净现金/负债({rc}亿) | 股权价值({rc}亿) | 合理股价({tc}) | 相对现价 |".format(
            rc=rep_ccy, tc=trd_ccy
        ),
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for key, zh_label in order:
        if key not in scenarios_in:
            raise ValueError("Missing scenario in --calc-json: " + key)
        sc = scenarios_in[key]
        if "core_value" in sc and sc["core_value"] is not None:
            core_val = float(sc["core_value"])
        else:
            core_val = float(sc["profit"]) * float(sc["pe"])
        inv_val = float(sc.get("investments", 0.0))
        net_cash = float(sc.get("net_cash", 0.0))
        equity_rep = core_val + inv_val + net_cash
        equity_trd = equity_rep / fx_rate
        per_share = equity_trd / shares
        upside = (per_share - current) / current * 100.0 if current > 0 else 0.0
        computed[key] = {
            "core_value": round(core_val, 2),
            "investments": round(inv_val, 2),
            "net_cash": round(net_cash, 2),
            "equity_report": round(equity_rep, 2),
            "equity_trade": round(equity_trd, 2),
            "price": round(per_share, 2),
            "upside_pct": round(upside, 2),
        }
        table_lines.append(
            "| {} | {:.1f} | {:.1f} | {:+.1f} | {:.1f} | **{}** | {} |".format(
                zh_label,
                core_val,
                inv_val,
                net_cash,
                equity_rep,
                fmt_price(per_share),
                fmt_pct(per_share, current),
            )
        )

    table_lines.append(
        "\n> 验算口径：总股本 {:.2f} 亿股 ｜ 汇率 1 {} = {:.4f} {} ｜ 公式：`股权价值({}) = 核心业务 + 投资/其他 + 净现金(负为净负债)`，`每股({}) = 股权价值 ÷ 股本 ÷ 汇率`。".format(
            shares, trd_ccy, fx_rate, rep_ccy, rep_ccy, trd_ccy
        )
    )
    summary = {
        "current": current,
        "currency": trd_ccy,
        "report_currency": rep_ccy,
        "shares": shares,
        "fx_rate": fx_rate,
        "bear": computed["bear"]["price"],
        "conservative": computed["conservative"]["price"],
        "base": computed["base"]["price"],
        "bull": computed["bull"]["price"],
        "consensus": spec.get("consensus"),
        "street_low": spec.get("street_low"),
        "street_high": spec.get("street_high"),
        "scenarios": computed,
    }
    return summary, "\n".join(table_lines)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="Render a print-friendly SVG horizontal bar chart (and optional verified SOTP table) for valuation & street consensus."
    )
    parser.add_argument("--calc-json", default=None, help="Inline JSON or path to JSON file to deterministically compute 4-scenario SOTP prices")
    parser.add_argument("--emit-table", action="store_true", help="When used with --calc-json, print verified Markdown table before SVG")
    parser.add_argument("--json-out", action="store_true", help="When used with --calc-json, output computed JSON including svg field")
    parser.add_argument("--current", type=float, default=None, help="Current share price")
    parser.add_argument("--bear", type=float, default=None, help="Bear / floor scenario target price")
    parser.add_argument("--conservative", type=float, default=None, help="Conservative scenario target price")
    parser.add_argument("--base", type=float, default=None, help="Base / neutral scenario target price")
    parser.add_argument("--bull", type=float, default=None, help="Bull / optimistic scenario target price")
    parser.add_argument("--consensus", type=float, default=None, help="Optional sell-side/investment bank consensus target price")
    parser.add_argument("--street-low", type=float, default=None, help="Optional lowest investment bank target price")
    parser.add_argument("--street-high", type=float, default=None, help="Optional highest investment bank target price")
    parser.add_argument("--currency", default="CNY", help="Currency label, e.g. CNY, HKD, USD")
    parser.add_argument("--title", default="", help="Optional chart title (used with --wrap-card)")
    parser.add_argument("--note", default="", help="Optional one-line takeaway note (used with --wrap-card)")
    parser.add_argument("--wrap-card", action="store_true", help="Wrap SVG inside <div class='chart-card'>")
    args = parser.parse_args()

    table_md = ""
    calc_summary: Optional[Dict[str, Any]] = None
    if args.calc_json:
        calc_summary, table_md = compute_scenarios_from_json(args.calc_json)
        current = calc_summary["current"]
        bear = calc_summary["bear"]
        conservative = calc_summary["conservative"]
        base = calc_summary["base"]
        bull = calc_summary["bull"]
        currency = calc_summary["currency"]
        consensus = args.consensus if args.consensus is not None else calc_summary.get("consensus")
        street_low = args.street_low if args.street_low is not None else calc_summary.get("street_low")
        street_high = args.street_high if args.street_high is not None else calc_summary.get("street_high")
    else:
        missing = [k for k in ("current", "bear", "conservative", "base", "bull") if getattr(args, k) is None]
        if missing:
            parser.error("Missing required arguments (unless --calc-json is provided): " + ", ".join("--" + m for m in missing))
        current = args.current
        bear = args.bear
        conservative = args.conservative
        base = args.base
        bull = args.bull
        currency = args.currency
        consensus = args.consensus
        street_low = args.street_low
        street_high = args.street_high

    svg_out = build_svg(
        current=current,
        bear=bear,
        conservative=conservative,
        base=base,
        bull=bull,
        currency=currency,
        consensus=consensus,
        street_low=street_low,
        street_high=street_high,
        title=args.title,
        note=args.note,
        wrap_card=args.wrap_card,
    )

    if args.json_out and calc_summary is not None:
        payload = dict(calc_summary)
        payload["table_md"] = table_md
        payload["svg"] = svg_out
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.emit_table and table_md:
        print(table_md)
        print()
    print(svg_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
