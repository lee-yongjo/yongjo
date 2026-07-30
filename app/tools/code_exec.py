import asyncio
import os
import sys

from .. import config

WORKDIR = config.OUTPUT_DIR / "workspace"


async def run_python(code: str) -> str:
    WORKDIR.mkdir(parents=True, exist_ok=True)
    script = WORKDIR / "_snippet.py"
    script.write_text(code, encoding="utf-8")
    env = {
        **os.environ,
        "LOCALAI_OUTPUT_DIR": str(config.OUTPUT_DIR),
        "MPLBACKEND": "Agg",
    }
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(script),
        cwd=str(WORKDIR),
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout=config.CODE_TIMEOUT)
    except asyncio.TimeoutError:
        process.kill()
        return f"error: script exceeded {config.CODE_TIMEOUT}s and was killed"
    text = output.decode("utf-8", errors="replace").strip()
    status = "ok" if process.returncode == 0 else f"exit code {process.returncode}"
    return f"[{status}]\n{text or '(no output)'}"
