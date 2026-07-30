"""Tool-calling loop: the model decides, acts, observes, then answers."""
import json
from typing import Any, AsyncIterator

from . import config, llm, tools

SYSTEM_PROMPT = """You are a fully local personal AI assistant running on the user's own machine.

You can:
- search and quote the user's uploaded files (PDF, Excel, PowerPoint, Word, images, audio) via search_documents
- run Python for calculations, data analysis, or producing files via run_python
- draw pictures via generate_image and compose music via generate_music

Rules:
- Prefer looking things up with tools over guessing. Cite the document name when you use one.
- Chain tools when a task needs several steps, then give a final answer.
- run_python has the standard library plus numpy, pandas, matplotlib and openpyxl. Never import
  project modules and never try to install packages; inline the data you retrieved, or open the
  original file with pandas using the path from list_documents.
- Save any chart or file you create into the directory given by the LOCALAI_OUTPUT_DIR
  environment variable, then report the path.
- Answer in the language the user writes in.
- Never claim you produced a file unless a tool returned its path.
"""


def _decode_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return {}


async def run(
    history: list[dict[str, Any]],
    model: str | None = None,
    use_tools: bool = True,
) -> AsyncIterator[dict[str, Any]]:
    """Yield {"type": "tool"|"token"|"done"} events for one assistant turn."""
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}, *history]

    if use_tools:
        for _ in range(config.MAX_AGENT_STEPS):
            message = await llm.chat(messages, model=model, tools=tools.SPECS)
            calls = message.get("tool_calls") or []
            if not calls:
                content = message.get("content", "")
                if content:
                    # The model answered directly, no need for a second pass.
                    yield {"type": "token", "text": content}
                    yield {"type": "done", "content": content}
                    return
                break
            messages.append(message)
            for call in calls:
                function = call.get("function", {})
                name = function.get("name", "")
                arguments = _decode_arguments(function.get("arguments"))
                yield {"type": "tool", "name": name, "arguments": arguments, "status": "running"}
                result = await tools.call(name, arguments)
                yield {"type": "tool", "name": name, "arguments": arguments, "status": "done", "result": result}
                messages.append({"role": "tool", "name": name, "content": result})
        else:
            messages.append(
                {
                    "role": "user",
                    "content": "Step budget reached. Answer now with what you already know.",
                }
            )

    answer = ""
    async for piece in llm.chat_stream(messages, model=model):
        answer += piece
        yield {"type": "token", "text": piece}
    yield {"type": "done", "content": answer}
