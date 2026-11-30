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
import sys
from typing import Optional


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
    max_bar_w = 375.0  # leaves ~233px on right for value + percentage + optional range text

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
    svg_h = 212 if has_street else 172
    axis_bottom = 198 if has_street else 160

    cur_x = x_pos(current)
    cur_label = "现价 {} {}".format(fmt_price(current), currency)
    badge_w = max(92, len(cur_label) * 7 + 16)
    badge_x = max(bar_x - 20, min(cur_x - badge_w / 2.0, 730 - badge_w))

    svg_lines = [
        '<svg viewBox="0 0 740 {h}" role="img" aria-label="SOTP 四档情景与投行一致目标价对比图">'.format(h=svg_h),
        '  <line x1="{bx}" y1="26" x2="{bx}" y2="{ab}" stroke="#cbd5e1" stroke-width="1"/>'.format(
            bx=bar_x, ab=axis_bottom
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
            '  <rect x="{bx}" y="{ry}" width="{w:.1f}" height="19" rx="4" fill="{fl}"/>'.format(
                bx=bar_x, ry=y, w=w, fl=fill
            )
        )
        svg_lines.append(
            '  <text x="{tx:.1f}" y="{ty}" font-size="11" fill="{tc}" font-weight="700">{vt}</text>'.format(
                tx=bar_x + w + 8, ty=y + 13.5, tc=text_color, vt=html.escape(val_text)
            )
        )

    if has_street and consensus is not None:
        y = 172
        svg_lines.append(
            '  <line x1="{bx}" y1="163" x2="726" y2="163" stroke="#e5e7eb" stroke-width="1" stroke-dasharray="2 2"/>'.format(
                bx=bar_x
            )
        )
        w = max(4.0, (max(consensus, 0.0) / scale_max) * max_bar_w)
        pct_str = fmt_pct(consensus, current)
        val_text = "{} {} ({})".format(fmt_price(consensus), currency, pct_str)
        if street_low is not None and street_high is not None:
            val_text += " [{}~{}]".format(fmt_price(street_low), fmt_price(street_high))

        svg_lines.append(
            '  <text x="{lx}" y="{ty}" text-anchor="end" font-size="11.5" fill="#6d28d9" font-weight="700">投行一致预期</text>'.format(
                lx=label_x, ty=y + 13
            )
        )
        svg_lines.append(
            '  <rect x="{bx}" y="{ry}" width="{w:.1f}" height="19" rx="4" fill="#c4b5fd"/>'.format(
                bx=bar_x, ry=y, w=w
            )
        )
        # Optional low-high whisker overlay
        if street_low is not None and street_high is not None and street_high > street_low:
            lx_p = x_pos(street_low)
            hx_p = x_pos(street_high)
            mid_y = y + 9.5
            svg_lines.append(
                '  <line x1="{lx:.1f}" y1="{my}" x2="{hx:.1f}" y2="{my}" stroke="#6d28d9" stroke-width="2"/>'.format(
                    lx=lx_p, hx=hx_p, my=mid_y
                )
            )
            svg_lines.append(
                '  <line x1="{lx:.1f}" y1="{y1}" x2="{lx:.1f}" y2="{y2}" stroke="#6d28d9" stroke-width="2"/>'.format(
                    lx=lx_p, y1=y + 4, y2=y + 15
                )
            )
            svg_lines.append(
                '  <line x1="{hx:.1f}" y1="{y1}" x2="{hx:.1f}" y2="{y2}" stroke="#6d28d9" stroke-width="2"/>'.format(
                    hx=hx_p, y1=y + 4, y2=y + 15
                )
            )
            text_x = max(bar_x + w, hx_p) + 8
        else:
            text_x = bar_x + w + 8

        svg_lines.append(
            '  <text x="{tx:.1f}" y="{ty}" font-size="10.8" fill="#6d28d9" font-weight="700">{vt}</text>'.format(
                tx=text_x, ty=y + 13.5, vt=html.escape(val_text)
            )
        )

    # Current price dashed benchmark line on top of bars
    svg_lines.extend([
        '  <line x1="{cx:.1f}" y1="22" x2="{cx:.1f}" y2="{ab}" stroke="#0f2942" stroke-width="1.6" stroke-dasharray="4 3"/>'.format(
            cx=cur_x, ab=axis_bottom + 2
        ),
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


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="Render a print-friendly SVG horizontal bar chart for SOTP valuation & street consensus."
    )
    parser.add_argument("--current", type=float, required=True, help="Current share price")
    parser.add_argument("--bear", type=float, required=True, help="Bear / floor scenario target price")
    parser.add_argument("--conservative", type=float, required=True, help="Conservative scenario target price")
    parser.add_argument("--base", type=float, required=True, help="Base / neutral scenario target price")
    parser.add_argument("--bull", type=float, required=True, help="Bull / optimistic scenario target price")
    parser.add_argument("--consensus", type=float, default=None, help="Optional sell-side/investment bank consensus target price")
    parser.add_argument("--street-low", type=float, default=None, help="Optional lowest investment bank target price")
    parser.add_argument("--street-high", type=float, default=None, help="Optional highest investment bank target price")
    parser.add_argument("--currency", default="CNY", help="Currency label, e.g. CNY, HKD, USD")
    parser.add_argument("--title", default="", help="Optional chart title (used with --wrap-card)")
    parser.add_argument("--note", default="", help="Optional one-line takeaway note (used with --wrap-card)")
    parser.add_argument("--wrap-card", action="store_true", help="Wrap SVG inside <div class='chart-card'>")
    args = parser.parse_args()

    print(build_svg(
        current=args.current,
        bear=args.bear,
        conservative=args.conservative,
        base=args.base,
        bull=args.bull,
        currency=args.currency,
        consensus=args.consensus,
        street_low=args.street_low,
        street_high=args.street_high,
        title=args.title,
        note=args.note,
        wrap_card=args.wrap_card,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
