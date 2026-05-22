"""Base agent providing the Claude agentic loop with tool use."""

import json
import anthropic
from typing import Any, Callable


class BaseAgent:
    MAX_ITERATIONS = 20

    def __init__(self, client: anthropic.Anthropic, model: str):
        self.client = client
        self.model = model

    def _run_loop(
        self,
        system_prompt: str,
        user_message: str,
        tools: list[dict] | None = None,
        tool_handlers: dict[str, Callable] | None = None,
    ) -> str:
        """Execute the Claude agentic loop, handling tool calls automatically."""
        messages = [{"role": "user", "content": user_message}]
        tool_handlers = tool_handlers or {}

        for _ in range(self.MAX_ITERATIONS):
            kwargs: dict[str, Any] = {
                "model": self.model,
                "max_tokens": 8096,
                "system": system_prompt,
                "messages": messages,
            }
            if tools:
                kwargs["tools"] = tools

            response = self.client.messages.create(**kwargs)

            if response.stop_reason == "end_turn":
                return self._extract_text(response)

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        handler = tool_handlers.get(block.name)
                        if handler:
                            try:
                                result = handler(**block.input)
                            except Exception as exc:
                                result = {"error": str(exc)}
                        else:
                            result = {"error": f"Unknown tool: {block.name}"}
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result, default=str),
                        })
                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": tool_results})
            else:
                # Unexpected stop reason — return whatever text we have
                return self._extract_text(response)

        raise RuntimeError(f"{self.__class__.__name__} exceeded max iterations")

    @staticmethod
    def _extract_text(response) -> str:
        parts = []
        for block in response.content:
            if hasattr(block, "text"):
                parts.append(block.text)
        return "\n".join(parts)
