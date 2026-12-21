"""Connect the tutor to the local MCP search tool when enabled."""

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from mcp import Client, StdioServerParameters

from teachme.materials import MaterialSearchResult
from teachme.postgres_store import PostgresRetriever
from teachme.study_models import SearchScope
from teachme.vector_search import DEFAULT_TOP_K, SearchHit
from teachme.vector_store import PassageRetriever

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
SEARCH_TIMEOUT = 45


def local_server_parameters() -> StdioServerParameters:
    """Launch the local server with the same database and model-cache configuration."""
    names = (
        "TEACHME_DATABASE_URL", "TEACHME_POSTGRES_DB", "TEACHME_POSTGRES_PASSWORD",
        "HF_HOME", "HF_HUB_CACHE", "HF_HUB_OFFLINE",
    )
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "teachme.mcp_server"],
        cwd=ROOT,
        env={name: os.environ[name] for name in names if name in os.environ} | {"PYTHONUTF8": "1"},
        encoding_error_handler="strict",
    )


@dataclass(frozen=True)
class MCPConnection:
    client: Client
    loop: asyncio.AbstractEventLoop


_connection: MCPConnection | None = None


@asynccontextmanager
async def mcp_retrieval_lifespan() -> AsyncIterator[None]:
    """Keep one stdio connection open for the FastAPI worker's lifetime."""
    global _connection
    if os.getenv("TEACHME_MCP_RETRIEVAL") != "1":
        yield
        return

    async with Client(local_server_parameters(), read_timeout_seconds=SEARCH_TIMEOUT) as client:
        previous = _connection
        _connection = MCPConnection(client, asyncio.get_running_loop())
        try:
            yield
        finally:
            _connection = previous


def direct_retriever(scope: SearchScope) -> PostgresRetriever:
    return PostgresRetriever(scope.collection, scope.chapter, mode=scope.mode, rerank=scope.rerank)


@dataclass(frozen=True)
class MCPRetriever:
    connection: MCPConnection
    scope: SearchScope

    async def call_search(self, arguments: dict) -> list[SearchHit]:
        async with asyncio.timeout(SEARCH_TIMEOUT):
            result = await self.connection.client.call_tool("search_materials", arguments)
        if result.is_error:
            raise RuntimeError("The MCP search tool returned an error.")
        passages = MaterialSearchResult.model_validate(result.structured_content)
        return cast(list[SearchHit], [item.model_dump() for item in passages.passages])

    def search(
        self, question: str, top_k: int = DEFAULT_TOP_K, *, search_query: str | None = None,
    ) -> list[SearchHit]:
        # The existing synchronous graph runs on a worker thread. The SDK client runs on the app loop.
        arguments = {
            **self.scope.model_dump(include={"collection", "chapter", "mode", "rerank"}),
            "query": question, "top_k": top_k, "search_query": search_query,
        }
        try:
            result = asyncio.run_coroutine_threadsafe(self.call_search(arguments), self.connection.loop)
            return result.result(timeout=SEARCH_TIMEOUT + 5)
        except Exception:
            # This is a read-only call. Retrying directly also preserves the usual validation errors.
            logger.warning("MCP search failed. Retrying with TeachMe's direct retriever.")
            return direct_retriever(self.scope).search(question, top_k, search_query=search_query)


def material_retriever(scope: SearchScope) -> PassageRetriever:
    """Use the active MCP connection, or the existing PostgreSQL retriever."""
    if _connection is not None:
        return MCPRetriever(_connection, scope)
    return direct_retriever(scope)
