"""校验公开资料摘要，并写入独立的 pgvector 实验空间。"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from support_agent.config import get_settings
from support_agent.persistence.database import get_session_factory
from support_agent.rag.local_embeddings import LocalBgeM3Embeddings
from support_agent.rag.pgvector_store import PgVectorPolicyStore
from support_agent.rag.policies import split_policy_documents


MODEL_NAME = "BAAI/bge-m3"
MODEL_DIMENSION = 1024


def load_public_documents(path: Path) -> list[Document]:
    documents: list[Document] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        item: dict[str, Any] = json.loads(raw)
        if item.get("allowed_for_retrieval") is not True or item.get("status") != "approved":
            raise ValueError(f"line {line_number}: document is not approved for retrieval")
        if item.get("allowed_for_external_api") is not False:
            raise ValueError(f"line {line_number}: external API processing must remain disabled")
        content = item["content"].strip()
        metadata = {key: value for key, value in item.items() if key not in {"content", "review_status"}}
        metadata.update(
            {
                "source_id": item["document_id"],
                "source_file": item["source_url"],
                "source_version": item["batch_id"],
                "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            }
        )
        documents.append(Document(page_content=content, metadata=metadata))
    if not documents:
        raise ValueError("public knowledge file is empty")
    return documents


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/public_knowledge.jsonl"))
    parser.add_argument("--experiment-id", default="public-ebay-us-v1-zh-bge-m3")
    parser.add_argument("--cache-dir", type=Path, default=Path(r"D:\AI-Tools\model-cache\huggingface"))
    parser.add_argument("--apply", action="store_true", help="使用本地模型生成向量并写入配置的 PostgreSQL 数据库")
    args = parser.parse_args()

    from validate_real_corpus import validate_jsonl

    validation = validate_jsonl(args.data)
    print(f"离线预检：{validation['records']} 条；通过={validation['valid']}；问题数={validation.get('issue_count', 0)}")
    for issue in validation["issues"]:
        print(f"第 {issue['line']} 行：{issue['code']}（字段：{issue['field']}）")
    print(validation["privacy_note"])
    if not validation["valid"]:
        return 2

    settings = get_settings()
    sources = load_public_documents(args.data)
    chunks = split_policy_documents(
        sources, chunk_size=settings.rag_chunk_size, chunk_overlap=settings.rag_chunk_overlap
    )
    print(f"来源文档：{len(sources)}；切分块：{len(chunks)}；模型：{MODEL_NAME}；维度：{MODEL_DIMENSION}")
    print(f"向量模式：本机 CPU BGE-M3；外部 API 调用：0；实验空间：{args.experiment_id}")
    if not args.apply:
        print("仅预演：未加载模型，未写入数据库。")
        return 0
    if not settings.database_url:
        parser.error("DATABASE_URL must point to the dedicated esa25 PostgreSQL/pgvector development database")
    if not args.experiment_id.startswith("public-ebay-us-"):
        parser.error("experiment-id must remain in the public-ebay-us namespace")

    embeddings = LocalBgeM3Embeddings(MODEL_NAME, cache_dir=args.cache_dir)
    probe = embeddings.embed_query("embedding dimension check")
    if len(probe) != MODEL_DIMENSION:
        raise RuntimeError(f"local model returned {len(probe)} dimensions; expected {MODEL_DIMENSION}")
    # Do not send the dimension probe to a provider; it is generated locally and not indexed.
    store = PgVectorPolicyStore(
        get_session_factory(settings),
        embeddings,
        embedding_model=MODEL_NAME,
        embedding_dimension=MODEL_DIMENSION,
        experiment_id=args.experiment_id,
    )
    result = store.index_documents(
        chunks,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
        dry_run=False,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
