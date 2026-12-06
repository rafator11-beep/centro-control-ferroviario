"""Agente de control: valida la pregunta, razona con herramientas y comprueba la respuesta."""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from ..config import Settings
from . import guardrails
from .llm import LLM, AnthropicLLM, OfflineLLM
from .tools import ToolLimitError, Tools

log = logging.getLogger(__name__)


@dataclass
class AgentResponse:
    answer: str
    mode: str
    blocked: bool = False
    block_reason: str = ""
    sources: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    latency_s: float = 0.0
    usage: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ControlAgent:
    def __init__(self, tools: Tools, settings: Settings, metrics=None, llm: LLM | None = None):
        self._tools = tools
        self._settings = settings
        self._metrics = metrics
        if llm is not None:
            self._llm = llm
        elif settings.llm_enabled:
            self._llm = AnthropicLLM(settings.anthropic_api_key or "", settings.llm_model)
        else:
            self._llm = OfflineLLM()
        self._fallback = OfflineLLM()

    @property
    def mode(self) -> str:
        return self._llm.mode

    def ask(self, question: str) -> AgentResponse:
        t0 = time.perf_counter()
        check = guardrails.check_input(question, self._settings.max_question_chars)
        if not check.allowed:
            if self._metrics:
                self._metrics.guardrail_blocks.labels(reason=check.reason).inc()
                self._metrics.observe_agent(self.mode, "bloqueada", time.perf_counter() - t0)
            return AgentResponse(check.message, self.mode, blocked=True, block_reason=check.reason,
                                 latency_s=round(time.perf_counter() - t0, 3))

        self._tools.reset()
        mode, outcome = self._llm.mode, "ok"
        try:
            result = self._llm.answer(question.strip(), self._tools)
        except ToolLimitError:
            result = self._fallback.answer(question.strip(), self._fresh_tools())
            mode, outcome = "local", "limite_herramientas"
        except Exception as exc:  # fallo del modelo o de red: degradamos a modo local
            log.warning("Fallo del modelo (%s); uso el modo local", exc)
            if self._metrics:
                self._metrics.llm_errors.inc()
            self._tools.reset()
            result = self._fallback.answer(question.strip(), self._tools)
            mode, outcome = "local", "degradada"

        sources = self._sources(result.tool_calls)
        answer = guardrails.sanitize_output(result.text) or "No he podido elaborar una respuesta."
        if not result.tool_calls:
            answer += guardrails.NO_DATA_NOTICE

        elapsed = time.perf_counter() - t0
        if self._metrics:
            for call in result.tool_calls:
                self._metrics.inc_tool(call["name"])
            if result.usage:
                self._metrics.add_tokens(result.usage.get("input", 0), result.usage.get("output", 0))
            self._metrics.observe_agent(mode, outcome, elapsed)
        return AgentResponse(answer, mode, sources=sources, tool_calls=result.tool_calls,
                             latency_s=round(elapsed, 3), usage=result.usage)

    def _fresh_tools(self) -> Tools:
        self._tools.reset()
        return self._tools

    def _sources(self, calls: list[dict[str, Any]]) -> list[str]:
        out: list[str] = []
        names = {c["name"] for c in calls}
        if "buscar_protocolo" in names:
            for call in calls:
                if call["name"] == "buscar_protocolo":
                    for chunk in self._tools.rag.search(call["args"].get("consulta", ""), k=3):
                        if chunk.cite() not in out:
                            out.append(chunk.cite())
        if names - {"buscar_protocolo"}:
            out.append("Datos de la red: RadarDeTrenes (Renfe y ADIF)")
        return out
