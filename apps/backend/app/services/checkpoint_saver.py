import asyncio
import base64
from collections.abc import AsyncIterator, Iterator, Sequence
import random
import threading
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    get_checkpoint_id,
)
from langgraph.checkpoint.serde.base import SerializerProtocol


def _encode_typed(value: tuple[str, bytes]) -> tuple[str, str]:
    type_tag, raw = value
    return type_tag, base64.b64encode(raw).decode("ascii")


def _decode_typed(type_tag: str, b64_payload: str) -> tuple[str, bytes]:
    return type_tag, base64.b64decode(b64_payload.encode("ascii"))


class SupabasePostgresSaver(BaseCheckpointSaver[str]):
    """Durable LangGraph checkpoint saver backed by Supabase PostgreSQL tables.

    Persists checkpoints, channel blobs, and pending task writes into
    `workflow_checkpoints`, `workflow_checkpoint_blobs`, and
    `workflow_checkpoint_writes` over the server-side Supabase service client.
    """

    def __init__(
        self,
        client: Any,
        *,
        serde: SerializerProtocol | None = None,
    ) -> None:
        super().__init__(serde=serde)
        self._client = client
        self._io_lock = threading.RLock()

    def _load_blobs(
        self,
        thread_id: str,
        checkpoint_ns: str,
        versions: ChannelVersions,
    ) -> dict[str, Any]:
        if not versions:
            return {}
        with self._io_lock:
            response = (
                self._client.table("workflow_checkpoint_blobs")
                .select("channel, version, value_type, value_b64")
                .eq("thread_id", thread_id)
                .eq("checkpoint_ns", checkpoint_ns)
                .execute()
            )
        rows = getattr(response, "data", None) or []
        by_key = {(r["channel"], str(r["version"])): r for r in rows}

        result: dict[str, Any] = {}
        for channel, ver in versions.items():
            row = by_key.get((channel, str(ver)))
            if row is None or row["value_type"] == "empty":
                continue
            result[channel] = self.serde.loads_typed(
                _decode_typed(str(row["value_type"]), str(row["value_b64"]))
            )
        return result

    def _load_writes(
        self,
        thread_id: str,
        checkpoint_ns: str,
        checkpoint_id: str,
    ) -> list[tuple[str, str, Any]]:
        with self._io_lock:
            response = (
                self._client.table("workflow_checkpoint_writes")
                .select("task_id, write_idx, channel, value_type, value_b64")
                .eq("thread_id", thread_id)
                .eq("checkpoint_ns", checkpoint_ns)
                .eq("checkpoint_id", checkpoint_id)
                .execute()
            )
        rows = getattr(response, "data", None) or []
        ordered = sorted(rows, key=lambda r: (str(r.get("task_id", "")), int(r.get("write_idx", 0))))
        return [
            (
                str(r["task_id"]),
                str(r["channel"]),
                self.serde.loads_typed(_decode_typed(str(r["value_type"]), str(r["value_b64"]))),
            )
            for r in ordered
        ]

    def _row_to_tuple(self, row: dict[str, Any]) -> CheckpointTuple:
        thread_id = str(row["thread_id"])
        checkpoint_ns = str(row.get("checkpoint_ns", ""))
        checkpoint_id = str(row["checkpoint_id"])
        parent_id = row.get("parent_checkpoint_id")

        checkpoint_obj: Checkpoint = self.serde.loads_typed(
            _decode_typed(str(row["checkpoint_type"]), str(row["checkpoint_b64"]))
        )
        metadata: CheckpointMetadata = self.serde.loads_typed(
            _decode_typed(str(row["metadata_type"]), str(row["metadata_b64"]))
        )
        channel_values = self._load_blobs(
            thread_id,
            checkpoint_ns,
            checkpoint_obj.get("channel_versions") or {},
        )
        writes = self._load_writes(thread_id, checkpoint_ns, checkpoint_id)
        return CheckpointTuple(
            config={
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": checkpoint_id,
                }
            },
            checkpoint={**checkpoint_obj, "channel_values": channel_values},
            metadata=metadata,
            pending_writes=writes,
            parent_config=(
                {
                    "configurable": {
                        "thread_id": thread_id,
                        "checkpoint_ns": checkpoint_ns,
                        "checkpoint_id": str(parent_id),
                    }
                }
                if parent_id
                else None
            ),
        )

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        thread_id = str(config["configurable"]["thread_id"])
        checkpoint_ns = str(config["configurable"].get("checkpoint_ns", ""))
        checkpoint_id = get_checkpoint_id(config)

        with self._io_lock:
            query = (
                self._client.table("workflow_checkpoints")
                .select(
                    "thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, "
                    "checkpoint_type, checkpoint_b64, metadata_type, metadata_b64"
                )
                .eq("thread_id", thread_id)
                .eq("checkpoint_ns", checkpoint_ns)
            )
            if checkpoint_id:
                row = getattr(query.eq("checkpoint_id", checkpoint_id).maybe_single().execute(), "data", None)
            else:
                rows = getattr(query.order("checkpoint_id", desc=True).execute(), "data", None) or []
                row = rows[0] if rows else None

        if not isinstance(row, dict):
            return None
        return self._row_to_tuple(row)

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        with self._io_lock:
            query = self._client.table("workflow_checkpoints").select(
                "thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, "
                "checkpoint_type, checkpoint_b64, metadata_type, metadata_b64"
            )
            if config:
                query = query.eq("thread_id", str(config["configurable"]["thread_id"]))
                if "checkpoint_ns" in config["configurable"]:
                    query = query.eq("checkpoint_ns", str(config["configurable"]["checkpoint_ns"]))
                config_cid = get_checkpoint_id(config)
                if config_cid:
                    query = query.eq("checkpoint_id", config_cid)

            rows = getattr(query.order("checkpoint_id", desc=True).execute(), "data", None) or []
        before_cid = get_checkpoint_id(before) if before else None

        emitted = 0
        for row in sorted(rows, key=lambda r: str(r.get("checkpoint_id", "")), reverse=True):
            if before_cid and str(row["checkpoint_id"]) >= before_cid:
                continue
            item = self._row_to_tuple(row)
            if filter and not all(item.metadata.get(k) == v for k, v in filter.items()):
                continue
            yield item
            emitted += 1
            if limit is not None and emitted >= limit:
                break

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        c = checkpoint.copy()
        thread_id = str(config["configurable"]["thread_id"])
        checkpoint_ns = str(config["configurable"].get("checkpoint_ns", ""))
        values: dict[str, Any] = c.pop("channel_values")  # type: ignore[misc]

        blob_rows: list[dict[str, Any]] = []
        for channel, version in new_versions.items():
            encoded = (
                _encode_typed(self.serde.dumps_typed(values[channel]))
                if channel in values
                else ("empty", "")
            )
            blob_rows.append(
                {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "channel": str(channel),
                    "version": str(version),
                    "value_type": encoded[0],
                    "value_b64": encoded[1],
                }
            )

        cp_type, cp_b64 = _encode_typed(self.serde.dumps_typed(c))
        meta_type, meta_b64 = _encode_typed(self.serde.dumps_typed(metadata))
        parent_id = config["configurable"].get("checkpoint_id")

        with self._io_lock:
            if blob_rows:
                self._client.table("workflow_checkpoint_blobs").upsert(
                    blob_rows,
                    on_conflict="thread_id,checkpoint_ns,channel,version",
                ).execute()

            self._client.table("workflow_checkpoints").upsert(
                {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": str(checkpoint["id"]),
                    "parent_checkpoint_id": str(parent_id) if parent_id else None,
                    "checkpoint_type": cp_type,
                    "checkpoint_b64": cp_b64,
                    "metadata_type": meta_type,
                    "metadata_b64": meta_b64,
                },
                on_conflict="thread_id,checkpoint_ns,checkpoint_id",
            ).execute()

        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": str(checkpoint["id"]),
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        if not writes:
            return
        thread_id = str(config["configurable"]["thread_id"])
        checkpoint_ns = str(config["configurable"].get("checkpoint_ns", ""))
        checkpoint_id = str(config["configurable"]["checkpoint_id"])

        write_rows: list[dict[str, Any]] = []
        for idx, (channel, value) in enumerate(writes):
            write_idx = WRITES_IDX_MAP.get(channel, idx)
            val_type, val_b64 = _encode_typed(self.serde.dumps_typed(value))
            write_rows.append(
                {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": checkpoint_id,
                    "task_id": str(task_id),
                    "write_idx": int(write_idx),
                    "channel": str(channel),
                    "task_path": str(task_path),
                    "value_type": val_type,
                    "value_b64": val_b64,
                }
            )

        with self._io_lock:
            self._client.table("workflow_checkpoint_writes").upsert(
                write_rows,
                on_conflict="thread_id,checkpoint_ns,checkpoint_id,task_id,write_idx",
            ).execute()

    def delete_thread(self, thread_id: str) -> None:
        with self._io_lock:
            for table_name in (
                "workflow_checkpoint_writes",
                "workflow_checkpoint_blobs",
                "workflow_checkpoints",
            ):
                self._client.table(table_name).delete().eq("thread_id", thread_id).execute()

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        return await asyncio.to_thread(self.get_tuple, config)

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        items = await asyncio.to_thread(lambda: list(self.list(config, filter=filter, before=before, limit=limit)))
        for item in items:
            yield item

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        return await asyncio.to_thread(self.put, config, checkpoint, metadata, new_versions)

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        await asyncio.to_thread(self.put_writes, config, writes, task_id, task_path)

    async def adelete_thread(self, thread_id: str) -> None:
        await asyncio.to_thread(self.delete_thread, thread_id)

    def get_next_version(self, current: str | None, channel: None) -> str:
        if current is None:
            current_v = 0
        elif isinstance(current, int):
            current_v = current
        else:
            current_v = int(str(current).split(".")[0])
        next_v = current_v + 1
        next_h = random.random()
        return f"{next_v:032}.{next_h:016}"
