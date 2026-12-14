"""Durable SQLAlchemy-backed LangGraph checkpointer (SQLite & PostgreSQL)."""

from collections.abc import Iterator, Sequence
from contextlib import nullcontext
import threading
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import delete, desc, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.database.session import Base, engine as default_engine
from app.models.checkpoint import LangGraphCheckpoint, LangGraphCheckpointWrite


class SQLAlchemyCheckpointSaver(BaseCheckpointSaver):
    """Persist LangGraph checkpoints and pending writes in SQLite or PostgreSQL."""

    def __init__(self, db_engine: Engine | None = None) -> None:
        super().__init__()
        self.engine: Engine = db_engine or default_engine
        self._lock = threading.Lock()
        self.ensure_tables()

    def ensure_tables(self) -> None:
        """Ensure checkpoint tables exist without altering unrelated schema."""
        Base.metadata.create_all(
            bind=self.engine,
            tables=[LangGraphCheckpoint.__table__, LangGraphCheckpointWrite.__table__],
            checkfirst=True,
        )

    def close(self) -> None:
        """Release reference cleanly on application shutdown."""
        return None

    def _row_to_tuple(self, session: Session, row: LangGraphCheckpoint) -> CheckpointTuple:
        checkpoint = self.serde.loads_typed((row.checkpoint_type, row.checkpoint_blob))
        metadata = self.serde.loads_typed((row.metadata_type, row.metadata_blob))
        writes_rows = session.scalars(
            select(LangGraphCheckpointWrite)
            .where(
                LangGraphCheckpointWrite.thread_id == row.thread_id,
                LangGraphCheckpointWrite.checkpoint_ns == row.checkpoint_ns,
                LangGraphCheckpointWrite.checkpoint_id == row.checkpoint_id,
            )
            .order_by(LangGraphCheckpointWrite.idx.asc())
        ).all()
        pending_writes = [
            (
                w.task_id,
                w.channel,
                self.serde.loads_typed((w.value_type, w.value_blob)),
            )
            for w in writes_rows
        ]
        config: RunnableConfig = {
            "configurable": {
                "thread_id": row.thread_id,
                "checkpoint_ns": row.checkpoint_ns,
                "checkpoint_id": row.checkpoint_id,
            }
        }
        parent_config: RunnableConfig | None = None
        if row.parent_checkpoint_id:
            parent_config = {
                "configurable": {
                    "thread_id": row.thread_id,
                    "checkpoint_ns": row.checkpoint_ns,
                    "checkpoint_id": row.parent_checkpoint_id,
                }
            }
        return CheckpointTuple(
            config=config,
            checkpoint=checkpoint,
            metadata=metadata,
            parent_config=parent_config,
            pending_writes=pending_writes,
        )

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        configurable = config.get("configurable", {})
        thread_id = configurable.get("thread_id")
        if not thread_id:
            return None
        checkpoint_ns = configurable.get("checkpoint_ns", "")
        checkpoint_id = configurable.get("checkpoint_id")

        with self._lock, Session(self.engine, autoflush=False) as session:
            stmt = select(LangGraphCheckpoint).where(
                LangGraphCheckpoint.thread_id == str(thread_id),
                LangGraphCheckpoint.checkpoint_ns == str(checkpoint_ns),
            )
            if checkpoint_id:
                stmt = stmt.where(LangGraphCheckpoint.checkpoint_id == str(checkpoint_id))
            else:
                stmt = stmt.order_by(
                    desc(LangGraphCheckpoint.checkpoint_id),
                    desc(LangGraphCheckpoint.id),
                )
            row = session.scalars(stmt).first()
            if row is None:
                return None
            return self._row_to_tuple(session, row)

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
        *,
        transaction: Session | None = None,
    ) -> RunnableConfig:
        configurable = config.get("configurable", {})
        thread_id = str(configurable["thread_id"])
        checkpoint_ns = str(configurable.get("checkpoint_ns", ""))
        checkpoint_id = str(checkpoint["id"])
        parent_checkpoint_id = configurable.get("checkpoint_id")

        ckpt_type, ckpt_blob = self.serde.dumps_typed(checkpoint)
        meta_type, meta_blob = self.serde.dumps_typed(metadata)

        session_context = nullcontext(transaction) if transaction is not None else Session(self.engine, autoflush=False)
        with self._lock, session_context as session:
            existing = session.scalars(
                select(LangGraphCheckpoint).where(
                    LangGraphCheckpoint.thread_id == thread_id,
                    LangGraphCheckpoint.checkpoint_ns == checkpoint_ns,
                    LangGraphCheckpoint.checkpoint_id == checkpoint_id,
                )
            ).first()
            if existing is None:
                session.add(
                    LangGraphCheckpoint(
                        thread_id=thread_id,
                        checkpoint_ns=checkpoint_ns,
                        checkpoint_id=checkpoint_id,
                        parent_checkpoint_id=str(parent_checkpoint_id) if parent_checkpoint_id else None,
                        checkpoint_type=ckpt_type,
                        checkpoint_blob=ckpt_blob,
                        metadata_type=meta_type,
                        metadata_blob=meta_blob,
                    )
                )
            else:
                existing.checkpoint_type = ckpt_type
                existing.checkpoint_blob = ckpt_blob
                existing.metadata_type = meta_type
                existing.metadata_blob = meta_blob
            if transaction is None:
                session.commit()

        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": checkpoint_id,
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        configurable = config.get("configurable", {})
        thread_id = str(configurable["thread_id"])
        checkpoint_ns = str(configurable.get("checkpoint_ns", ""))
        checkpoint_id = str(configurable["checkpoint_id"])

        with self._lock, Session(self.engine, autoflush=False) as session:
            for idx, (channel, value) in enumerate(writes):
                val_type, val_blob = self.serde.dumps_typed(value)
                existing = session.scalars(
                    select(LangGraphCheckpointWrite).where(
                        LangGraphCheckpointWrite.thread_id == thread_id,
                        LangGraphCheckpointWrite.checkpoint_ns == checkpoint_ns,
                        LangGraphCheckpointWrite.checkpoint_id == checkpoint_id,
                        LangGraphCheckpointWrite.task_id == str(task_id),
                        LangGraphCheckpointWrite.idx == idx,
                    )
                ).first()
                if existing is None:
                    session.add(
                        LangGraphCheckpointWrite(
                            thread_id=thread_id,
                            checkpoint_ns=checkpoint_ns,
                            checkpoint_id=checkpoint_id,
                            task_id=str(task_id),
                            idx=idx,
                            channel=str(channel),
                            value_type=val_type,
                            value_blob=val_blob,
                            task_path=str(task_path or ""),
                        )
                    )
                else:
                    existing.channel = str(channel)
                    existing.value_type = val_type
                    existing.value_blob = val_blob
                    existing.task_path = str(task_path or "")
            session.commit()

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        with self._lock, Session(self.engine, autoflush=False) as session:
            stmt = select(LangGraphCheckpoint)
            if config is not None:
                configurable = config.get("configurable", {})
                if configurable.get("thread_id") is not None:
                    stmt = stmt.where(
                        LangGraphCheckpoint.thread_id == str(configurable["thread_id"])
                    )
                if configurable.get("checkpoint_ns") is not None:
                    stmt = stmt.where(
                        LangGraphCheckpoint.checkpoint_ns == str(configurable["checkpoint_ns"])
                    )
                if configurable.get("checkpoint_id") is not None:
                    stmt = stmt.where(
                        LangGraphCheckpoint.checkpoint_id == str(configurable["checkpoint_id"])
                    )
            if before is not None:
                before_id = before.get("configurable", {}).get("checkpoint_id")
                if before_id:
                    stmt = stmt.where(LangGraphCheckpoint.checkpoint_id < str(before_id))
            stmt = stmt.order_by(
                desc(LangGraphCheckpoint.checkpoint_id),
                desc(LangGraphCheckpoint.id),
            )
            if limit is not None:
                stmt = stmt.limit(limit)

            rows = session.scalars(stmt).all()
            for row in rows:
                tup = self._row_to_tuple(session, row)
                if filter:
                    meta = tup.metadata or {}
                    if not all(meta.get(k) == v for k, v in filter.items()):
                        continue
                yield tup

    def delete_thread(self, thread_id: str, *, transaction: Session | None = None) -> None:
        """Delete all persisted checkpoints and pending writes for a thread_id."""
        tid = str(thread_id)
        session_context = nullcontext(transaction) if transaction is not None else Session(self.engine, autoflush=False)
        with self._lock, session_context as session:
            session.execute(
                delete(LangGraphCheckpointWrite).where(
                    LangGraphCheckpointWrite.thread_id == tid
                )
            )
            session.execute(
                delete(LangGraphCheckpoint).where(LangGraphCheckpoint.thread_id == tid)
            )
            if transaction is None:
                session.commit()


class CopilotTurnSaver(InMemorySaver):
    """Resume from the last committed turn and keep intermediate work in memory."""

    def __init__(self, durable: SQLAlchemyCheckpointSaver, previous: CheckpointTuple | None) -> None:
        super().__init__(serde=durable.serde)
        self._durable = durable
        self._previous = previous

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        local = super().get_tuple(config)
        if local is not None or self._previous is None:
            return local
        requested = config["configurable"]
        previous = self._previous.config["configurable"]
        if (
            requested["thread_id"] == previous["thread_id"]
            and requested.get("checkpoint_ns", "") == previous.get("checkpoint_ns", "")
            and requested.get("checkpoint_id") in (None, previous["checkpoint_id"])
        ):
            return self._previous
        return None

    def persist_completed_turn(self, config: RunnableConfig, db: Session) -> None:
        completed = super().get_tuple(config)
        if completed is None:
            raise RuntimeError("Completed chat turn is missing its checkpoint")
        history = completed.checkpoint["channel_values"].get("conversation_history", [])
        checkpoint = {
            **completed.checkpoint,
            "channel_values": {"conversation_history": history},
        }
        self._durable.put(
            self._previous.config if self._previous is not None else config,
            checkpoint,
            {"source": "loop", "step": completed.metadata["step"]},
            {},
            transaction=db,
        )
