import pytest

from app import agent, tools


def test_decode_arguments():
    assert agent._decode_arguments({"query": "x"}) == {"query": "x"}
    assert agent._decode_arguments('{"query": "x"}') == {"query": "x"}
    assert agent._decode_arguments("not json") == {}
    assert agent._decode_arguments(None) == {}


@pytest.mark.asyncio
async def test_unknown_tool():
    assert "unknown tool" in await tools.call("nope", {})


@pytest.mark.asyncio
async def test_missing_required_argument():
    assert "bad arguments" in await tools.call("run_python", {})


@pytest.mark.asyncio
async def test_extra_arguments_are_dropped():
    result = await tools.call("run_python", {"code": "print('hi')", "nonsense": 1})
    assert "hi" in result and "[ok]" in result


@pytest.mark.asyncio
async def test_run_python():
    result = await tools.call("run_python", {"code": "print(6 * 7)"})
    assert "42" in result and "[ok]" in result


@pytest.mark.asyncio
async def test_run_python_exposes_output_dir():
    result = await tools.call(
        "run_python", {"code": "import os; print(os.environ['LOCALAI_OUTPUT_DIR'])"}
    )
    assert "[ok]" in result and "outputs" in result


@pytest.mark.asyncio
async def test_run_python_reports_failure():
    result = await tools.call("run_python", {"code": "raise ValueError('boom')"})
    assert "exit code 1" in result and "boom" in result


@pytest.mark.asyncio
async def test_agent_runs_tool_then_answers(monkeypatch):
    calls = []

    async def fake_chat(messages, model=None, tools=None, temperature=0.4):
        calls.append(messages)
        if len(calls) == 1:
            return {
                "role": "assistant",
                "tool_calls": [
                    {"function": {"name": "run_python", "arguments": {"code": "print(1+1)"}}}
                ],
            }
        return {"role": "assistant", "content": ""}

    async def fake_stream(messages, model=None, temperature=0.4):
        yield "정답은 2"

    monkeypatch.setattr(agent.llm, "chat", fake_chat)
    monkeypatch.setattr(agent.llm, "chat_stream", fake_stream)

    events = [event async for event in agent.run([{"role": "user", "content": "1+1?"}])]
    kinds = [event["type"] for event in events]
    assert kinds == ["tool", "tool", "token", "done"]
    assert "2" in events[1]["result"]
    assert events[-1]["content"] == "정답은 2"


@pytest.mark.asyncio
async def test_agent_direct_answer_skips_second_pass(monkeypatch):
    async def fake_chat(messages, model=None, tools=None, temperature=0.4):
        return {"role": "assistant", "content": "안녕하세요"}

    async def fail_stream(messages, model=None, temperature=0.4):
        raise AssertionError("should not stream a second time")
        yield ""

    monkeypatch.setattr(agent.llm, "chat", fake_chat)
    monkeypatch.setattr(agent.llm, "chat_stream", fail_stream)

    events = [event async for event in agent.run([{"role": "user", "content": "안녕"}])]
    assert [event["type"] for event in events] == ["token", "done"]
    assert events[-1]["content"] == "안녕하세요"
