import json
from pathlib import Path

from langchain_core.documents import Document

from scripts.evaluate_public_rag import _metrics, _unique_source_hits


def test_public_retrieval_metrics_deduplicate_chunks_by_source_preserving_rank():
    hits = [
        (Document(page_content="first chunk", metadata={"source_id": "DOC-A"}), 0.1),
        (Document(page_content="second chunk", metadata={"source_id": "DOC-A"}), 0.2),
        (Document(page_content="other source", metadata={"source_id": "DOC-B"}), 0.3),
    ]

    unique = _unique_source_hits(hits)

    assert [document.metadata["source_id"] for document, _ in unique] == ["DOC-A", "DOC-B"]
    assert unique[0][0].page_content == "first chunk"


def test_metrics_separate_document_and_chunk_relevance_and_skip_unlabeled_cases():
    rows = [
        {
            "expected_documents": ["DOC-A"],
            "expected_chunks": ["chunk-a"],
            "hit_at_k": True,
            "recall_at_k": 1.0,
            "context_precision_at_k": 0.5,
            "context_recall_at_k": 1.0,
        },
        {
            "expected_documents": [],
            "expected_chunks": [],
            "hit_at_k": None,
            "recall_at_k": None,
            "context_precision_at_k": None,
            "context_recall_at_k": None,
        },
    ]

    metrics = _metrics(rows, 5)

    assert metrics["case_count"] == 2
    assert metrics["document_labeled_case_count"] == 1
    assert metrics["chunk_labeled_case_count"] == 1
    assert metrics["hit_at_k"] == 1.0
    assert metrics["macro_recall_at_k"] == 1.0
    assert metrics["context_precision_at_k"] == 0.5
    assert metrics["context_recall_at_k"] == 1.0


def test_phase_39_dataset_has_required_fields_and_required_scenarios():
    path = Path("data/public_eval_cases.jsonl")
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    required = {
        "case_id", "query", "expected_documents", "expected_chunks",
        "expected_answerability", "expected_platform", "expected_behavior",
    }

    assert len(cases) >= 30
    assert len({case["case_id"] for case in cases}) == len(cases)
    assert all(required <= case.keys() for case in cases)
    assert {case["expected_answerability"] for case in cases} <= {
        "answerable", "insufficient_evidence", "unanswerable"
    }
    assert all(bool(case["expected_documents"]) == bool(case["expected_chunks"]) for case in cases)
    categories = {case["category"] for case in cases}
    assert any("跨平台" in category for category in categories)
    assert any("政策冲突" in category for category in categories)
    assert any("无答案" in category for category in categories)
    assert any("证据不足" in category for category in categories)
    assert any("多文档组合查询" in case.get("scenario_tags", []) for case in cases)


def test_phase_38_approved_baseline_questions_remain_preserved():
    baseline = Path("data/evaluation/public_eval_cases_phase3_8_baseline.jsonl")
    current = Path("data/public_eval_cases.jsonl")
    baseline_cases = [json.loads(line) for line in baseline.read_text(encoding="utf-8").splitlines()]
    current_cases = [json.loads(line) for line in current.read_text(encoding="utf-8").splitlines()]
    current_by_id = {case["case_id"]: case for case in current_cases}

    assert len(baseline_cases) == 10
    accepted_revisions = set()
    accepted_expected = {
        "PUB-EBAY-02": ["EBY-SOP-SHIP-06"],
        "PUB-EBAY-03": ["EBY-SOP-REF-04"],
        "PUB-EBAY-06": ["EBY-SOP-RET-03", "EBY-SOP-SHIP-06"],
        "PUB-EBAY-09": ["EBY-POL-MBG-02"],
    }
    for old in baseline_cases:
        new = current_by_id[old["case_id"]]
        if old["case_id"] in accepted_expected:
            accepted_revisions.add(old["case_id"])
            assert new["query"] == old["query"]
            assert new["label_audit_note"]
            assert new["expected_documents"] == accepted_expected[old["case_id"]]
            assert new["review_status"] == "user_approved_local_only"
        else:
            for key in ("query", "expected_documents", "expected_behavior", "applicable_platform"):
                assert new[key] == old[key]
    assert accepted_revisions == set(accepted_expected)
    assert all(case["review_status"] == "user_approved_local_only" for case in current_cases)
