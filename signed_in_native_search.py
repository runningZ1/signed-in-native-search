#!/usr/bin/env python3
"""必须先登录对应账号，认证完成后才能调用原生搜索。Search with the local Claude Code, Codex and Grok Build login."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_tools import adapter

PLATFORMS = ("claude_code", "codex", "grok_build")
BACKENDS = dict(adapter.BACKENDS)
DESCRIPTIONS = {
    "claude_code": "Claude Code native WebSearch through claude -p",
    "codex": "Codex account search endpoint using local OAuth login",
    "grok_build": "Grok Build native web_search through grok -p",
}


def emit(payload: dict, pretty: bool) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2 if pretty else None))


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    hostname = (parts.hostname or "").lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]
    port = f":{parts.port}" if parts.port else ""
    query = "&".join(
        f"{key}={value}"
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not (key.lower().startswith("utm_") or key.lower() in {"gclid", "fbclid"})
    )
    return urlunsplit((parts.scheme.lower(), hostname + port, parts.path.rstrip("/") or "/", query, ""))


def envelope(command: str, ok: bool, data: dict, started: float, errors: list | None = None) -> dict:
    return {
        "schema_version": "1.0",
        "ok": ok,
        "command": command,
        "data": data,
        "errors": errors or [],
        "meta": {"duration_ms": int((time.perf_counter() - started) * 1000)},
    }


def parse_params(pairs: list[str] | None) -> dict:
    params: dict = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise ValueError(f"parameter must be key=value: {pair}")
        key, value = pair.split("=", 1)
        if key == "recency_days":
            try:
                params[key] = int(value)
            except ValueError:
                raise ValueError("recency_days must be a positive integer") from None
        elif key == "domains":
            params[key] = value
        else:
            raise ValueError(f"unsupported parameter: {key}")
    return params


def add_query_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--limit", type=int, default=None, help="maximum results per platform; 0 means no explicit limit")
    parser.add_argument("--timeout", type=int, default=180, help="per-platform timeout in seconds (default: 180)")
    parser.add_argument("--param", action="append", metavar="KEY=VALUE", help="recency_days=<positive integer> or domains=<comma-separated hosts>")
    parser.add_argument("--pretty", action="store_true", help="indent JSON output")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="signed_in_native_search.py",
        description="必须先登录对应账号，认证完成后才能调用原生搜索。Search with the local Claude Code, Codex and Grok Build accounts; unauthenticated calls fail without switching backends.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    list_parser = sub.add_parser("list", help="list the available local search backends")
    list_parser.add_argument("--pretty", action="store_true", help="indent JSON output")

    doctor = sub.add_parser("doctor", help="check local CLI installation and login")
    doctor.add_argument("--platforms", nargs="+", choices=PLATFORMS, default=list(PLATFORMS))
    doctor.add_argument("--pretty", action="store_true", help="indent JSON output")

    platform = sub.add_parser("platform", help="search a single local backend")
    platform.add_argument("platform", choices=PLATFORMS)
    platform.add_argument("query")
    platform.add_argument("--fail-on-platform-error", action="store_true", help="exit 4 when the backend fails")
    add_query_options(platform)

    search = sub.add_parser("search", help="search across selected local backends")
    search.add_argument("query")
    search.add_argument("--group", default="ai_tools", choices=["ai_tools"], help="compatibility group name (only ai_tools is supported)")
    search.add_argument("--platforms", nargs="+", choices=PLATFORMS, default=list(PLATFORMS))
    search.add_argument("--fail-on-platform-error", action="store_true", help="exit 4 when any selected backend fails")
    add_query_options(search)

    args = parser.parse_args()
    if args.command in {"platform", "search"}:
        if args.timeout <= 0:
            parser.error("--timeout must be positive")
        if args.limit is not None and args.limit < 0:
            parser.error("--limit must be zero or a positive integer")
        try:
            args.params = parse_params(args.param)
        except ValueError as error:
            parser.error(str(error))
    return args


def handle_list(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    rows = [
        {
            "platform": platform,
            "backend": BACKENDS[platform],
            "description": DESCRIPTIONS[platform],
            "auth_mode": "local_account",
            "capabilities": ["search"],
        }
        for platform in PLATFORMS
    ]
    emit(envelope("list", True, {"platforms": rows, "groups": {"ai_tools": list(PLATFORMS)}}, started), args.pretty)
    return 0


def handle_doctor(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    rows = []
    for platform in args.platforms:
        checked = adapter.check_backend(platform)
        rows.append({
            "platform": platform,
            "backend": BACKENDS[platform],
            "ok": bool(checked.get("ok")),
            "message": checked.get("message", ""),
        })
    available = sum(1 for row in rows if row["ok"])
    data = {
        "platforms": rows,
        "summary": {"available": available, "total": len(rows)},
    }
    emit(envelope("doctor", True, data, started), args.pretty)
    return 0


def run_query(platform: str, query: str, args: argparse.Namespace) -> dict:
    rows = adapter.search(platform, query, limit=args.limit, timeout=args.timeout, **args.params)
    return {"ok": True, "rows": rows, "error": None}


def handle_query(command: str, platforms: list[str], args: argparse.Namespace) -> int:
    started = time.perf_counter()
    outcomes: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=len(platforms)) as pool:
        futures = {pool.submit(run_query, platform, args.query, args): platform for platform in platforms}
        for future, platform in futures.items():
            try:
                outcomes[platform] = future.result()
            except Exception as error:
                outcomes[platform] = {"ok": False, "rows": [], "error": str(error)}

    all_rows = []
    platform_rows = []
    errors = []
    for platform in platforms:
        outcome = outcomes[platform]
        rows = [
            {**row, "platform": platform}
            for row in outcome["rows"]
        ]
        all_rows.extend(rows)
        platform_rows.append({
            "platform": platform,
            "backend": BACKENDS[platform],
            "ok": outcome["ok"],
            "count": len(rows),
            "error": outcome["error"],
        })
        if not outcome["ok"]:
            errors.append({"platform": platform, "message": outcome["error"]})

    seen = set()
    items = []
    for row in all_rows:
        key = canonical_url(row.get("url") or "") if row.get("url") else ""
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        items.append(row)

    ok = all(row["ok"] for row in platform_rows)
    data = {
        "query": args.query,
        "platforms": platform_rows,
        "items": items,
        "total": len(items),
    }
    emit(envelope(command, ok, data, started, errors), args.pretty)
    if not ok and args.fail_on_platform_error:
        return 4
    return 0


def main() -> int:
    args = parse_args()
    if args.command == "list":
        return handle_list(args)
    if args.command == "doctor":
        return handle_doctor(args)
    if args.command == "platform":
        return handle_query("platform", [args.platform], args)
    if args.command == "search":
        return handle_query("search", args.platforms, args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
