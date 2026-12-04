from scripts.evaluate_grounding_annotations import audit_dataset


def test_grounding_audit_checks_exact_policy_quote(tmp_path):
    (tmp_path / "POL-01.md").write_text("退款需人工核验。", encoding="utf-8")
    dataset = {
        "dataset_id": "fixture",
        "status": "user_approved_local_only",
        "cases": [{
            "case_id": "GND-T1",
            "execution_mode": "live_retrieval",
            "claim_annotations": [{
                "claim": "退款需人工核验。",
                "support_status": "supported",
                "evidence": [{"document_id": "POL-01", "quote": "退款需人工核验。"}],
            }],
        }],
    }
    result = audit_dataset(dataset, tmp_path)
    assert result["valid"] is True
    assert result["policy_quote_reference_count"] == 1


def test_grounding_audit_rejects_quote_not_present_in_source(tmp_path):
    (tmp_path / "POL-01.md").write_text("退款需人工核验。", encoding="utf-8")
    dataset = {
        "cases": [{
            "case_id": "GND-T2",
            "execution_mode": "live_retrieval",
            "claim_annotations": [{
                "claim": "退款当天到账。",
                "support_status": "unsupported",
                "evidence": [{"document_id": "POL-01", "quote": "保证当天到账。"}],
            }],
        }],
    }
    result = audit_dataset(dataset, tmp_path)
    assert result["valid"] is False
    assert result["issues"][0]["kind"] == "quote_not_found_verbatim"
