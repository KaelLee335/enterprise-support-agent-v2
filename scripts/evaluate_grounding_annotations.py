"""Offline integrity audit for the human-reviewed RAG grounding gold set.

This validates annotation structure and exact policy-quote provenance only.
It does not run retrieval, generate answers, or measure semantic accuracy.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "data/evaluation/grounding/rag_grounding_claim_cases_v1.json"
DEFAULT_OUTPUT = ROOT / "reports/phase4/grounding_annotation_audit_v1.json"
POLICY_DIR = ROOT / "data/policies"
ALLOWED_STATUSES = {
    "supported", "supported_with_conditions", "supported_as_estimate",
    "unsupported", "unsupported_and_contradicted", "not_specified",
    "unsupported_by_cited_source", "unsupported_by_fixture_fact",
}


def audit_dataset(dataset: dict[str, Any], policy_dir: Path) -> dict[str, Any]:
    cases = dataset.get("cases")
    issues: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    if not isinstance(cases, list) or not cases:
        return {"valid": False, "issues": [{"case_id": None, "kind": "empty_cases"}]}

    seen: set[str] = set()
    quote_count = 0
    live_cases = fixture_cases = 0
    for case in cases:
        case_id = str(case.get("case_id", ""))
        if not case_id or case_id in seen:
            issues.append({"case_id": case_id or None, "kind": "missing_or_duplicate_case_id"})
        seen.add(case_id)
        mode = case.get("execution_mode")
        if mode == "live_retrieval":
            live_cases += 1
        elif mode == "synthetic_fixture_only":
            fixture_cases += 1
        else:
            issues.append({"case_id": case_id, "kind": "invalid_execution_mode"})

        claims = case.get("claim_annotations")
        if not isinstance(claims, list) or not claims:
            issues.append({"case_id": case_id, "kind": "missing_claim_annotations"})
            continue
        for index, claim in enumerate(claims):
            label = claim.get("support_status")
            counts[str(label)] += 1
            if label not in ALLOWED_STATUSES:
                issues.append({"case_id": case_id, "claim_index": index, "kind": "invalid_support_status"})
            if mode == "live_retrieval" and label in {"unsupported_by_cited_source", "unsupported_by_fixture_fact"}:
                issues.append({"case_id": case_id, "claim_index": index, "kind": "fixture_label_used_for_live_case"})
            if mode == "synthetic_fixture_only" and label in {"unsupported", "unsupported_and_contradicted", "not_specified"}:
                issues.append({"case_id": case_id, "claim_index": index, "kind": "live_label_used_for_fixture_case"})
            refs = claim.get("evidence")
            if not isinstance(refs, list) or not refs:
                issues.append({"case_id": case_id, "claim_index": index, "kind": "missing_evidence_reference"})
                continue
            if mode == "synthetic_fixture_only":
                continue
            for ref in refs:
                doc_id, quote = ref.get("document_id"), ref.get("quote")
                quote_count += 1
                if not isinstance(doc_id, str) or not isinstance(quote, str) or not quote.strip():
                    issues.append({"case_id": case_id, "claim_index": index, "kind": "malformed_quote_reference"})
                    continue
                source = policy_dir / f"{doc_id}.md"
                if not source.is_file():
                    issues.append({"case_id": case_id, "claim_index": index, "kind": "source_document_missing"})
                elif quote not in source.read_text(encoding="utf-8"):
                    issues.append({"case_id": case_id, "claim_index": index, "kind": "quote_not_found_verbatim"})

    return {
        "valid": not issues,
        "dataset_id": dataset.get("dataset_id"),
        "status": dataset.get("status"),
        "case_count": len(cases),
        "live_retrieval_case_count": live_cases,
        "synthetic_fixture_case_count": fixture_cases,
        "claim_count": sum(counts.values()),
        "policy_quote_reference_count": quote_count,
        "support_status_counts": dict(sorted(counts.items())),
        "issues": issues,
        "scope_note": "Offline annotation/source-integrity audit only; no retrieval, LLM, answer-accuracy, or abstention evaluation was run.",
    }


def main() -> int:
    dataset = json.loads(DEFAULT_DATASET.read_text(encoding="utf-8"))
    result = audit_dataset(dataset, ROOT / "data/policies")
    DEFAULT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = [
        "# Phase 4 Grounding Annotation Audit v1",
        "",
        f"- 数据集：`{result.get('dataset_id')}`（状态：`{result.get('status')}`）",
        f"- 结构与引文校验：{'通过' if result['valid'] else '失败'}；问题数 {len(result['issues'])}",
        f"- 案例：{result.get('case_count')} 条，其中真实政策检索案例 {result.get('live_retrieval_case_count')} 条、合成夹具 {result.get('synthetic_fixture_case_count')} 条",
        f"- 主张标注：{result.get('claim_count')} 条；真实政策引文引用 {result.get('policy_quote_reference_count')} 条",
        "",
        "## 主张标签分布",
        "",
        "| 标签 | 数量 |",
        "|---|---:|",
        *[f"| `{label}` | {count} |" for label, count in result.get("support_status_counts", {}).items()],
        "",
        "## 范围说明",
        "",
        "这是离线标注完整性与逐字来源核验，不运行 Retriever 或 LLM；不能解释为检索命中率、回答准确率、拒答率或语义支持率。两条 synthetic fixture 不计入真实政策指标。外部模型调用 0 次，向量库写入 0 次。",
        "",
    ]
    DEFAULT_OUTPUT.with_suffix(".md").write_text("\n".join(markdown), encoding="utf-8")
    print(f"valid={result['valid']} cases={result.get('case_count', 0)} claims={result.get('claim_count', 0)} policy_quotes={result.get('policy_quote_reference_count', 0)} issues={len(result['issues'])}")
    print(f"report={DEFAULT_OUTPUT.relative_to(ROOT)}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
