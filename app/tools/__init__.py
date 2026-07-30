"""Tool registry the agent loop can call."""
import inspect
from typing import Any, Awaitable, Callable

from . import code_exec, docs, generate

Handler = Callable[..., Awaitable[str]]

SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_documents",
            "description": (
                "Semantic search over every file the user has uploaded (PDF, Excel, PowerPoint, "
                "Word, images, audio transcripts). Use this before answering questions about "
                "the user's own material."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to look for."},
                    "top_k": {"type": "integer", "description": "How many passages to return (default 5)."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_documents",
            "description": "List the uploaded files available in the knowledge base.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": (
                "Execute a short Python script in a sandboxed working directory and return its "
                "stdout/stderr. Use it for calculations, data crunching, or writing output files."
            ),
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string", "description": "Python source to run."}},
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_image",
            "description": "Draw an image from a text prompt with a local diffusion model. Returns the saved file path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "What to draw, in English for best results."},
                    "steps": {"type": "integer", "description": "Denoising steps; keep low (1-4) on CPU."},
                },
                "required": ["prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_music",
            "description": "Compose a short audio clip from a text prompt with a local music model. Returns the saved file path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "Style/mood/instrumentation to compose."},
                    "seconds": {"type": "integer", "description": "Clip length in seconds (default 8)."},
                },
                "required": ["prompt"],
            },
        },
    },
]

HANDLERS: dict[str, Handler] = {
    "search_documents": docs.search_documents,
    "list_documents": docs.list_documents,
    "run_python": code_exec.run_python,
    "generate_image": generate.generate_image,
    "generate_music": generate.generate_music,
}


def _clean_arguments(handler: Handler, arguments: dict[str, Any]) -> dict[str, Any]:
    """Small local models often invent extra arguments; keep only the declared ones."""
    accepted = inspect.signature(handler).parameters
    return {key: value for key, value in arguments.items() if key in accepted}


async def call(name: str, arguments: dict[str, Any]) -> str:
    handler = HANDLERS.get(name)
    if handler is None:
        return f"error: unknown tool {name!r}"
    try:
        return await handler(**_clean_arguments(handler, arguments))
    except TypeError as exc:
        return f"error: bad arguments for {name}: {exc}"
    except Exception as exc:  # surfaced to the model so it can recover
        return f"error: {name} failed: {exc}"
