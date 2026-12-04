from scripts.evaluate_phase3_oos import _chroma_where, ranking_metrics


def test_ranking_metrics_compute_hit_recall_mrr_and_ndcg_at_k():
    result = ranking_metrics(["POL-01", "POL-02"], ["POL-02", "POL-09", "POL-01"], 3)
    assert result["hit"] is True
    assert result["recall"] == 1.0
    assert result["mrr"] == 1.0
    assert result["ndcg"] < 1.0


def test_ranking_metrics_marks_unanswerable_out_of_scope():
    assert ranking_metrics([], ["POL-10"], 5) == {
        "hit": None, "recall": None, "mrr": None, "ndcg": None
    }


def test_chroma_filter_combines_version_and_public_tenant_scope():
    where = _chroma_where({"scope_key": "public", "tenant_id": "demo-a"})
    assert where == {
        "$and": [
            {"scope_key": "public"},
            {"$or": [{"scope_key": "public"}, {"tenant_id": "demo-a"}]},
        ]
    }
    assert _chroma_where({"source_version": "V2"}) == {"source_version": "V2"}
