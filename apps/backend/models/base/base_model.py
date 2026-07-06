"""
Core engine shared by every model class (ChatModel, AudioModel, DocumentModel).

A hand-written 2-node LangGraph StateGraph (agent ⇄ tools) around ChatOllama,
offering a single `lex` tool that fetches raw legal-article excerpts directly
from RAG — there is no separate synthesis sub-agent. The chat model itself
reads the retrieved text (built by rag.rag.build_context) and writes its own
grounded, cited answer.
"""

import asyncio
import json
import logging
import re
from datetime import date as _date
from pathlib import Path
from typing import Annotated, AsyncGenerator, Optional, Type, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.config import get_stream_writer
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel as PydanticBaseModel, ValidationError

from rag.rag import RAG, NOT_FOUND, build_context, result_row
from settings import settings

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"

# One shared context size for every chat call. Ollama unloads and reloads the
# model (~4s) whenever num_ctx differs from the loaded instance, so all call
# sites must use the same value. (Toggling `reasoning` on/off does not trigger
# a reload — only num_ctx changes do.)
NUM_CTX = 32768


def sse_bytes(data: dict) -> bytes:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


_LEX_TOOL = {
    "type": "function",
    "function": {
        "name": "lex",
        "description": (
            "Search and read Uzbek legal documents from lex.uz — "
            "the official state legal database of Uzbekistan. "
            "Use for any question about Uzbek laws, regulations, codes, or legal procedures."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Legal search query describing what to look up",
                },
                "date": {
                    "type": "string",
                    "description": (
                        "Relevance date in YYYY-MM-DD format. "
                        "Only documents in force on this date are considered. "
                        "Use today's date unless the situation specifies a historical date."
                    ),
                },
            },
            "required": ["query", "date"],
        },
    },
}


def _normalize_date(s: str) -> str:
    """Zero-pad 'YYYY-M-D' → 'YYYY-MM-DD'; anything unparseable → today.
    Prevents a malformed model date from silently disabling the validity filter."""
    m = re.fullmatch(r"\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*", s or "")
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return _date.today().isoformat()


def _last_user_text(messages: list[dict]) -> str:
    """Plain text of the most recent user message (multimodal parts flattened)."""
    for msg in reversed(messages):
        if msg.get("role") != "user":
            continue
        content = msg.get("content", "")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(
                p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
            )
    return ""


def _to_lc_messages(messages: list[dict]) -> list[BaseMessage]:
    """Convert the Ollama-native dict message shape (role/content[/images]) callers
    pass in to LangChain messages. `images` (raw base64 strings, no data-URL prefix)
    is set by main.py's `_to_ollama_messages` for multimodal user turns."""
    result: list[BaseMessage] = []
    for m in messages:
        role = m.get("role")
        content = m.get("content", "")
        images = m.get("images")
        if role == "system":
            result.append(SystemMessage(content=content))
        elif role == "assistant":
            result.append(AIMessage(content=content))
        elif role == "user":
            if images:
                parts = [{"type": "text", "text": content}]
                for b64 in images:
                    parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
                result.append(HumanMessage(content=parts))
            else:
                result.append(HumanMessage(content=content))
    return result


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    lex_calls: int
    user_text: str


class BaseModel:
    """
    Runs `system_prompt_filename` (loaded from `backend/prompts/`) as the
    system message for a multi-turn Ollama conversation via a 2-node LangGraph
    StateGraph, optionally offering a single `lex` tool that fetches raw
    article excerpts directly from RAG. Emits a trailing [DONE] itself.
    """

    def __init__(
        self,
        system_prompt_filename: str,
        *,
        model: str,
        use_lex_tool: bool = True,
        max_iterations: int = 5,
        max_lex_calls: int = 2,
        generation_timeout: int = 180,
        lex_call_timeout: int = 240,
        think: bool = True,
        response_schema: Optional[Type[PydanticBaseModel]] = None,
    ):
        self._system_prompt = (PROMPTS_DIR / system_prompt_filename).read_text()
        self.model = model
        self.use_lex_tool = use_lex_tool
        self.max_iterations = max_iterations
        self.max_lex_calls = max_lex_calls
        self.generation_timeout = generation_timeout
        self.lex_call_timeout = lex_call_timeout
        self.think = think
        self.response_schema = response_schema

        self._chat = ChatOllama(model=model, reasoning=think, num_ctx=NUM_CTX, base_url=settings.ollama_native_url)
        self._chat_no_think = ChatOllama(model=model, reasoning=False, num_ctx=NUM_CTX, base_url=settings.ollama_native_url)
        self._chat_with_tools = self._chat.bind_tools([_LEX_TOOL])
        self._chat_structured = (
            ChatOllama(
                model=model,
                format=response_schema.model_json_schema(),
                reasoning=False,
                num_ctx=NUM_CTX,
                base_url=settings.ollama_native_url,
            )
            if response_schema is not None
            else None
        )
        self._rag = RAG()
        self._compiled = self._build_graph()

    def _build_graph(self):
        async def agent(state: AgentState) -> dict:
            # After max_lex_calls results the model must synthesize an answer from
            # what it already has — withholding the tool stops search-flailing loops.
            offer_tools = self.use_lex_tool and state["lex_calls"] < self.max_lex_calls
            model = self._chat_with_tools if offer_tools else self._chat

            acc = None
            try:
                async with asyncio.timeout(self.generation_timeout):
                    async for chunk in model.astream(state["messages"]):
                        acc = chunk if acc is None else acc + chunk
            except TimeoutError:
                # A runaway reasoning chain (or a slow local model) can blow past a
                # reasonable wait — keep whatever was accumulated so far and let the
                # empty-response fallback below take over rather than hang the request.
                pass
            return {"messages": [acc if acc is not None else AIMessage(content="")]}

        async def tools(state: AgentState) -> dict:
            writer = get_stream_writer()
            last = state["messages"][-1]
            tool_messages: list[ToolMessage] = []
            new_lex_calls = state["lex_calls"]

            for tc in last.tool_calls:
                if tc["name"] != "lex":
                    tool_messages.append(ToolMessage(
                        content=json.dumps({"error": f"Unknown tool: {tc['name']}"}),
                        tool_call_id=tc["id"],
                    ))
                    continue

                query = str(tc["args"].get("query", ""))
                date = _normalize_date(str(tc["args"].get("date", "")))
                writer(sse_bytes({"type": "tool_start", "name": "lex", "args": {"query": query, "date": date}}))
                new_lex_calls += 1

                primary = state["user_text"].strip() or query
                extras = [query] if query.lower() != primary.lower() else []
                error, hits = None, []
                try:
                    async with asyncio.timeout(self.lex_call_timeout):
                        hits = await self._rag.find(primary, date=date, extra_queries=extras)
                except TimeoutError:
                    error = "Lex qidiruvi vaqt chegarasidan oshib ketdi / Превышено время ожидания поиска Lex"
                except Exception as exc:
                    logger.exception("lex retrieval failed")
                    error = str(exc)

                writer(sse_bytes({
                    "type": "tool_result", "name": "lex",
                    "total_found": len(hits), "returned": len(hits),
                    "results": [result_row(h) for h in hits],
                    "date_filter": date or None, "error": error,
                }))

                content = build_context(query, date, hits) if hits else NOT_FOUND
                tool_messages.append(ToolMessage(content=content, tool_call_id=tc["id"]))

            return {"messages": tool_messages, "lex_calls": new_lex_calls}

        def route(state: AgentState) -> str:
            last = state["messages"][-1]
            if isinstance(last, AIMessage) and last.tool_calls:
                return "tools"
            return END

        graph = StateGraph(AgentState)
        graph.add_node("agent", agent)
        graph.add_node("tools", tools)
        graph.set_entry_point("agent")
        graph.add_conditional_edges("agent", route, {"tools": "tools", END: END})
        graph.add_edge("tools", "agent")
        return graph.compile()

    async def run(self, messages: list[dict]) -> AsyncGenerator[bytes, None]:
        # Only our own canonical prompt may set tool-use rules — drop any
        # caller-supplied system message rather than trusting it verbatim.
        rest = [m for m in messages if m.get("role") != "system"]
        system_content = self._system_prompt

        # The model has no clock — without this it hallucinates "today" from its
        # training data and passes it as the lex date.
        today = _date.today().isoformat()
        if "Bugungi sana" not in system_content:
            system_content += f"\n\nBugungi sana / Сегодняшняя дата: {today}."

        lc_messages: list[BaseMessage] = [SystemMessage(content=system_content)] + _to_lc_messages(rest)
        user_text = _last_user_text(messages)

        initial_state: AgentState = {"messages": lc_messages, "lex_calls": 0, "user_text": user_text}
        final_state: AgentState = initial_state
        try:
            async for mode, payload in self._compiled.astream(
                initial_state,
                config={"recursion_limit": 2 * self.max_iterations + 1},
                stream_mode=["messages", "custom", "values"],
            ):
                if mode == "messages":
                    chunk, meta = payload
                    if meta.get("langgraph_node") != "agent":
                        continue
                    thinking = chunk.additional_kwargs.get("reasoning_content")
                    if thinking:
                        yield sse_bytes({"type": "thinking", "text": thinking})
                    # In structured-output mode the agent's own prose (including its
                    # final draft conclusion) is an internal artifact, not the answer
                    # shown to the user — only the schema-validated result below is.
                    if chunk.content and self.response_schema is None:
                        yield sse_bytes({"type": "token", "text": chunk.content})
                elif mode == "custom":
                    yield payload
                elif mode == "values":
                    final_state = payload
        except GraphRecursionError:
            # Exhausted the iteration cap without the model ever producing a final
            # (tool-call-free) answer — final_text below is forced empty so the
            # fallbacks fire, using whatever tool results were already gathered.
            pass

        lex_calls = final_state.get("lex_calls", 0)
        run_messages = final_state.get("messages") or lc_messages
        last_msg = run_messages[-1] if run_messages else None
        final_text = (
            last_msg.content if isinstance(last_msg, AIMessage) and not last_msg.tool_calls else ""
        ) or ""
        if not isinstance(final_text, str):
            final_text = ""

        if not final_text.strip() and self.use_lex_tool and lex_calls == 0 and user_text.strip():
            # Stall fallback: the model announced a lookup (or reasoned in circles)
            # but never emitted a tool call NOR an answer. Run one lex retrieval
            # directly on the raw user question so the final attempt below is
            # grounded instead of hallucinated.
            yield sse_bytes({"type": "tool_start", "name": "lex", "args": {"query": user_text, "date": today}})
            error, hits = None, []
            try:
                async with asyncio.timeout(self.lex_call_timeout):
                    hits = await self._rag.find(user_text, date=today)
            except TimeoutError:
                error = "Lex qidiruvi vaqt chegarasidan oshib ketdi / Превышено время ожидания поиска Lex"
            except Exception as exc:
                logger.exception("lex stall-fallback retrieval failed")
                error = str(exc)
            yield sse_bytes({
                "type": "tool_result", "name": "lex",
                "total_found": len(hits), "returned": len(hits),
                "results": [result_row(h) for h in hits],
                "date_filter": today, "error": error,
            })
            if hits:
                context = build_context(user_text, today, hits)
                run_messages = run_messages + [HumanMessage(content=f"[Retrieved legal context]\n{context}")]

        if self.response_schema is not None:
            # One additional non-streaming call, constrained to the schema via
            # Ollama structured output, reusing the same research transcript
            # (tool results, narration, draft conclusion) the graph already built.
            # Under a long research transcript Ollama's schema-constrained
            # decoding doesn't reliably keep every required field (observed
            # empirically), so a validation failure gets one retry with the
            # exact pydantic error fed back rather than discarding the answer.
            structured_messages = run_messages + [
                HumanMessage(content="Endi yakuniy xulosangizni faqat berilgan JSON formatida yozing.")
            ]
            parsed = None
            for attempt in range(2):
                try:
                    async with asyncio.timeout(self.generation_timeout):
                        structured = await self._chat_structured.ainvoke(structured_messages)
                    parsed = self.response_schema.model_validate_json(structured.content)
                    break
                except ValidationError as exc:
                    logger.warning("structured final call failed schema validation (attempt %d): %s", attempt + 1, exc)
                    structured_messages = structured_messages + [
                        AIMessage(content=structured.content),
                        HumanMessage(content=(
                            "JSON javobingiz sxemaga to'liq mos kelmadi:\n"
                            f"{exc}\n\nBarcha majburiy maydonlari to'ldirilgan to'liq JSON obyektini qayta yozing."
                        )),
                    ]
                except Exception:
                    logger.exception("structured final call failed")
                    break

            if parsed is not None:
                yield sse_bytes({"type": "result", "data": parsed.model_dump(mode="json")})
            else:
                yield sse_bytes({"type": "error", "error": "Xulosani tuzishda xatolik yuz berdi."})
            yield b"data: [DONE]\n\n"
            return

        if not final_text.strip():
            # The model sometimes reasons about answering (or about calling `lex`)
            # without ever emitting content or a tool call. Force one more
            # non-streaming attempt rather than silently returning nothing.
            try:
                async with asyncio.timeout(180):
                    fallback = await self._chat_no_think.ainvoke(
                        run_messages + [HumanMessage(content="Provide your final answer now.")]
                    )
                fallback_text = fallback.content or ""
            except Exception:
                logger.exception("final fallback call failed")
                fallback_text = ""
            if fallback_text:
                yield sse_bytes({"type": "token", "text": fallback_text})

        yield b"data: [DONE]\n\n"
