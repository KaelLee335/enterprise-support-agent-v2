"""Run the approved real-policy grounding cases against the configured RAG path.

This is an observed evaluation run, not a blind benchmark. Synthetic fixtures are
deliberately excluded; they remain offline unit-test material.
"""

from __future__ import annotations

import json
import argparse
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

from dotenv import load_dotenv
from langchain_core.callbacks import BaseCallbackHandler, UsageMetadataCallbackHandler

from support_agent.config import PROJECT_ROOT, get_settings
from support_agent.rag.answer import CITATION_PATTERN, create_siliconflow_chat_model, generate_answer_from_evidence
from support_agent.rag.retrieval import create_siliconflow_embeddings, open_configured_policy_store, retrieve_policies


DATASET_PATH = PROJECT_ROOT / "data/evaluation/grounding/rag_grounding_claim_cases_v1.json"
OUTPUT_PATH = PROJECT_ROOT / "reports/phase4/grounding_run_v1.json"
REPORT_PATH = PROJECT_ROOT / "reports/phase4/grounding_run_v1.md"
BAD_CASE_PATH = PROJECT_ROOT / "reports/phase4/grounding_bad_cases_v1.md"


class ChatCallCounter(BaseCallbackHandler):
    def __init__(self) -> None:
        self.calls = 0

    def on_chat_model_start(self, serialized, messages, **kwargs):  # noqa: ANN001
        self.calls += 1


def live_cases(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    return [case for case in dataset["cases"] if case["execution_mode"] == "live_retrieval"]


def _retrieval_scores(cases: list[dict[str, Any]], records: list[dict[str, Any]], top_k: int) -> dict[str, Any]:
    by_id = {row["case_id"]: row for row in records}
    answerable = [case for case in cases if case["relevant_document_ids"]]
    hits = []
    recalls = []
    for case in answerable:
        relevant = set(case["relevant_document_ids"])
        returned = set(by_id[case["case_id"]]["retrieved_document_ids"][:top_k])
        overlap = relevant & returned
        hits.append(bool(overlap))
        recalls.append(len(overlap) / len(relevant))
    return {
        "top_k": top_k,
        "answerable_case_count": len(answerable),
        "hit_at_k": sum(hits) / len(hits) if hits else None,
        "macro_recall_at_k": sum(recalls) / len(recalls) if recalls else None,
        "unanswerable_cases_excluded": len(cases) - len(answerable),
        "note": "Document-level diagnostics against reviewed labels; not a statistical benchmark.",
    }


def _percentile(values: list[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * quantile)))
    return round(ordered[index], 3)


def _render_report(result: dict[str, Any]) -> str:
    summary = result["summary"]
    lines = [
        "# Phase 4.2 RAG 证据支撑评估", "",
        f"- 运行时间：`{summary['evaluated_at']}`", f"- 数据集：`{summary['dataset_id']}`；真实政策案例 {summary['case_count']} 条；合成夹具未发送。",
        f"- 检索后端：`{summary['retrieval_backend']}`；Embedding：`{summary['embedding_model']}`（{summary['embedding_dimension']} 维）；聊天模型：`{summary['chat_model']}`。",
        f"- Top-K：{summary['top_k']}；Hit@{summary['top_k']}：{summary['retrieval_metrics']['hit_at_k']:.1%}；Macro Recall@{summary['top_k']}：{summary['retrieval_metrics']['macro_recall_at_k']:.1%}。",
        f"- 检索延迟 ms：平均 {summary['retrieval_latency_ms']['mean']:.1f}，P50 {summary['retrieval_latency_ms']['p50']:.1f}，P95 {summary['retrieval_latency_ms']['p95']:.1f}。单次观察，不是基准测试。",
        f"- Embedding API：{summary['embedding_metrics']['request_count']} 次请求，{summary['embedding_metrics']['failed_request_count']} 次失败，报告 token {summary['embedding_metrics']['total_tokens']}。",
        f"- Chat API：实际模型调用 {summary['chat_api_calls']} 次；报告 token {summary['chat_usage']['input_tokens']} 输入 / {summary['chat_usage']['output_tokens']} 输出 / {summary['chat_usage']['total_tokens']} 合计。未查询账户账单，费用不估算。",
        f"- 引用编号在检索来源内：{summary['citation_source_match_count']}/{summary['case_count']}。这只验证编号来源，不证明附近主张被证据支持。",
        f"- 语义答案正确率：未自动评分；13 条答复均待人工逐主张审核。没有使用 LLM-as-a-Judge。", "",
        "## 逐案例", "",
    ]
    for row in result["records"]:
        evidence = "；".join(f"{item['source_id']}（distance={item['distance']:.4f}）" for item in row["retrieved_documents"])
        lines.extend([
            f"### {row['case_id']} · {row['category']}", "", f"- 问题：{row['question']}",
            f"- 预期相关政策：{', '.join(row['expected_document_ids']) or '无'}",
            f"- 实际召回：{', '.join(row['retrieved_document_ids']) or '无'}",
            f"- 检索证据：{evidence or '无'}", f"- 引用来源编号检查：{'通过' if row['citation_source_check'] else '未通过'}；答案审核：待人工审核。",
            "- 答复：", "", f"> {row['answer']}", "", "- 评测标签和原始证据摘录见 JSON 结果中的 `claim_annotations`。", "",
        ])
    lines.extend([
        "## 局限", "",
        "本次只对 13 条已审核的真实政策问题做了一次观察性运行；这些问题和标注已参与本项目开发，结果不是盲测，也不代表统计显著性。Hit/Recall 按政策文档 ID 计算，不是 chunk 级语义指标。引用编号匹配不能替代主张级证据支持审核。", "",
        "## 需要人工复核", "",
        "请逐条比较答复与检索证据，特别检查条件是否保留、估计是否被说成保证、政策适用范围、处理阶段和未知信息是否被补造。对不支持或矛盾主张，记录人工确认的 Bad Case 类型和原因；本报告不预设根因。", "",
    ])
    return "\n".join(lines)


def _bad_case_candidates(result: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = []
    for row in result["records"]:
        missing = sorted(set(row["expected_document_ids"]) - set(row["retrieved_document_ids"]))
        if missing:
            candidates.append({
                "case_id": row["case_id"], "category": "RETRIEVAL", "question": row["question"],
                "expected_answer": row["expected_answer_points"], "actual_answer": row["answer"],
                "retrieved_documents": row["retrieved_documents"], "missing_expected_documents": missing,
                "possible_cause": "标注的相关政策未全部进入 Top-K；具体是查询表达、检索排序还是标注范围问题，待人工核验。",
                "suggested_direction": "先核对业务标签和召回排序，再决定是否调整查询或索引；本次不改参数。",
                "root_cause_review": "pending_human_review",
            })
        if not row["citation_source_check"]:
            candidates.append({
                "case_id": row["case_id"], "category": "GENERATION", "question": row["question"],
                "expected_answer": row["expected_answer_points"], "actual_answer": row["answer"],
                "retrieved_documents": row["retrieved_documents"], "missing_expected_documents": [],
                "possible_cause": "引用编号缺失或未出现在本次检索来源中。",
                "suggested_direction": "人工核对答复和证据；本次不改 Prompt。",
                "root_cause_review": "pending_human_review",
            })
    return candidates


def _render_bad_cases(result: dict[str, Any]) -> str:
    cases = _bad_case_candidates(result)
    lines = ["# Phase 4.2 Bad Case 候选", "", f"自动筛出的检索/引用候选：{len(cases)} 条。", "",
             "这是规则筛选，不是语义评判。模型答复是否存在无依据主张仍须逐条人工核查；未自动归因或修改系统。", ""]
    if not cases:
        lines.extend(["当前规则筛选未发现检索标签缺失或引用来源不匹配。", ""])
    for row in cases:
        retrieved = "、".join(item["source_id"] for item in row["retrieved_documents"]) or "无"
        lines.extend([
            f"## {row['case_id']} · {row['category']}", "", f"- 问题：{row['question']}",
            f"- 预期答案要点：{'；'.join(row['expected_answer'])}", f"- 实际答复：{row['actual_answer']}",
            f"- 检索来源：{retrieved}", f"- 未召回预期文档：{', '.join(row['missing_expected_documents']) or '无'}",
            f"- 可能原因（待核查）：{row['possible_cause']}", f"- 建议：{row['suggested_direction']}",
            "- 人工根因复核：待处理", "",
        ])
    lines.extend(["## 人工语义复核提醒", "", "所有 13 条实际答复均需比较 claim_annotations、检索全文和答复。引用编号在来源集合内，只代表编号有效；不能证明答复附近的具体主张受到该文档支持。", ""])
    return "\n".join(lines)


def run_evaluation(dataset: dict[str, Any], settings=None) -> dict[str, Any]:
    cases = live_cases(dataset)
    if len(cases) != 13:
        raise ValueError(f"Expected 13 approved live cases, found {len(cases)}; refusing unexpected scope")
    settings = settings or get_settings()
    embeddings = create_siliconflow_embeddings(settings)
    store = open_configured_policy_store(settings=settings, embeddings=embeddings)
    counter = ChatCallCounter()
    usage = UsageMetadataCallbackHandler()
    chat = create_siliconflow_chat_model(settings).with_config({"callbacks": [counter, usage]})
    top_k = settings.rag_top_k
    records: list[dict[str, Any]] = []
    latencies: list[float] = []
    try:
        for case in cases:
            print(f"评估 {case['case_id']}…", flush=True)
            started = time.perf_counter()
            evidence = retrieve_policies(case["question"], store=store, top_k=top_k)
            retrieval_ms = round((time.perf_counter() - started) * 1000, 3)
            latencies.append(retrieval_ms)
            answer_started = time.perf_counter()
            answer = generate_answer_from_evidence(case["question"], evidence=evidence, chat_model=chat)
            answer_ms = round((time.perf_counter() - answer_started) * 1000, 3)
            retrieved_ids = [item.source_id for item in evidence]
            citation_ids = list(dict.fromkeys(CITATION_PATTERN.findall(answer.answer)))
            records.append({
                "case_id": case["case_id"], "category": case["category"], "question": case["question"],
                "expected_behavior": case["expected_behavior"], "expected_answer_points": case["expected_answer_points"],
                "expected_document_ids": case["relevant_document_ids"], "claim_annotations": case["claim_annotations"],
                "retrieved_document_ids": retrieved_ids,
                "retrieved_documents": [
                    {"source_id": item.source_id, "title": item.title, "content": item.content, "distance": item.distance}
                    for item in evidence
                ],
                "answer": answer.answer, "citation_ids": citation_ids,
                "citation_ids_not_in_retrieved_evidence": [item for item in citation_ids if item not in set(retrieved_ids)],
                "citation_source_check": bool(citation_ids) and all(item in set(retrieved_ids) for item in citation_ids),
                "constraint_ids": answer.constraint_ids, "enforced_constraint_ids": answer.enforced_constraint_ids,
                "evidence_conflicts": answer.conflicts_detected,
                "retrieval_latency_ms": retrieval_ms, "answer_latency_ms": answer_ms,
                "semantic_review_status": "pending_human_review", "bad_case_status": "pending_human_review",
            })
        usage_by_model = usage.usage_metadata
        tokens = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        for token_data in usage_by_model.values():
            tokens["input_tokens"] += int(token_data.get("input_tokens", 0))
            tokens["output_tokens"] += int(token_data.get("output_tokens", 0))
            tokens["total_tokens"] += int(token_data.get("total_tokens", 0))
        embedding_metrics = embeddings.metrics_snapshot()
        mean_latency = sum(latencies) / len(latencies)
        summary = {
            "evaluated_at": datetime.now(timezone.utc).isoformat(), "dataset_id": dataset["dataset_id"],
            "dataset_status": "observed_after_real_run", "case_count": len(records), "synthetic_case_count_sent": 0,
            "retrieval_backend": settings.v25_rag_storage_backend, "embedding_model": settings.siliconflow_embedding_model,
            "embedding_dimension": settings.siliconflow_embedding_dimension, "chat_model": settings.siliconflow_chat_model,
            "top_k": top_k, "retrieval_metrics": _retrieval_scores(cases, records, top_k),
            "retrieval_latency_ms": {"mean": round(mean_latency, 3), "p50": median(latencies), "p95": _percentile(latencies, 0.95)},
            "embedding_metrics": embedding_metrics, "chat_api_calls": counter.calls, "chat_usage": tokens,
            "citation_source_match_count": sum(row["citation_source_check"] for row in records),
            "semantic_answer_accuracy": None,
            "bad_case_candidate_count": sum(
                bool(set(row["expected_document_ids"]) - set(row["retrieved_document_ids"]))
                or not row["citation_source_check"] for row in records
            ),
            "cost_note": "未查询账户账单；只有在配置了单价时 Embedding adapter 才能给出估算金额。Chat 成本不估算。",
            "no_business_side_effects": True,
        }
        return {"summary": summary, "records": records,
                "method_note": "实际 SiliconFlow Embedding 检索 + 项目现有 Qwen/ANSWER_PROMPT；不使用 LLM-as-a-Judge；主张级支持和 Bad Case 根因由人工审核。"}
    finally:
        embeddings.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="v1", help="output version suffix; existing reports are never overwritten")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run_id):
        raise SystemExit("run-id may contain only letters, digits, underscore, and hyphen")
    load_dotenv(PROJECT_ROOT / ".env")
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    output_path = OUTPUT_PATH.with_name(f"grounding_run_{args.run_id}.json")
    report_path = REPORT_PATH.with_name(f"grounding_run_{args.run_id}.md")
    bad_case_path = BAD_CASE_PATH.with_name(f"grounding_bad_cases_{args.run_id}.md")
    if any(path.exists() for path in (output_path, report_path, bad_case_path)):
        raise SystemExit(f"Refusing to overwrite an existing report set for run-id {args.run_id}")
    result = run_evaluation(dataset)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(_render_report(result), encoding="utf-8")
    bad_case_path.write_text(_render_bad_cases(result), encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print(f"报告已保存：{report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
