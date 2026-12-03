"""Lab 19: Lakehouse & AI Data Management (LogiX-VN Zero-Key Edition).

Exercises across the five core milestones and the v2-to-v3 stretch:
- Milestone 1 (Core — Primary Grading Proof): build_run_manifest, run_time_travel_proof
- Milestone 2 (Core): run_direct_vs_catalog_drill
- Milestone 3 (Core — Primary Grading Proof): run_delete_but_still_there_drill
- Milestone 4 (Core — Primary Grading Proof): reembed_incremental, run_hash_keyed_reembed_drill
- Milestone 5 (Core): run_partition_pruning_drill
- Stretch S1 (Integrated Drill): run_v2_to_v3_upgrade_drill

Run smoke test anytime:
    python lab/src/template.py
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from lakehouse_engine import (
    DeterministicMrlEmbedder,
    DirectPathTableReader,
    LocalIcebergCatalog,
    compute_chunk_hash,
)

RAW_DATA_DIR = Path(__file__).resolve().parent.parent / "raw-data"


def _create_catalog(warehouse_dir: Optional[Path]) -> LocalIcebergCatalog:
    base_dir = Path(warehouse_dir) if warehouse_dir is not None else Path(tempfile.mkdtemp(prefix="lab19_"))
    return LocalIcebergCatalog(base_dir.resolve())


def _load_chunks(filename: str) -> List[Dict[str, Any]]:
    chunks = json.loads((RAW_DATA_DIR / filename).read_text(encoding="utf-8"))
    for chunk in chunks:
        chunk["chunk_hash"] = compute_chunk_hash(chunk["text"])
    return chunks


# =============================================================================
# MILESTONE 1 (Core · 25m — Primary Grading Proof): Time-Travel Proof & Run Manifest
# =============================================================================
def build_run_manifest(
    run_id: str,
    table_name: str,
    snapshot_id: int,
    model_id: str = "Qwen3-Embedding-0.6B-LocalZeroKey",
    dimension: int = 64,
    prompt_version: str = "ops-assistant-v2.3",
    index_version: str = "cosine-mrl64-v1",
) -> Dict[str, Any]:
    """Pin the input snapshot and model, prompt, and index configuration."""
    return {
        "run_id": run_id,
        "table": table_name,
        "snapshot_id": int(snapshot_id),
        "model_id": model_id,
        "dimension": int(dimension),
        "prompt_version": prompt_version,
        "index_version": index_version,
    }


def run_time_travel_proof(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Reconstruct the exact historical index input of an older agent answer
    using `run_manifest.json` after the policy corpus has been updated to v2.

    Steps:
        1. Create LocalIcebergCatalog(base_dir) and table 'logix.policy_chunks'.
        2. Load `raw-data/logix_corpus_v1.json` (attach chunk_hash to each chunk) and append -> snap_v1.
        3. Build & write `run_manifest.json` inside `base_dir` pinning `snap_v1`.
        4. Load `raw-data/logix_corpus_v2_update.json` (POL-COD-01 updated 1.5% -> 2.0%),
           commit via `table.replace_rows_by_key(...)` -> snap_v2.
        5. Reload `run_manifest.json` from disk and Time-Travel read `table.read_rows(snapshot_id=manifest['snapshot_id'])`.
        6. Also read latest rows `table.read_rows()` and confirm `table.current_snapshot_id == snap_v2`
           (proving Time Travel read does NOT rollback the table!).

    Expected return keys:
        - manifest_path: str
        - snap_v1: int
        - snap_v2: int
        - current_snapshot_after_time_travel: int
        - historical_cod_text: str   (text of CHUNK-COD-01A at snap_v1 — must contain '1.5%')
        - latest_cod_text: str       (text of CHUNK-COD-01A at snap_v2 — must contain '2.0%')
        - historical_chunk_hashes: List[str]
        - read_did_not_rollback: bool
    """
    catalog = _create_catalog(warehouse_dir)
    table = catalog.create_table("logix.policy_chunks")
    snap_v1, _ = table.append_rows(_load_chunks("logix_corpus_v1.json"))

    manifest_path = catalog.warehouse_dir / "run_manifest.json"
    manifest = build_run_manifest("run-20261202-1610-001", table.table_name, snap_v1)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    snap_v2 = table.replace_rows_by_key(_load_chunks("logix_corpus_v2_update.json"))
    saved_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    historical_rows = table.read_rows(snapshot_id=saved_manifest["snapshot_id"])
    latest_rows = table.read_rows()
    current_snapshot = table.current_snapshot_id
    cod_chunk_id = "CHUNK-COD-01A"
    return {
        "manifest_path": str(manifest_path),
        "snap_v1": snap_v1,
        "snap_v2": snap_v2,
        "current_snapshot_after_time_travel": current_snapshot,
        "historical_cod_text": next(row["text"] for row in historical_rows if row["chunk_id"] == cod_chunk_id),
        "latest_cod_text": next(row["text"] for row in latest_rows if row["chunk_id"] == cod_chunk_id),
        "historical_chunk_hashes": [row["chunk_hash"] for row in historical_rows],
        "read_did_not_rollback": current_snapshot == snap_v2,
    }


# =============================================================================
# MILESTONE 2 (Core · 15m): Direct Path (Read-Only) vs. Catalog Read/Write
# =============================================================================
def run_direct_vs_catalog_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Contrast reading directly by file path (read-only) vs. reading & writing
    atomically through LocalIcebergCatalog.

    Expected return keys:
        - direct_read_count: int
        - direct_write_blocked: bool
        - catalog_count_after_write: int
        - catalog_snapshot_advanced: bool
    """
    catalog = _create_catalog(warehouse_dir)
    table = catalog.create_table("logix.policy_chunks")
    original_snapshot, _ = table.append_rows(_load_chunks("logix_corpus_v1.json"))

    reader = DirectPathTableReader(table.metadata_path)
    direct_read_count = len(reader.read_rows())
    extra_rows = [{"chunk_id": "CHUNK-DEMO-01", "text": "Sample policy added through the catalog."}]
    try:
        reader.write_rows(extra_rows)
    except PermissionError:
        direct_write_blocked = True
    else:
        direct_write_blocked = False

    attached_table = catalog.load_table(table.table_name)
    new_snapshot, _ = attached_table.append_rows(extra_rows)
    return {
        "direct_read_count": direct_read_count,
        "direct_write_blocked": direct_write_blocked,
        "catalog_count_after_write": len(attached_table.read_rows()),
        "catalog_snapshot_advanced": attached_table.current_snapshot_id == new_snapshot > original_snapshot,
    }


# =============================================================================
# MILESTONE 3 (Core · 20m — Primary Grading Proof): Delete-But-Still-There
# =============================================================================
def run_delete_but_still_there_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Prove that logical DELETE only hides a recalled chunk from the latest snapshot
    while keeping it readable in prior snapshots and physically on disk until BOTH
    `expire_snapshots(keep_last=1)` AND `remove_orphan_files()` run.

    Steps:
        1. Create table 'logix.policy_chunks', append `logix_corpus_v1.json`.
        2. Append `logix_recalled_chunk.json` (`CHUNK-RECALL-01`) in its own commit -> `(snap_before_delete, recall_file)`.
        3. Call `table.logical_delete(['CHUNK-RECALL-01'])` -> `snap_after_delete`.
        4. Verify:
           - `present_in_latest` is False
           - `present_in_prior_snapshot` is True (via Time Travel on `snap_before_delete`)
           - `physical_file_exists_after_delete` is True (`recall_file.exists()`)
        5. Call `table.expire_snapshots(keep_last=1)` -> check reading `snap_before_delete` raises KeyError
           (`prior_snapshot_readable_after_expire == False`), and verify `recall_file.exists()` is STILL True!
        6. Call `table.remove_orphan_files()` -> verify `physical_file_exists_after_orphan_cleanup == False`.
    """
    catalog = _create_catalog(warehouse_dir)
    table = catalog.create_table("logix.policy_chunks")
    table.append_rows(_load_chunks("logix_corpus_v1.json"))
    recall_rows = _load_chunks("logix_recalled_chunk.json")
    recalled_id = recall_rows[0]["chunk_id"]
    prior_snapshot, recall_file = table.append_rows(recall_rows)

    table.logical_delete([recalled_id])
    present_in_latest = any(row["chunk_id"] == recalled_id for row in table.read_rows())
    prior_rows = table.read_rows(snapshot_id=prior_snapshot)
    present_in_prior = any(row["chunk_id"] == recalled_id for row in prior_rows)
    exists_after_delete = recall_file.exists()

    table.expire_snapshots(keep_last=1)
    try:
        table.read_rows(snapshot_id=prior_snapshot)
    except KeyError:
        prior_snapshot_readable = False
    else:
        prior_snapshot_readable = True
    exists_after_expire = recall_file.exists()
    removed_orphans = table.remove_orphan_files()
    return {
        "present_in_latest": present_in_latest,
        "present_in_prior_snapshot": present_in_prior,
        "physical_file_exists_after_delete": exists_after_delete,
        "prior_snapshot_readable_after_expire": prior_snapshot_readable,
        "physical_file_exists_after_expire_before_orphan": exists_after_expire,
        "physical_file_exists_after_orphan_cleanup": recall_file.exists(),
        "removed_orphan_files": removed_orphans,
    }


# =============================================================================
# MILESTONE 4 (Core · 25m — Primary Grading Proof): Hash-Keyed Incremental Re-Embed
# =============================================================================
def reembed_incremental(
    chunks: List[Dict[str, Any]],
    existing_embeddings: List[Dict[str, Any]],
    embedder: DeterministicMrlEmbedder,
    model_id: str,
    dimension: int,
) -> List[Dict[str, Any]]:
    """Incrementally embed only chunks whose composite key
    `(chunk_hash, model_id, dimension)` does not yet exist in `existing_embeddings`.

    CRITICAL: Preserve ALL prior rows in `existing_embeddings` so old and new vectors
    coexist on separate rows during model/dimension cutover!
    """
    model_id = str(model_id)
    dimension = int(dimension)
    seen_keys = {
        (str(row["chunk_hash"]), str(row["model_id"]), int(row["dimension"]))
        for row in existing_embeddings
    }
    embeddings = list(existing_embeddings)
    for chunk in chunks:
        chunk_hash = str(chunk.get("chunk_hash") or compute_chunk_hash(chunk["text"]))
        key = (chunk_hash, model_id, dimension)
        if key in seen_keys:
            continue
        embeddings.append({
            "chunk_hash": chunk_hash,
            "model_id": model_id,
            "dimension": dimension,
            "vector": embedder.embed(chunk["text"], dimension=dimension),
        })
        seen_keys.add(key)
    return embeddings


def run_hash_keyed_reembed_drill() -> Dict[str, Any]:
    """Run incremental re-embedding on v1 (8 chunks) -> v2 (2 changed chunks) -> MRL dim cutover (64 -> 128).

    Expected return keys:
        - initial_embed_calls: int          (should be 8)
        - incremental_embed_calls: int      (should be 2 — ONLY changed chunks!)
        - cutover_dim128_calls: int         (should be 8)
        - total_embedding_rows: int         (8 initial + 2 changed at dim64 + 8 at dim128 = 18)
        - has_both_dim64_and_dim128: bool   (True — vector coexistence!)
    """
    embedder = DeterministicMrlEmbedder()
    v1_chunks = _load_chunks("logix_corpus_v1.json")
    v2_chunks = _load_chunks("logix_corpus_v2_update.json")

    embedder.reset_counter()
    embs_v1 = reembed_incremental(v1_chunks, [], embedder, embedder.model_id, dimension=64)
    initial_calls = embedder.call_count

    embedder.reset_counter()
    embs_v2 = reembed_incremental(v2_chunks, embs_v1, embedder, embedder.model_id, dimension=64)
    incremental_calls = embedder.call_count

    embedder.reset_counter()
    embs_cutover = reembed_incremental(v2_chunks, embs_v2, embedder, embedder.model_id, dimension=128)
    cutover_calls = embedder.call_count

    dims_present = {int(r["dimension"]) for r in embs_cutover}
    return {
        "initial_embed_calls": initial_calls,
        "incremental_embed_calls": incremental_calls,
        "cutover_dim128_calls": cutover_calls,
        "total_embedding_rows": len(embs_cutover),
        "has_both_dim64_and_dim128": (64 in dims_present and 128 in dims_present),
    }


# =============================================================================
# MILESTONE 5 (Core · 10m): Partition Pruning (bucket + truncate)
# =============================================================================
def run_partition_pruning_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Create a partitioned table with `bucket(4, depot_id)` and `truncate(2, region)`,
    append each document's chunks into separate data files by depot/region, and verify
    `explain_pruning(region_prefix='HN', depot_id='HN-CG')` skips non-matching files (`files_pruned >= 2`).
    """
    catalog = _create_catalog(warehouse_dir)
    table = catalog.create_table(
        "logix.policy_chunks_partitioned",
        partition_spec={"depot_buckets": 4, "region_truncate": 2},
    )
    rows_by_depot = {}
    for chunk in _load_chunks("logix_corpus_v1.json"):
        rows_by_depot.setdefault(chunk["depot_id"], []).append(chunk)
    for rows in rows_by_depot.values():
        table.append_rows(rows)

    plan = table.explain_pruning(region_prefix="HN", depot_id="HN-CG")
    return {
        "total_files": plan["total_files"],
        "files_scanned": plan["files_scanned"],
        "files_pruned": plan["files_pruned"],
        "matched_chunk_ids": sorted(row["chunk_id"] for row in plan["matched_rows"]),
    }


# =============================================================================
# STRETCH S1 (Bonus / Integrated): Iceberg v2 -> v3 Upgrade Drill (Puffin DV + _row_id)
# =============================================================================
def run_v2_to_v3_upgrade_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Start with a format-version=2 table, commit snap_v2, upgrade to format-version=3,
    perform a logical delete (writing a JSON sidecar simulating a deletion vector) creating snap_v3,
    and verify Time Travel works across BOTH v2 and v3 snapshots.
    """
    catalog = _create_catalog(warehouse_dir)
    table = catalog.create_table("logix.policy_v2_to_v3", format_version=2)
    snap_v2, _ = table.append_rows(_load_chunks("logix_corpus_v1.json"))
    table.upgrade_to_v3()
    snap_v3 = table.logical_delete(["CHUNK-SLA-04B"])

    v2_rows = table.read_rows(snapshot_id=snap_v2)
    v3_rows = table.read_rows(snapshot_id=snap_v3)
    deletion_vectors = (table.table_dir / "puffin").glob("dv-*.json")
    return {
        "format_version_after_upgrade": table.format_version,
        "v2_snapshot_count": len(v2_rows),
        "v3_snapshot_count": len(v3_rows),
        "puffin_dv_created": any(path.is_file() for path in deletion_vectors),
        "row_ids_present": bool(v3_rows) and all(isinstance(row.get("_row_id"), int) for row in v3_rows),
    }


def main() -> None:
    """Run each milestone in a temporary warehouse and print its result."""
    print("=== LAB 19 Smoke Run ===")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        m1 = run_time_travel_proof(base / "m1")
        print(f"[M1 Time Travel]        read_did_not_rollback={m1['read_did_not_rollback']}")
        m2 = run_direct_vs_catalog_drill(base / "m2")
        print(f"[M2 Direct vs Catalog]  direct_write_blocked={m2['direct_write_blocked']}")
        m3 = run_delete_but_still_there_drill(base / "m3")
        print(
            f"[M3 Delete-Still-There] exists_after_delete={m3['physical_file_exists_after_delete']} "
            f"| exists_after_purge={m3['physical_file_exists_after_orphan_cleanup']}"
        )
        m4 = run_hash_keyed_reembed_drill()
        print(
            f"[M4 Hash Re-Embed]      initial={m4['initial_embed_calls']} "
            f"| incremental={m4['incremental_embed_calls']}"
        )
        m5 = run_partition_pruning_drill(base / "m5")
        print(f"[M5 Partition Pruning]  files_pruned={m5['files_pruned']}")
        s1 = run_v2_to_v3_upgrade_drill(base / "s1")
        print(f"[S1 Iceberg v2 -> v3]   format_version={s1['format_version_after_upgrade']}")
    print("Smoke run complete.")


if __name__ == "__main__":
    main()
