from __future__ import annotations

import json
import os
import re
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_openai import ChatOpenAI
from pydantic import Field

from app.config import OPENAI_MODEL, SLOTS
from app.rules import classify_speech, is_vague_time

_HOSTED_OK: bool | None = None


class LocalStructuredChatModel(BaseChatModel):
    """LangChain chat model used when no funded hosted API is available.

    It still receives the same prompts. The reply is JSON that matches the
    Pydantic schema requested by with_structured_output.
    """

    schema_name: str = Field(default="ExtractedDetails")

    @property
    def _llm_type(self) -> str:
        return "local-structured"

    def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None, **kwargs: Any) -> ChatResult:
        prompt = "\n".join(str(message.content) for message in messages)
        payload = _local_payload(prompt, self.schema_name)
        message = AIMessage(content=json.dumps(payload))
        return ChatResult(generations=[ChatGeneration(message=message)])

    def with_structured_output(self, schema: Any, **kwargs: Any):  # type: ignore[override]
        clone = LocalStructuredChatModel(schema_name=getattr(schema, "__name__", "ExtractedDetails"))
        return clone._as_schema_runnable(schema)

    def _as_schema_runnable(self, schema: Any):
        from langchain_core.runnables import RunnableLambda

        def _invoke(prompt_value: Any) -> Any:
            if hasattr(prompt_value, "to_messages"):
                messages = prompt_value.to_messages()
            elif isinstance(prompt_value, list):
                messages = prompt_value
            else:
                messages = [AIMessage(content=str(prompt_value))]
            raw = self._generate(messages).generations[0].message.content
            data = json.loads(raw)
            return schema.model_validate(data)

        return RunnableLambda(_invoke)


def _extract_customer_text(prompt: str) -> str:
    match = re.search(r"Customer said:\s*(.*)", prompt, re.S)
    if match:
        return match.group(1).strip()
    match = re.search(r"Question:\s*(.*?)(?:\n\nContext:|$)", prompt, re.S)
    if match:
        return match.group(1).strip()
    return prompt.strip()


def _local_payload(prompt: str, schema_name: str) -> dict[str, Any]:
    text = _extract_customer_text(prompt)
    if schema_name == "RagAnswer":
        return _local_rag(text, prompt)
    return _local_details(text)


def _local_details(text: str) -> dict[str, Any]:
    intent = classify_speech(text) or "provide_details"
    slot = next((item for item in SLOTS if item in text), None)
    landmark = None
    landmark_match = re.search(r"landmark(?: is|:)?\s*([^.\n]+)", text, re.I)
    if landmark_match:
        landmark = landmark_match.group(1).strip()
    problem = None
    for token in ["washing machine", "fridge", "refrigerator", "microwave", "AC", "air conditioner", "burning smell"]:
        if token.lower() in text.lower():
            problem = text.strip()
            break
    language = "hi" if re.search(r"\b(hai|nahi|kal|ghar|kripya|dopahar)\b", text, re.I) else "en"
    needs_human = intent in {"urgent", "dnc", "unclear", "question"} or is_vague_time(text)
    reason = None
    if intent == "urgent":
        reason = "Safety issue reported by the customer."
    elif intent == "dnc":
        reason = "Customer requested no further calls."
    elif is_vague_time(text):
        intent = "reschedule"
        needs_human = True
        reason = "Preferred time is vague."
        slot = None
    elif intent == "question":
        reason = "Customer asked a question."
    return {
        "intent": intent if intent in {
            "confirm", "cancel", "reschedule", "provide_details", "question", "urgent", "dnc", "unclear"
        } else "provide_details",
        "appliance_problem": problem,
        "address_landmark": landmark,
        "preferred_slot": slot,
        "language": language,
        "question": text if intent == "question" else None,
        "needs_human": needs_human,
        "human_reason": reason,
        "confidence": 0.82,
    }


def _local_rag(question: str, prompt: str) -> dict[str, Any]:
    context = prompt.split("Context:", 1)[-1].lower()
    q = question.lower()
    unknown_cost = any(token in q for token in ["how much", "repair cost", "kitna", "total cost"])
    if unknown_cost and "final repair cost is quoted only after" in context:
        return {
            "found": False,
            "answer": "I do not have that information in the FAQ or price list. I will pass this to a human.",
            "sources": ["faq.md", "prices.md"],
        }
    if "inspection" in q and "299" in context:
        return {"found": True, "answer": "The inspection fee is ₹299.", "sources": ["prices.md"]}
    if "cancel" in q and "2 hours" in context:
        return {
            "found": True,
            "answer": "You may cancel or reschedule up to 2 hours before the slot at no extra charge.",
            "sources": ["faq.md"],
        }
    return {
        "found": False,
        "answer": "I do not have that information in the FAQ or price list. I will pass this to a human.",
        "sources": [],
    }


def hosted_available() -> bool:
    global _HOSTED_OK
    provider = os.getenv("LLM_PROVIDER", "auto")
    if provider == "local":
        return False
    if provider in {"openai", "openrouter"}:
        return True
    if _HOSTED_OK is not None:
        return _HOSTED_OK
    _HOSTED_OK = bool(os.getenv("OPENAI_API_KEY") or os.getenv("OPENROUTER_API_KEY"))
    return _HOSTED_OK


def mark_hosted_failed() -> None:
    global _HOSTED_OK
    _HOSTED_OK = False


def get_llm(temperature: float = 0):
    provider = os.getenv("LLM_PROVIDER", "auto")
    if provider == "local" or not hosted_available():
        return LocalStructuredChatModel()

    if os.getenv("OPENROUTER_API_KEY") and (provider == "openrouter" or not os.getenv("OPENAI_API_KEY")):
        return ChatOpenAI(
            model=os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
            temperature=temperature,
            api_key=os.getenv("OPENROUTER_API_KEY"),
            base_url="https://openrouter.ai/api/v1",
        )

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return LocalStructuredChatModel()
    return ChatOpenAI(model=OPENAI_MODEL, temperature=temperature, api_key=api_key)
