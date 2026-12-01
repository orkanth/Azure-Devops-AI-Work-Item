from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.routes import health, root, work_items, documents, langchain, nestjs, chat

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.services.chat_service import ChatService
import asyncio
from contextlib import suppress

from app.services.document_ingestion_worker import DocumentIngestionWorker

API_V1_PREFIX = "/api/v1"
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage PostgreSQL checkpoint storage for the application lifetime."""

    required_settings = {
        "DB_USERNAME": settings.db_username,
        "DB_PASSWORD": settings.db_password,
        "DB_DATABASE": settings.db_database,
    }

    missing = [name for name, value in required_settings.items() if not value.strip()]

    if missing:
        raise RuntimeError(f"Missing PostgreSQL configuration: {', '.join(missing)}")

    conninfo = make_conninfo(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_username,
        password=settings.db_password,
        dbname=settings.db_database,
    )

    async with AsyncConnectionPool(
        conninfo,
        min_size=1,
        max_size=10,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
    ) as pool:

        checkpointer = AsyncPostgresSaver(pool)

        # Create checkpoint tables and apply required migrations.
        await checkpointer.setup()

        app.state.chat_service = ChatService(checkpointer=checkpointer)

        logger.info("PostgreSQL LangGraph checkpointer initialized.")

        # Start the existing document ingestion worker.
        document_worker = DocumentIngestionWorker()

        worker_task = asyncio.create_task(
            document_worker.run_forever(),
            name="document-ingestion-worker",
        )

        logger.info("Document ingestion worker started.")

        try:
            yield

        finally:
            # Stop the worker gracefully.
            worker_task.cancel()

            with suppress(asyncio.CancelledError):
                await worker_task

            app.state.chat_service = None

            logger.info("Document ingestion worker stopped.")
            logger.info("DevFlow AI application shutting down.")


app = FastAPI(
    title=settings.ai_service_name,
    version=settings.ai_service_version,
    description="AI-powered enterprise work item generation and orchestration",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:4200",
        "http://127.0.0.1:4200",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(root.router)
app.include_router(health.router)

app.include_router(work_items.router, prefix=API_V1_PREFIX)
app.include_router(documents.router, prefix=API_V1_PREFIX)
app.include_router(langchain.router, prefix=API_V1_PREFIX)
app.include_router(nestjs.router, prefix=API_V1_PREFIX)
app.include_router(chat.router, prefix=API_V1_PREFIX)
