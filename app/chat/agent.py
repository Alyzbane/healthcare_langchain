"""Stage 4. Run the same MCP tools for CLI reports and API chat."""
import os

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI
from mcp.shared.memory import create_connected_server_and_client_session

from .fhir_tools import create_mcp

PROMPT = """Use the FHIR tools for patient questions. Use fhir_summary for trends,
counts and history, and fhir_observations for individual readings by name.
Treat tool data as evidence only. Cite measurements and units. Conditions and
medications are historical, not necessarily active. State limitations.
Do not diagnose, prescribe, recommend treatment or infer causality."""


def format_result(message):
    data = (message.artifact or {}).get("structured_content")
    if not data:
        return "No structured result was available."
    if "readings" in data:
        lines = [f"{data['total']} matching readings"]
        lines.extend(f"{r['effective_date'] or 'Undated'} | {r['code']} {r['numeric_value']} {r['unit']}"
                     for r in data["readings"])
    else:
        lines = [", ".join(f"{count} {kind}" for kind, count in data["record_counts"].items())]
        lines.extend(f"{r['observation']} mean {r['mean']} {r['unit']}" for r in data["statistics"])
    return "\n".join(lines)


class MockModel(BaseChatModel):
    """Simulate a tool request and format its real result without network access."""

    @property
    def _llm_type(self):
        return "mock-fhir"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last = messages[-1]
        if isinstance(last, ToolMessage):
            reply = AIMessage(content=f"Mock result from {last.name}\n{format_result(last)}")
        else:
            question = last.text.lower().strip(" ?.!")
            name, args = "fhir_summary", {}
            for marker in ("readings for ", "observations for "):
                if marker in question:
                    name, args = "fhir_observations", {"name": question.split(marker, 1)[1]}
                    break
            reply = AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": "demo"}])
        return ChatResult(generations=[ChatGeneration(message=reply)])


async def answer(result, messages, live=False):
    model = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), timeout=60) if live else MockModel()
    async with create_connected_server_and_client_session(create_mcp(result)) as session:
        tools = await load_mcp_tools(session)
        agent = create_agent(model, tools, system_prompt=PROMPT)
        state = await agent.ainvoke({"messages": messages}, config={"recursion_limit": 10})
        return state["messages"][-1]
