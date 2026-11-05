"""Structured output helper: force JSON from the LLM and validate with Pydantic.

The router and memory extractor use this. Validation failures trigger one
repair attempt (a follow-up turn asking for valid JSON); if that also fails
we raise `LLMResponseError` — callers must degrade gracefully, never parse
free-form text.
"""

import json
import re
from typing import TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.core.errors import LLMResponseError
from app.llm.client import LLMProvider
from app.llm.models import ChatMessage
from app.observability.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


def _inline_refs(node: object, defs: dict) -> object:
    """Replace local $ref pointers so nested models survive strict JSON schema."""
    if isinstance(node, list):
        return [_inline_refs(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        name = str(node["$ref"]).rsplit("/", 1)[-1]
        return _inline_refs(dict(defs.get(name, {})), defs)
    return {
        key: _inline_refs(value, defs)
        for key, value in node.items()
        if key != "$defs"
    }


def pydantic_to_json_schema(model: type[BaseModel]) -> dict:
    """Best-effort strict JSON schema from a Pydantic model (OpenAI structured outputs)."""
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})
    schema = _inline_refs(raw, defs)
    if not isinstance(schema, dict):
        schema = {}
    schema.pop("title", None)
    properties = schema.get("properties", {})
    schema["required"] = list(properties.keys())
    schema["additionalProperties"] = False
    return schema


def _messages_with_schema(
    messages: list[ChatMessage], schema: dict
) -> list[ChatMessage]:
    """Attach the schema to the latest message so callers still see the user text."""
    note = "\n\nReturn one JSON object with exactly these fields:\n" + json.dumps(schema)
    if not messages:
        return [ChatMessage(role="user", content=note.strip())]
    last = messages[-1]
    return [*messages[:-1], ChatMessage(role=last.role, content=last.content + note)]


def extract_json_object(content: str) -> str:
    """Pull a JSON object out of a model reply, including fenced output."""
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


async def structured_complete(
    provider: LLMProvider,
    schema_model: type[T],
    messages: list[ChatMessage],
    *,
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 512,
) -> T:
    """Request a response conforming to `schema_model`; validate strictly."""
    schema = pydantic_to_json_schema(schema_model)
    attempt_messages = _messages_with_schema(messages, schema)

    for attempt in (1, 2):
        response = await provider.complete(
            attempt_messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            response_schema=schema,
        )
        try:
            return schema_model.model_validate_json(extract_json_object(response.content))
        except PydanticValidationError:
            if attempt == 2:
                logger.warning("structured_output_validation_failed", schema=schema_model.__name__)
                raise LLMResponseError() from None
            attempt_messages = [
                *_messages_with_schema(messages, schema),
                ChatMessage(role="assistant", content=response.content),
                ChatMessage(
                    role="user",
                    content=(
                        "Your previous response was not valid JSON for the required schema. "
                        f"Schema: {json.dumps(schema)}. Respond again with ONLY valid JSON."
                    ),
                ),
            ]

    raise LLMResponseError()  # pragma: no cover
