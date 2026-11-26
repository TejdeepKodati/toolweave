from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any, Optional

import httpx


@dataclass(frozen=True)
class LlmConfig:
    provider: str  # "openai" | "gemini"
    api_key: str
    model: str
    base_url: str


@dataclass
class LlmToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LlmTurnResult:
    content: str
    tool_calls: list[LlmToolCall]
    total_tokens: int = 0


def _simplify_schema_for_gemini(schema: dict[str, Any], defs: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Strip Pydantic JSON schema directives unsupported by Gemini functionDeclarations."""
    if defs is None:
        defs = schema.get("$defs", {})

    node = copy.deepcopy(schema)
    if "$ref" in node:
        ref_name = str(node["$ref"]).split("/")[-1]
        if ref_name in defs:
            node = copy.deepcopy(defs[ref_name])

    for unsupported in ("$defs", "$schema", "additionalProperties", "title", "default"):
        node.pop(unsupported, None)

    if "anyOf" in node and isinstance(node["anyOf"], list):
        non_null = [opt for opt in node["anyOf"] if opt.get("type") != "null"]
        chosen = non_null[0] if non_null else {"type": "string"}
        node.pop("anyOf")
        node.update(_simplify_schema_for_gemini(chosen, defs))

    if "properties" in node and isinstance(node["properties"], dict):
        node["properties"] = {
            k: _simplify_schema_for_gemini(v, defs) for k, v in node["properties"].items()
        }
    if "items" in node and isinstance(node["items"], dict):
        node["items"] = _simplify_schema_for_gemini(node["items"], defs)

    return node


async def call_openai_compatible(
    config: LlmConfig,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> LlmTurnResult:
    url = f"{config.base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": 0.2,
    }
    async with httpx.AsyncClient(timeout=40.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    choice = data["choices"][0]["message"]
    raw_calls = choice.get("tool_calls") or []
    parsed_calls: list[LlmToolCall] = []
    for tc in raw_calls:
        fn = tc.get("function", {})
        raw_args = fn.get("arguments", "{}")
        if isinstance(raw_args, str):
            try:
                args_dict = json.loads(raw_args)
            except json.JSONDecodeError:
                args_dict = {}
        elif isinstance(raw_args, dict):
            args_dict = raw_args
        else:
            args_dict = {}
        parsed_calls.append(
            LlmToolCall(
                call_id=str(tc.get("id", f"call_{len(parsed_calls)}")),
                name=str(fn.get("name", "")),
                arguments=args_dict,
            )
        )

    usage = data.get("usage", {})
    total_tokens = int(usage.get("total_tokens", 0) or 0)
    return LlmTurnResult(
        content=str(choice.get("content") or ""),
        tool_calls=parsed_calls,
        total_tokens=total_tokens,
    )


async def call_gemini(
    config: LlmConfig,
    system_instruction: str,
    contents: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> LlmTurnResult:
    base = config.base_url.rstrip("/")
    if "generativelanguage.googleapis.com" not in base:
        base = "https://generativelanguage.googleapis.com"
    url = f"{base}/v1beta/models/{config.model}:generateContent?key={config.api_key}"

    declarations = []
    for t in tools:
        fn = t["function"]
        declarations.append(
            {
                "name": fn["name"],
                "description": fn.get("description", ""),
                "parameters": _simplify_schema_for_gemini(fn["parameters"]),
            }
        )

    payload = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "tools": [{"functionDeclarations": declarations}],
        "generationConfig": {"temperature": 0.2},
    }
    async with httpx.AsyncClient(timeout=40.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

    candidates = data.get("candidates") or []
    if not candidates:
        return LlmTurnResult(content="No response candidate returned by Gemini API.", tool_calls=[], total_tokens=0)

    parts = candidates[0].get("content", {}).get("parts", [])
    text_parts: list[str] = []
    tool_calls: list[LlmToolCall] = []
    for idx, part in enumerate(parts):
        if "text" in part:
            text_parts.append(str(part["text"]))
        if "functionCall" in part:
            fc = part["functionCall"]
            tool_calls.append(
                LlmToolCall(
                    call_id=f"gemini_call_{idx}",
                    name=str(fc.get("name", "")),
                    arguments=dict(fc.get("args") or {}),
                )
            )

    usage = data.get("usageMetadata", {})
    total_tokens = int(usage.get("totalTokenCount", 0) or 0)
    return LlmTurnResult(
        content="\n".join(text_parts).strip(),
        tool_calls=tool_calls,
        total_tokens=total_tokens,
    )
