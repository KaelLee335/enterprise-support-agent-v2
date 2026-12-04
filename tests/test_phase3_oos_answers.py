from types import SimpleNamespace

from langchain_core.callbacks import UsageMetadataCallbackHandler

from scripts import evaluate_phase3_oos_answers as runner


def test_abstention_phrase_screen_is_explicit_and_narrow():
    assert runner._abstention_screen("当前政策资料没有规定具体金额，无法确认。")
    assert not runner._abstention_screen("具体金额是 500 元。")


def test_answer_generation_is_reused_when_store_evidence_matches(monkeypatch):
    calls = []

    def fake_generate(question, *, evidence, chat_model):
        calls.append((question, [item.source_id for item in evidence]))
        return SimpleNamespace(
            answer="根据政策说明。[POL-01]", enforced_constraint_ids=[], conflicts_detected=[]
        )

    monkeypatch.setattr(runner, "generate_answer_from_evidence", fake_generate)
    row = {
        "case_id": "OOS-01", "category": "semantic_search", "query": "怎么退？",
        "expected_documents": ["POL-01"], "expected_behavior": "test",
        "retrieved_documents": [{"source_id": "POL-01", "title": "退货", "score": 0.9}],
    }
    retrieval = {"records": {"chroma": [row], "pgvector": [row]}}
    counter = runner.CallCounter()
    usage = UsageMetadataCallbackHandler()
    records = runner.build_records(retrieval, {"POL-01": "政策内容"}, object(), counter, usage)

    assert len(calls) == 1
    assert len(records) == 1
    assert records[0]["store_retrievals"] == {"chroma": ["POL-01"], "pgvector": ["POL-01"]}
