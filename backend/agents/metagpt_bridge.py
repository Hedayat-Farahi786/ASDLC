"""Bridge to MetaGPT roles for structured artifact generation.

MetaGPT is used ONLY for: PRD generation, system design and implementation
planning. All MetaGPT LLM traffic is configured (via ``metagpt_config/config2.yaml``)
to use the same backend as the rest of the platform. If MetaGPT is not installed
or errors out, we fall back to an equivalent direct :class:`LLMProvider` structured
call so the artifact is still produced and LangFuse still traces it.
"""
from __future__ import annotations

from typing import Any

from services.llm_service import LLMProvider
from utils.logger import get_logger

log = get_logger("metagpt_bridge")


def _metagpt_available() -> bool:
    try:
        import metagpt  # type: ignore  # noqa: F401

        return True
    except Exception:
        return False


async def run_role(
    role: str,
    instruction: str,
    *,
    llm: LLMProvider,
    output_schema: dict,
    agent_name: str,
    system_prompt: str,
    ticket_key: str | None = None,
    session_id: str | None = None,
) -> dict:
    """Run a MetaGPT role and return structured output, with LLMProvider fallback.

    ``role`` is one of: ProductManager, Architect, ProjectManager.
    """
    if _metagpt_available():
        try:
            return await _run_metagpt(role, instruction, output_schema, agent_name, llm, ticket_key, session_id, system_prompt)
        except Exception as exc:  # pragma: no cover - heavy optional dep
            log.warning("MetaGPT role %s failed (%s) — falling back to LLMProvider.", role, exc)

    # Fallback: equivalent structured generation through the traced LLMProvider.
    result = await llm.complete_structured(
        system_prompt=system_prompt,
        user_prompt=instruction,
        output_schema=output_schema,
        agent_name=agent_name,
        ticket_key=ticket_key,
        session_id=session_id,
    )
    result["_engine"] = "llm_fallback"
    return result


async def _run_metagpt(
    role: str,
    instruction: str,
    output_schema: dict,
    agent_name: str,
    llm: LLMProvider,
    ticket_key: str | None,
    session_id: str | None,
    system_prompt: str,
) -> dict:
    from metagpt.actions import Action  # type: ignore
    from metagpt.config2 import Config  # type: ignore
    from metagpt.roles import Architect, ProductManager, ProjectManager  # type: ignore
    from metagpt.schema import Message  # type: ignore

    role_map = {
        "ProductManager": ProductManager,
        "Architect": Architect,
        "ProjectManager": ProjectManager,
    }
    role_cls = role_map.get(role, ProductManager)

    # Load shared config so MetaGPT uses the same LLM backend.
    try:
        cfg = Config.from_yaml_file("metagpt_config/config2.yaml")  # type: ignore[attr-defined]
        actor = role_cls(config=cfg)
    except Exception:
        actor = role_cls()

    msg = await actor.run(Message(content=instruction, role="user"))
    content = getattr(msg, "content", str(msg))

    # MetaGPT returns a document; normalise into our schema via a structured pass.
    structured = await llm.complete_structured(
        system_prompt=system_prompt + "\n\nNormalise the following MetaGPT artifact into the schema.",
        user_prompt=content,
        output_schema=output_schema,
        agent_name=agent_name,
        ticket_key=ticket_key,
        session_id=session_id,
    )
    structured["_engine"] = "metagpt"
    structured["_metagpt_raw"] = content[:4000]
    return structured
