"""Constrained, auditable local tools for the NEXUS model gateway."""

from __future__ import annotations

import ast
import csv
import html
import io
import ipaddress
import json
import math
import re
import socket
from html.parser import HTMLParser
from urllib.parse import quote_plus, urljoin, urlparse

import httpx

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the public web for current information. Return source titles, URLs and short snippets.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "url_fetch",
            "description": "Fetch and extract readable text from a public HTTP or HTTPS page.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string", "description": "Public page URL"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "safe_calculator",
            "description": "Evaluate an arithmetic expression using a safe numeric parser.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "data_analyzer",
            "description": "Summarize numeric columns in a JSON array or CSV dataset.",
            "parameters": {
                "type": "object",
                "properties": {"data": {"type": "string", "description": "JSON rows or CSV text"}},
                "required": ["data"],
            },
        },
    },
]


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"}:
            self.skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"} and self.skip:
            self.skip -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip and data.strip():
            self.parts.append(" ".join(data.split()))


class _SearchParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.items: list[dict[str, str]] = []
        self.current: dict[str, str] | None = None
        self.in_snippet = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = values.get("class", "") or ""
        if tag == "a" and "result__a" in classes:
            self.current = {"url": values.get("href", ""), "title": ""}
        if "result__snippet" in classes:
            self.in_snippet = True

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.current["title"] += data
        elif self.in_snippet and self.items:
            self.items[-1]["snippet"] = (self.items[-1].get("snippet", "") + data).strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.current is not None:
            self.items.append(self.current)
            self.current = None
        if tag in {"a", "div"}:
            self.in_snippet = False


def _public_url(url: str) -> str:
    parsed = urlparse(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Only public HTTP/HTTPS URLs are allowed")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError("Private and local network hosts are blocked")
    try:
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(
                host,
                parsed.port or (443 if parsed.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        }
    except OSError as exc:
        raise ValueError("URL host could not be resolved") from exc
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("Private, reserved and link-local network addresses are blocked")
    return url


async def _web_search(query: str) -> dict[str, object]:
    if not query.strip() or len(query) > 500:
        raise ValueError("Search query must contain 1-500 characters")
    async with httpx.AsyncClient(
        timeout=12,
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": "BLACK-NEXUS/1.0 (public web search)"},
    ) as client:
        response = await client.get("https://html.duckduckgo.com/html/?q=" + quote_plus(query))
        response.raise_for_status()
    parser = _SearchParser()
    parser.feed(response.text[:1_000_000])
    results = []
    for item in parser.items[:8]:
        url = html.unescape(item.get("url", ""))
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("http"):
            results.append(
                {
                    "title": html.unescape(item.get("title", "")).strip(),
                    "url": url,
                    "snippet": html.unescape(item.get("snippet", ""))[:600],
                }
            )
    return {"tool": "web_search", "query": query, "results": results}


async def _url_fetch(url: str) -> dict[str, object]:
    current = url
    async with httpx.AsyncClient(
        timeout=15,
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": "BLACK-NEXUS/1.0"},
    ) as client:
        for _ in range(5):
            current = _public_url(current)
            response = await client.get(current, headers={"Range": "bytes=0-1048575"})
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    break
                current = urljoin(current, location)
                continue
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if not any(
                kind in content_type
                for kind in ("text/html", "text/plain", "application/json", "application/xml")
            ):
                raise ValueError("Only text, HTML, JSON and XML pages can be fetched")
            body = response.text[:1_000_000]
            if "html" in content_type:
                parser = _TextExtractor()
                parser.feed(body)
                body = "\n".join(parser.parts)
            return {"tool": "url_fetch", "url": current, "content": body[:12000]}
    raise ValueError("Too many redirects or invalid URL")


def _normalize_number_format(expression: str) -> str:
    """Normalize European thousands and decimal separators before safe parsing."""
    number = re.compile(
        r"(?<![\w.])(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?|\d+(?:\.\d+)?|\.\d+)(?![\w.])"
    )

    def normalize(match: re.Match[str]) -> str:
        value = match.group(0)
        if "." in value and "," in value:
            return value.replace(".", "").replace(",", ".")
        if "," in value:
            return value.replace(",", ".")
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value):
            return value.replace(".", "")
        return value

    return number.sub(normalize, expression)


def _calculate(expression: str) -> float | int:
    if len(expression) > 300:
        raise ValueError("Expression is too long")
    expression = _normalize_number_format(expression).replace("^", "**")
    tree = ast.parse(expression, mode="eval")
    binary = {
        ast.Add: lambda a, b: a + b,
        ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b,
        ast.FloorDiv: lambda a, b: a // b,
        ast.Mod: lambda a, b: a % b,
        ast.Pow: lambda a, b: a**b,
    }
    unary = {ast.UAdd: lambda a: +a, ast.USub: lambda a: -a}
    functions = {
        "sqrt": math.sqrt,
        "log": math.log,
        "log10": math.log10,
        "sin": math.sin,
        "cos": math.cos,
        "tan": math.tan,
        "abs": abs,
        "round": round,
        "min": min,
        "max": max,
    }

    def visit(node: ast.AST) -> float | int:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in binary:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(float(right)) > 12:
                raise ValueError("Exponent magnitude is limited to 12")
            result = binary[type(node.op)](left, right)
            if abs(float(result)) > 1e100:
                raise ValueError("Result is outside the safe numeric range")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in unary:
            return unary[type(node.op)](visit(node.operand))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in functions
            and not node.keywords
        ):
            return functions[node.func.id](*(visit(arg) for arg in node.args))
        raise ValueError("Expression contains an unsupported operation")

    result = visit(tree)
    if not math.isfinite(float(result)):
        raise ValueError("Result is not finite")
    return result


def _analyze(data: str) -> dict[str, object]:
    if len(data) > 500_000:
        raise ValueError("Dataset exceeds 500 KB")
    try:
        parsed = json.loads(data)
        rows = (
            parsed
            if isinstance(parsed, list)
            else parsed.get("rows", [])
            if isinstance(parsed, dict)
            else []
        )
    except json.JSONDecodeError:
        rows = list(csv.DictReader(io.StringIO(data)))
    if not isinstance(rows, list) or len(rows) > 10000:
        raise ValueError("Provide a JSON array or CSV with at most 10,000 rows")
    columns: dict[str, list[float]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key, value in row.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                columns.setdefault(str(key), []).append(float(value))
            elif isinstance(value, str):
                try:
                    columns.setdefault(str(key), []).append(float(value.replace(",", "")))
                except ValueError:
                    pass
    stats = {
        key: {
            "count": len(values),
            "sum": sum(values),
            "mean": sum(values) / len(values),
            "min": min(values),
            "max": max(values),
        }
        for key, values in columns.items()
        if values
    }
    return {"tool": "data_analyzer", "row_count": len(rows), "numeric_columns": stats}


async def execute_tool(name: str, arguments: dict[str, object]) -> dict[str, object]:
    try:
        if name == "web_search":
            return await _web_search(str(arguments.get("query", "")))
        if name == "url_fetch":
            return await _url_fetch(str(arguments.get("url", "")))
        if name == "safe_calculator":
            return {
                "tool": name,
                "expression": str(arguments.get("expression", "")),
                "result": _calculate(str(arguments.get("expression", ""))),
            }
        if name == "data_analyzer":
            return _analyze(str(arguments.get("data", "")))
        raise ValueError("Unknown tool")
    except (ValueError, httpx.HTTPError, OSError, ZeroDivisionError, OverflowError) as exc:
        return {"tool": name, "error": str(exc)[:500]}
