import json

from scripts.validate_real_corpus import validate_jsonl


def valid_record() -> dict:
    return {
        "record_id": "sample-001", "tenant_key": "tenant-demo",
        "record_type": "policy", "source_id": "DOC-001",
        "source_version": "v1", "effective_from": "2026-01-01",
        "product_scope": ["category-a"], "content": "synthetic safe text",
        "approved_for_rag": True, "review_status": "human_reviewed",
    }


def test_valid_jsonl_has_no_issues(tmp_path):
    path = tmp_path / "records.jsonl"
    path.write_text(json.dumps(valid_record()) + "\n", encoding="utf-8")

    result = validate_jsonl(path)

    assert result["valid"] is True
    assert result["records"] == 1
    assert result["issues"] == []


def test_sensitive_values_are_flagged_without_echoing_content(tmp_path):
    item = valid_record()
    item["content"] = "Please contact 13812345678 or demo.person@example.org"
    path = tmp_path / "records.jsonl"
    path.write_text(json.dumps(item) + "\n", encoding="utf-8")

    result = validate_jsonl(path)

    assert result["valid"] is False
    assert {issue["code"] for issue in result["issues"]} >= {"possible_cn_mobile", "possible_email"}
    assert "13812345678" not in json.dumps(result)
    assert "demo.person@example.org" not in json.dumps(result)


def test_unapproved_or_unreviewed_records_are_rejected(tmp_path):
    item = valid_record()
    item["approved_for_rag"] = False
    item["review_status"] = "pending"
    path = tmp_path / "records.jsonl"
    path.write_text(json.dumps(item) + "\n", encoding="utf-8")

    result = validate_jsonl(path)

    assert result["valid"] is False
    codes = {issue["code"] for issue in result["issues"]}
    assert "record_not_approved_for_rag" in codes
    assert "record_not_human_reviewed" in codes


def public_record() -> dict:
    return {
        "document_id": "PUB-001", "title": "Public policy summary",
        "content": "Public source summary without personal information.",
        "document_type": "official_policy_summary", "source_name": "Example Help Center",
        "source_url": "https://example.org/help/policy", "source_date": None,
        "retrieved_at": "2026-11-30", "jurisdiction": "US",
        "applicable_platform": "Example", "sensitivity": "public",
        "status": "approved", "allowed_for_retrieval": True,
        "allowed_for_external_api": False,
    }


def test_public_knowledge_schema_is_accepted_without_external_api_permission(tmp_path):
    path = tmp_path / "public.jsonl"
    path.write_text(json.dumps(public_record()) + "\n", encoding="utf-8")

    result = validate_jsonl(path)

    assert result["valid"] is True
    assert result["records"] == 1
    assert result["issues"] == []


def test_public_schema_requires_approval_and_blocks_external_api(tmp_path):
    item = public_record()
    item["status"] = "draft"
    item["allowed_for_retrieval"] = False
    item["allowed_for_external_api"] = True
    path = tmp_path / "public.jsonl"
    path.write_text(json.dumps(item) + "\n", encoding="utf-8")

    result = validate_jsonl(path)

    codes = {issue["code"] for issue in result["issues"]}
    assert result["valid"] is False
    assert "public_record_not_approved_for_retrieval" in codes
    assert "external_api_not_approved" in codes


def test_public_schema_flags_sensitive_values_without_echoing_them(tmp_path):
    item = public_record()
    item["content"] = "Call 13812345678 or mail safe.person@example.org"
    path = tmp_path / "public.jsonl"
    path.write_text(json.dumps(item) + "\n", encoding="utf-8")

    result = validate_jsonl(path)

    report = json.dumps(result)
    assert result["valid"] is False
    assert "possible_cn_mobile" in report
    assert "possible_email" in report
    assert "13812345678" not in report
    assert "safe.person@example.org" not in report
