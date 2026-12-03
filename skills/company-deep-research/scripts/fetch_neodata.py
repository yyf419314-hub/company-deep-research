#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Company Deep Research - NeoData Financial Search Client (Optional Accelerator)
Zero-dependency (Python 3.7+ standard library only) script.

Designed for WorkBuddy environments with NeoData access, with clean exit-code 2
fallback when running outside WorkBuddy (e.g. Antigravity without a token).

Usage:
    # Free-form natural language query (default data_type=all, format=md)
    python scripts/fetch_neodata.py --query "腾讯控股最新财报与券商目标价" --format md

    # Stage presets for structured company deep research
    python scripts/fetch_neodata.py --preset overview --symbol 00700.HK --name 腾讯控股
    python scripts/fetch_neodata.py --preset redteam  --symbol 00700.HK --name 腾讯控股
    python scripts/fetch_neodata.py --preset street   --symbol 00700.HK --name 腾讯控股
    python scripts/fetch_neodata.py --preset full     --symbol 00700.HK --name 腾讯控股

    # Save token obtained from WorkBuddy connect_cloud_service (12h TTL cache)
    python scripts/fetch_neodata.py --save-token "<tempToken>"

    # Check local token cache status without network calls
    python scripts/fetch_neodata.py --check-auth

Exit codes:
    0 - Success
    1 - Request / runtime error
    2 - Token missing or expired (caller should refresh via connect_cloud_service
        in WorkBuddy, or fall back to zero-dependency scripts + web search)
"""

import argparse
import json
import os
import pathlib
import stat
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


# Ensure UTF-8 output on Windows consoles
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass


DEFAULT_ENDPOINT = "https://copilot.tencent.com/agenttool/v1/neodata"
DEFAULT_TIMEOUT = 30
TOKEN_TTL_SECONDS = 12 * 3600  # 12 hours

WORKBUDDY_SKILLS_TOKEN_FILE = pathlib.Path.home() / ".workbuddy" / "skills" / ".neodata_token"
LEGACY_TOKEN_FILE = pathlib.Path.home() / ".workbuddy" / ".neodata_token"


class AuthError(RuntimeError):
    """Raised when token is missing, expired, or rejected by server."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code  # TOKEN_MISSING | TOKEN_EXPIRED


def _load_token_from_file(path: pathlib.Path) -> Tuple[Optional[str], Optional[str]]:
    """Return (token, error_code) from a cache file."""
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except (FileNotFoundError, PermissionError, OSError):
        return None, "TOKEN_MISSING"

    if not raw:
        return None, "TOKEN_MISSING"

    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None, "TOKEN_EXPIRED"
        token = str(data.get("token") or "").strip()
        saved_at = float(data.get("saved_at") or 0)
        if not token:
            return None, "TOKEN_MISSING"
        if time.time() - saved_at > TOKEN_TTL_SECONDS:
            return None, "TOKEN_EXPIRED"
        return token, None
    except (json.JSONDecodeError, ValueError, TypeError):
        return None, "TOKEN_EXPIRED"


def resolve_token(cli_token: Optional[str] = None) -> Tuple[Optional[str], Optional[str], str]:
    """Resolve token by priority: CLI > env NEODATA_TOKEN > WorkBuddy cache.

    Returns (token, error_code, source_desc).
    """
    if cli_token and cli_token.strip():
        return cli_token.strip(), None, "cli"

    env_token = os.getenv("NEODATA_TOKEN", "").strip()
    if env_token:
        return env_token, None, "env"

    token, err = _load_token_from_file(WORKBUDDY_SKILLS_TOKEN_FILE)
    if token:
        return token, None, str(WORKBUDDY_SKILLS_TOKEN_FILE)

    if LEGACY_TOKEN_FILE.exists():
        legacy_token, legacy_err = _load_token_from_file(LEGACY_TOKEN_FILE)
        if legacy_token:
            return legacy_token, None, str(LEGACY_TOKEN_FILE)
        if err == "TOKEN_MISSING" and legacy_err:
            err = legacy_err

    return None, err or "TOKEN_MISSING", str(WORKBUDDY_SKILLS_TOKEN_FILE)


def save_token_file(token: str) -> pathlib.Path:
    """Persist token with timestamp to WorkBuddy shared cache file."""
    WORKBUDDY_SKILLS_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "token": token.strip(),
        "saved_at": int(time.time()),
    }
    WORKBUDDY_SKILLS_TOKEN_FILE.write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    try:
        WORKBUDDY_SKILLS_TOKEN_FILE.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    return WORKBUDDY_SKILLS_TOKEN_FILE


def _is_auth_error_payload(result: Any) -> bool:
    if not isinstance(result, dict):
        return False
    code = str(result.get("code", "")).strip()
    msg = str(result.get("msg") or result.get("message") or "").lower()
    if code in ("401", "403", "40101"):
        return True
    if any(kw in msg for kw in ("token", "认证", "鉴权", "unauthorized")):
        return True
    return False


def query_neodata(
    query: str,
    token: str,
    data_type: str = "all",
    endpoint: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    url = endpoint or os.getenv("NEODATA_ENDPOINT", DEFAULT_ENDPOINT)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    payload: Dict[str, Any] = {
        "query": query,
        "channel": "neodata",
        "sub_channel": "workbuddy",
    }
    if data_type != "all":
        payload["data_type"] = data_type

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            result = json.loads(raw)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        if exc.code in (401, 403):
            raise AuthError("TOKEN_EXPIRED", f"HTTP {exc.code}: {detail}") from exc
        raise RuntimeError(f"HTTP {exc.code} {exc.reason}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc

    if _is_auth_error_payload(result):
        raise AuthError(
            "TOKEN_EXPIRED",
            f"Auth rejected: code={result.get('code')} msg={result.get('msg')}",
        )
    return result


def build_preset_queries(preset: str, target: str) -> List[Tuple[str, str]]:
    """Return list of (section_title, query_text) for the chosen preset."""
    groups: Dict[str, List[Tuple[str, str]]] = {
        "overview": [
            (
                "核心财务指标与估值快照",
                f"{target}最新定期报告核心财务指标、营收、归母净利润、毛利率、净利率、经营现金流、现金及有息负债与当前PE/PB估值",
            ),
            (
                "主营业务构成与行业对比",
                f"{target}最新主营业务收入构成及同行业盈利能力对比",
            ),
        ],
        "redteam": [
            (
                "股东变动与分红回购",
                f"{target}最新十大股东、近一年股东增减持、分红回购及股权质押情况",
            ),
            (
                "重大事件与资金筹码",
                f"{target}近半年重大事件、风险提示公告及近期资金流向、沪深港通持股或两融卖空变化",
            ),
        ],
        "street": [
            (
                "卖方评级、目标价与一致预期",
                f"{target}近期国内外券商及投行最新评级、目标价区间与当年及次年盈利一致预期",
            ),
            (
                "最新研报核心观点与分歧",
                f"{target}最新券商深度研报与业绩点评核心观点及多空分歧",
            ),
        ],
    }
    if preset == "full":
        return groups["overview"] + groups["redteam"] + groups["street"]
    return groups[preset]


def _truncate(text: str, max_chars: int) -> str:
    cleaned = " ".join(str(text or "").split())
    if max_chars > 0 and len(cleaned) > max_chars:
        return cleaned[:max_chars].rstrip() + "..."
    return cleaned


def render_single_result_md(
    title: str,
    query: str,
    result: Dict[str, Any],
    max_docs: int = 5,
    max_doc_chars: int = 400,
) -> str:
    lines: List[str] = [f"### {title}", f"- **查询语句**：`{query}`"]

    code = str(result.get("code", ""))
    suc = result.get("suc")
    if code and code != "200" and suc is not True:
        lines.append(f"- **状态**：异常（`code={code}`, `msg={result.get('msg', '')}`）")
        return "\n".join(lines)

    data = result.get("data") or {}
    api_data = data.get("apiData") or {}
    doc_data = data.get("docData") or {}

    entities = api_data.get("entity") or []
    if entities:
        ent_names = []
        for item in entities:
            if isinstance(item, dict):
                name = item.get("name") or item.get("secuName") or ""
                sym = item.get("code") or item.get("secuCode") or ""
                ent_names.append(f"{name}({sym})" if name and sym else (name or sym))
            else:
                ent_names.append(str(item))
        if ent_names:
            lines.append(f"- **命中标的**：{', '.join(ent_names)}")

    api_recalls = api_data.get("apiRecall") or []
    if api_recalls:
        lines.append("\n#### 结构化数据（apiData）")
        for idx, block in enumerate(api_recalls, 1):
            if not isinstance(block, dict):
                lines.append(f"\n**[{idx}]**\n{block}")
                continue
            desc = block.get("desc") or block.get("type") or f"数据块 {idx}"
            content = block.get("content")
            lines.append(f"\n**[{idx}] {desc}**")
            if isinstance(content, (dict, list)):
                lines.append("```json\n" + json.dumps(content, ensure_ascii=False, indent=2) + "\n```")
            elif content:
                lines.append(str(content).strip())

    doc_recalls = doc_data.get("docRecall") or []
    doc_items: List[Dict[str, Any]] = []
    for group in doc_recalls:
        if isinstance(group, dict):
            for doc in group.get("docList") or []:
                if isinstance(doc, dict):
                    doc_items.append(doc)

    if doc_items:
        lines.append(f"\n#### 研报 / 公告 / 资讯摘要（docData，展示前 {min(len(doc_items), max_docs)} 条）")
        for idx, doc in enumerate(doc_items[:max_docs], 1):
            doc_title = doc.get("title") or doc.get("docTitle") or "无标题"
            pub_time = doc.get("publishTime") or doc.get("pubTime") or doc.get("date") or ""
            source = doc.get("source") or doc.get("orgName") or doc.get("media") or ""
            summary = doc.get("summary") or doc.get("content") or doc.get("abstract") or ""
            meta = " | ".join(x for x in (pub_time, source) if x)
            header = f"{idx}. **{doc_title}**" + (f"（{meta}）" if meta else "")
            lines.append(header)
            if summary:
                lines.append(f"   {_truncate(summary, max_doc_chars)}")

    if not api_recalls and not doc_items:
        lines.append("\n- 未召回结构化数据或文档，请调整查询关键词或改用默认 `--data-type all`。")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Company Deep Research - NeoData Financial Search Client"
    )
    parser.add_argument("--query", "-q", default=None, help="单条自然语言查询")
    parser.add_argument(
        "--preset",
        choices=["overview", "redteam", "street", "full"],
        default=None,
        help="投研预设查询包（需配合 --symbol 或 --name）",
    )
    parser.add_argument("--symbol", "-s", default=None, help="标的代码，如 00700.HK / 600519.SH / NVDA.US")
    parser.add_argument("--name", "-n", default=None, help="公司简称，如 腾讯控股")
    parser.add_argument(
        "--data-type",
        "-d",
        default="all",
        choices=["all", "api", "doc"],
        help="召回模式（默认 all，强烈建议不收窄）",
    )
    parser.add_argument(
        "--format",
        "-f",
        default="md",
        choices=["md", "json"],
        help="输出格式（默认 md）",
    )
    parser.add_argument("--token", "-t", default=None, help="临时覆盖 Token（优先级高于缓存）")
    parser.add_argument("--save-token", default=None, metavar="TOKEN", help="保存 Token 到 WorkBuddy 缓存（12 小时有效）")
    parser.add_argument("--check-auth", action="store_true", help="仅检查本地 Token 缓存状态，不发请求")
    parser.add_argument("--max-docs", type=int, default=5, help="Markdown 模式下每条查询最多展示的文档数（默认 5）")
    parser.add_argument("--max-doc-chars", type=int, default=400, help="Markdown 模式下每篇文档摘要最大字符数（默认 400）")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="单次请求超时秒数（默认 30）")

    args = parser.parse_args()

    if args.save_token:
        saved_path = save_token_file(args.save_token)
        print(f"OK: token saved to {saved_path} (TTL 12h)")
        return

    if args.check_auth:
        token, err, source = resolve_token(args.token)
        status_obj = {
            "ok": bool(token),
            "status": "VALID" if token else err,
            "source": source,
        }
        if args.format == "json":
            print(json.dumps(status_obj, ensure_ascii=False, indent=2))
        else:
            print(f"{status_obj['status']} ({source})")
        sys.exit(0 if token else 2)

    if not args.query and not args.preset:
        parser.error("必须提供 --query、--preset、--save-token 或 --check-auth 之一")

    if args.preset and not (args.symbol or args.name):
        parser.error("使用 --preset 时至少提供 --symbol 或 --name 之一")

    token, err, _ = resolve_token(args.token)
    if not token:
        print(err or "TOKEN_MISSING", file=sys.stderr)
        print(
            "Hint: In WorkBuddy call connect_cloud_service and run --save-token; "
            "outside WorkBuddy fall back to local scripts + web search.",
            file=sys.stderr,
        )
        sys.exit(2)

    tasks: List[Tuple[str, str]] = []
    if args.query:
        tasks.append(("NeoData 查询结果", args.query.strip()))
    else:
        if args.name and args.symbol:
            target = f"{args.name.strip()}({args.symbol.strip().upper()})"
        else:
            target = (args.name or args.symbol or "").strip()
        tasks = build_preset_queries(args.preset, target)

    results_bundle: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for idx, (title, q_text) in enumerate(tasks):
        if idx > 0:
            time.sleep(0.4)
        try:
            resp_json = query_neodata(
                query=q_text,
                token=token,
                data_type=args.data_type,
                timeout=args.timeout,
            )
            results_bundle.append({"title": title, "query": q_text, "response": resp_json})
        except AuthError as exc:
            print(exc.code, file=sys.stderr)
            print(str(exc), file=sys.stderr)
            sys.exit(2)
        except Exception as exc:
            warnings.append(f"{title}: {exc}")
            results_bundle.append({"title": title, "query": q_text, "error": str(exc)})

    if args.format == "json":
        out_obj = {
            "source": "neodata",
            "preset": args.preset,
            "warnings": warnings,
            "items": results_bundle,
        }
        print(json.dumps(out_obj, ensure_ascii=False, indent=2))
    else:
        header = f"## NeoData 金融数据召回（{args.preset or 'query'}）\n"
        sections: List[str] = [header]
        for item in results_bundle:
            if "error" in item:
                sections.append(f"### {item['title']}\n- **查询语句**：`{item['query']}`\n- **错误**：{item['error']}")
            else:
                sections.append(
                    render_single_result_md(
                        title=item["title"],
                        query=item["query"],
                        result=item["response"],
                        max_docs=args.max_docs,
                        max_doc_chars=args.max_doc_chars,
                    )
                )
        if warnings:
            sections.append("\n> **Warnings**：" + "；".join(warnings))
        print("\n\n".join(sections))

    if len(warnings) == len(tasks):
        sys.exit(1)


if __name__ == "__main__":
    main()
