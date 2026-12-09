"""Skills are the tools the agent may call. Each one is a thin wrapper over a service.
They are placeholders until the matching services exist."""

from pydantic_ai import RunContext, Tool

from app.agent.deps import AgentDeps


async def search_knowledge_base(ctx: RunContext[AgentDeps], query: str) -> list[dict[str, str]]:
    """Search the business's knowledge base and return the most relevant passages."""
    # TODO: embed `query` and run a pgvector similarity search over kb_chunks.
    return []


async def list_packages(ctx: RunContext[AgentDeps]) -> list[dict[str, str]]:
    """List the packages (products) the business offers, with prices."""
    # TODO: read active packages and add-ons via the catalog service.
    return []


async def find_available_slots(
    ctx: RunContext[AgentDeps], doctor_or_specialty: str, date_from: str, date_to: str
) -> list[dict[str, str]]:
    """Find open appointment slots between two ISO dates."""
    # TODO: query slots where booked_count < capacity via the scheduling service.
    return []


SKILLS: list[Tool[AgentDeps]] = [
    Tool(search_knowledge_base),
    Tool(list_packages),
    Tool(find_available_slots),
]
