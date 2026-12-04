"""Phase 3.8 JSONL 资料离线预检工具。

只输出行号和问题代码，不回显数据内容，也不联网。启发式隐私检查不能
证明资料已匿名，也不能证明资料可公开或可交给外部服务处理。
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


REQUIRED_FIELDS = {
    "record_id", "tenant_key", "record_type", "source_id", "source_version",
    "effective_from", "product_scope", "content", "approved_for_rag", "review_status",
}
PUBLIC_REQUIRED_FIELDS = {
    "document_id", "title", "content", "document_type", "source_name",
    "source_url", "source_date", "retrieved_at", "jurisdiction",
    "applicable_platform", "sensitivity", "status",
    "allowed_for_retrieval", "allowed_for_external_api",
}
ALLOWED_RECORD_TYPES = {"policy", "sop", "faq", "resolved_case"}
PUBLIC_DOCUMENT_TYPES = {"official_policy_summary", "official_sop_summary"}
SENSITIVE_KEYS = {
    "name", "customer_name", "phone", "mobile", "email", "address",
    "id_number", "identity_number", "bank_card", "bank_account",
    "payment_id", "password", "token", "api_key", "secret",
}
PATTERNS = {
    "possible_email": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "possible_cn_mobile": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "possible_cn_identity_number": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "possible_bearer_credential": re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{12,}", re.I),
    "possible_api_secret": re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|api[_-]?key\s*[:=]\s*\S+)", re.I),
}


def _walk(value: Any, path: str = "$"):
    if isinstance(value, dict):
        for key, child in value.items():
            yield path, str(key), child
            yield from _walk(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk(child, f"{path}[{index}]")


def validate_jsonl(path: Path) -> dict[str, Any]:
    issues: list[dict[str, int | str]] = []
    seen_record_ids: set[str] = set()
    records = 0
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        return {
            "valid": False, "records": 0,
            "issues": [{"line": 0, "code": "input_unreadable", "field": "file"}],
        }

    for line_number, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        try:
            item = json.loads(raw)
        except json.JSONDecodeError:
            issues.append({"line": line_number, "code": "invalid_json", "field": "line"})
            continue
        if not isinstance(item, dict):
            issues.append({"line": line_number, "code": "record_must_be_object", "field": "line"})
            continue
        records += 1
        public_schema = "document_id" in item or "source_url" in item
        required_fields = PUBLIC_REQUIRED_FIELDS if public_schema else REQUIRED_FIELDS
        for field in sorted(required_fields - item.keys()):
            issues.append({"line": line_number, "code": "required_field_missing", "field": field})
        for field in required_fields & item.keys():
            value = item[field]
            if value is None and field == "source_date" and public_schema:
                continue
            if value is None or value == "" or value == []:
                issues.append({"line": line_number, "code": "required_value_empty", "field": field})
        record_id = item.get("document_id") if public_schema else item.get("record_id")
        identity_field = "document_id" if public_schema else "record_id"
        if isinstance(record_id, str) and record_id:
            if record_id in seen_record_ids:
                issues.append({"line": line_number, "code": "duplicate_record_id", "field": identity_field})
            seen_record_ids.add(record_id)
        if public_schema:
            if item.get("document_type") not in PUBLIC_DOCUMENT_TYPES:
                issues.append({"line": line_number, "code": "public_document_type_not_allowed", "field": "document_type"})
            if item.get("sensitivity") != "public":
                issues.append({"line": line_number, "code": "public_record_not_public", "field": "sensitivity"})
            if item.get("status") != "approved" or item.get("allowed_for_retrieval") is not True:
                issues.append({"line": line_number, "code": "public_record_not_approved_for_retrieval", "field": "status"})
            if item.get("allowed_for_external_api") is not False:
                issues.append({"line": line_number, "code": "external_api_not_approved", "field": "allowed_for_external_api"})
            source_url = item.get("source_url")
            if not isinstance(source_url, str) or not source_url.startswith("https://"):
                issues.append({"line": line_number, "code": "source_url_not_https", "field": "source_url"})
        else:
            if item.get("record_type") not in ALLOWED_RECORD_TYPES:
                issues.append({"line": line_number, "code": "record_type_not_allowed", "field": "record_type"})
            if item.get("approved_for_rag") is not True:
                issues.append({"line": line_number, "code": "record_not_approved_for_rag", "field": "approved_for_rag"})
            if item.get("review_status") != "human_reviewed":
                issues.append({"line": line_number, "code": "record_not_human_reviewed", "field": "review_status"})
        for _parent, key, _value in _walk(item):
            if key.casefold() in SENSITIVE_KEYS:
                issues.append({"line": line_number, "code": "sensitive_field_key", "field": key})
        searchable = json.dumps(item, ensure_ascii=False, sort_keys=True)
        for code, pattern in PATTERNS.items():
            if pattern.search(searchable):
                issues.append({"line": line_number, "code": code, "field": "record"})

    return {
        "valid": records > 0 and not issues,
        "records": records,
        "issue_count": len(issues),
        "issues": issues,
            "privacy_note": "本工具只进行启发式检查；通过不代表已匿名、具备合法处理依据、拥有来源复用权或获准交给外部服务处理。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path, help="本机 JSONL 文件；不会上传")
    args = parser.parse_args()
    report = validate_jsonl(args.jsonl)
    print(f"记录数：{report['records']}；通过：{report['valid']}；问题数：{report.get('issue_count', 0)}")
    for issue in report["issues"]:
        print(f"第 {issue['line']} 行：{issue['code']}（字段：{issue['field']}）")
    print(report["privacy_note"])
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
