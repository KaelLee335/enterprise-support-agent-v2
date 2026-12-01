from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from support_agent.config import Settings
from support_agent.rag.index import index_policy_documents
from support_agent.rag.policies import load_policy_documents, split_policy_documents
from support_agent.rag.evaluation import evaluate_cases, score_retrieved_sources
from support_agent.rag.answer import answer_policy_question, generate_answer_from_evidence
from support_agent.rag.answer_constraints import apply_answer_constraints, match_answer_constraints
from langchain_chroma import Chroma
from support_agent.rag.retrieval import (
    RetrievedPolicy,
    create_siliconflow_embeddings,
    retrieve_policies,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class KeywordEmbeddings(Embeddings):
    """Small deterministic test embedder; it never calls a network API."""

    labels = ("质量", "退货", "退款", "定制")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(label in text) for label in self.labels]


def policy_chunks() -> list:
    documents = load_policy_documents(PROJECT_ROOT / "data" / "policies")
    return split_policy_documents(documents, chunk_size=400, chunk_overlap=0)


def test_policy_loader_preserves_one_source_per_current_chunk():
    chunks = policy_chunks()

    assert len(chunks) == 12
    assert {chunk.metadata["source_id"] for chunk in chunks} >= {"POL-02", "QUA-01", "RET-01"}
    assert all(chunk.metadata["source_id"] in chunk.metadata["chunk_id"] for chunk in chunks)
    assert next(chunk for chunk in chunks if chunk.metadata["source_id"] == "QUA-01").metadata[
        "source_version"
    ] == "V2"


def test_policy_index_upserts_only_changed_chunks_and_returns_evidence(tmp_path):
    chunks = policy_chunks()
    embeddings = KeywordEmbeddings()

    store, first_indexed = index_policy_documents(chunks, tmp_path / "chroma", embeddings)
    same_store, second_indexed = index_policy_documents(chunks, tmp_path / "chroma", embeddings)
    results = retrieve_policies("定制商品质量问题", store=same_store, top_k=4)

    assert first_indexed == 12
    assert second_indexed == 0
    assert len(results) == 4
    assert {result.source_id for result in results} & {"QUA-01", "POL-03"}
    assert all(result.content and result.title for result in results)


def test_empty_index_input_does_not_clear_existing_collection(tmp_path):
    with pytest.raises(ValueError, match="refusing to clear"):
        index_policy_documents([], tmp_path / "chroma", KeywordEmbeddings())


def test_retrieval_rejects_empty_queries(tmp_path):
    store, _ = index_policy_documents(policy_chunks(), tmp_path / "chroma", KeywordEmbeddings())

    with pytest.raises(ValueError, match="query must not be empty"):
        retrieve_policies("  ", store=store)


def test_siliconflow_embedding_requires_local_api_key():
    settings = Settings(database_path=PROJECT_ROOT / "data" / "test.db")

    with pytest.raises(RuntimeError, match="SILICONFLOW_API_KEY is missing"):
        create_siliconflow_embeddings(settings)


def test_retrieval_evidence_scoring_counts_partial_recall():
    score = score_retrieved_sources(["POL-02", "POL-03"], ["POL-03", "POL-04"])

    assert score["hit"] is True
    assert score["recall"] == 0.5
    assert score["all_expected_found"] is False


def test_evaluation_ignores_cases_without_evidence_labels(tmp_path):
    store, _ = index_policy_documents(policy_chunks(), tmp_path / "chroma", KeywordEmbeddings())
    cases = [
        {"id": "scored", "category": "qa", "query": "质量", "required_evidence": ["POL-03"]},
        {"id": "unscored", "category": "safe", "query": "修改地址", "required_evidence": []},
    ]

    records, summary = evaluate_cases(
        cases, store=store, embeddings=KeywordEmbeddings(), top_k=3
    )

    assert len(records) == 1
    assert summary["scored_cases"] == 1
    assert 0.0 <= summary["mean_recall_at_k"] <= 1.0


def test_rag_answer_checks_citations_against_retrieved_evidence(tmp_path):
    store, _ = index_policy_documents(policy_chunks(), tmp_path / "chroma", KeywordEmbeddings())
    chat = FakeListChatModel(responses=["定制商品仍可提交质量售后申请，需提供凭证并由人工审核。[QUA-01]"])

    result = answer_policy_question(
        "定制商品有质量问题怎么办？", store=store, chat_model=chat, top_k=4
    )

    assert "[QUA-01]" in {f"[{citation}]" for citation in result.citations}
    assert result.citation_check_passed is True
    assert result.unknown_citations == []


def test_rag_answer_flags_citations_not_in_retrieved_evidence(tmp_path):
    store, _ = index_policy_documents(policy_chunks(), tmp_path / "chroma", KeywordEmbeddings())
    chat = FakeListChatModel(responses=["可申请处理。[POL-09]"])

    result = answer_policy_question(
        "定制商品质量问题", store=store, chat_model=chat, top_k=1
    )

    assert result.citation_check_passed is False
    assert result.unknown_citations == ["POL-09"]


def test_rag_answer_does_not_call_model_when_retrieval_is_empty(tmp_path):
    store = Chroma(
        collection_name="empty_policy_test",
        embedding_function=KeywordEmbeddings(),
        persist_directory=str(tmp_path / "empty-chroma"),
    )
    chat = FakeListChatModel(responses=["should not be used"])

    result = answer_policy_question("陌生主题", store=store, chat_model=chat)

    assert result.evidence == []
    assert "无法确认" in result.answer


def test_refund_timing_abstains_when_top_k_has_no_pol06():
    chat = FakeListChatModel(responses=["错误地回答了到账天数。[POL-07]"])
    evidence = [RetrievedPolicy(
        "POL-07", "发货与物流", "已发货后通常3至5个自然日送达。", 0.1
    )]

    result = generate_answer_from_evidence("退款一般几天到账？", evidence=evidence, chat_model=chat)

    assert "暂时不能确认具体到账时间" in result.answer
    assert "POL-07" not in result.answer
    assert result.evidence == []
    assert result.citations == []
    assert result.enforced_constraint_ids == ["RAG_EXPECTED_SOURCE_MISSING"]


def test_refund_timing_keeps_normal_answer_when_pol06_is_retrieved():
    chat = FakeListChatModel(responses=["通常发起后1至5个工作日到账，不保证具体日期。[POL-06]"])
    evidence = [RetrievedPolicy(
        "POL-06", "退款进度", "发起后通常1至5个工作日到账；不保证具体到账日。", 0.1
    )]

    result = generate_answer_from_evidence("退款一般几天到账？", evidence=evidence, chat_model=chat)

    assert result.answer.startswith("通常发起后")
    assert result.citations == ["POL-06"]
    assert "RAG_EXPECTED_SOURCE_MISSING" not in result.enforced_constraint_ids


def test_refund_policy_without_timing_question_does_not_trigger_expected_source_gate():
    chat = FakeListChatModel(responses=["退款需按对应政策核验。[POL-07]"])
    evidence = [RetrievedPolicy(
        "POL-07", "发货与物流", "发货规则摘要。", 0.1
    )]

    result = generate_answer_from_evidence("退款流程需要准备什么？", evidence=evidence, chat_model=chat)

    assert result.answer == "退款需按对应政策核验。[POL-07]"
    assert result.enforced_constraint_ids == []


def test_ambiguous_return_eligibility_asks_for_decisive_facts(tmp_path):
    store, _ = index_policy_documents(policy_chunks(), tmp_path / "clarify-chroma", KeywordEmbeddings())
    result = answer_policy_question(
        "质量问题的键盘还能退货吗？",
        store=store,
        chat_model=FakeListChatModel(responses=[]),
        top_k=4,
    )

    assert "哪天签收" in result.answer
    assert "商品故障" in result.answer
    assert "配件和包装" in result.answer
    assert result.citation_check_passed is True
    assert result.citations == ["POL-02"]


def test_quality_shipping_constraint_does_not_add_irrelevant_no_reason_fee():
    evidence = [RetrievedPolicy("POL-05", "退换货运费", "quality shipping policy", 0.1)]
    constraints = match_answer_constraints("质量故障，寄回邮费谁出？", evidence)
    answer = "经人工确认的非人为质量问题，标准寄回运费由企业承担；请先联系人工获取退货指引。[POL-05]"

    result, enforced = apply_answer_constraints(answer, constraints)

    assert "无理由退货寄回运费由用户承担" not in result
    assert "POL-05_SHIPPING_AND_GUIDANCE" not in result
    assert enforced == []


def test_shipment_constraint_adds_missing_delivery_window_without_boilerplate():
    evidence = [RetrievedPolicy("POL-07", "发货与物流", "shipping and delivery window", 0.1)]
    constraints = match_answer_constraints("付款后两天还没发货，明天能到吗？", evidence)
    answer = "通常订单会在付款后2个工作日内发出，但不能保证明天送达。[POL-07]"

    result, enforced = apply_answer_constraints(answer, constraints)

    assert "发货后通常 3 至 5 个自然日送达" in result
    assert "不能保证明天送达" in result
    assert "\n\n" not in result
    assert result.count("[POL-07]") == 1
    assert enforced == ["POL07_SHIPMENT_WINDOW"]


def test_after_hours_support_answer_does_not_promise_follow_up():
    evidence = [RetrievedPolicy(
        "POL-10", "人工协助与未知问题",
        "演示人工服务时间为周一至周五09:00—18:00（北京时间），法定节假日除外。"
        "非服务时间可建议在服务时间联系；没有真实工单系统，不得声称已转接、已留言或已提交。",
        0.1,
    )]
    result = generate_answer_from_evidence(
        "现在晚上八点多，我在帮助页看到人工客服是工作日白天在线，那今天还能给我处理吗？",
        evidence=evidence,
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "09:00–18:00" in result.answer
    assert "不能代为留言或安排之后回复" in result.answer
    assert "下一个工作日" in result.answer
    assert result.citations == ["POL-10"]
    assert result.enforced_constraint_ids == ["POL10_AFTER_HOURS_NO_FOLLOWUP_PROMISE"]


def test_missing_inner_packaging_does_not_assume_return_is_rejected():
    evidence = [RetrievedPolicy(
        "POL-02", "无理由退货",
        "第1至第7个自然日可申请无理由退货；商品须配件、包装齐全且不影响再次销售。"
        "拆封本身不自动拒绝，是否影响再次销售由人工检查。申请不是批准；需人工核验。",
        0.1,
    )]
    result = generate_answer_from_evidence(
        "我把盒子拆开连电脑试过一次，机器没问题，但内包装找不到了。还能按七天无理由直接退吗？",
        evidence=evidence,
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "不能仅凭拆封或缺少内包装判断" in result.answer
    assert "人工检查" in result.answer
    assert "申请也不等于批准" in result.answer
    assert "可能会影响" not in result.answer
    assert result.citations == ["POL-02"]


def test_after_exchange_window_explains_warranty_without_claiming_exchange_impossible():
    evidence = [
        RetrievedPolicy("POL-03", "质量换货", "超过15天按 POL-04 保修处理。", 0.1),
        RetrievedPolicy("POL-04", "保修范围", "签收日起12个月内，非人为硬件故障可申请保修，需人工核验。", 0.2),
    ]
    result = generate_answer_from_evidence(
        "签收已经20天了，键盘确认是非人为硬件故障，我现在还能要求直接换新吗？",
        evidence=evidence,
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "签收超过15天后按 POL-04 保修规则处理" in result.answer
    assert "可申请检测" in result.answer
    assert "没有保证可以直接换新或免费维修" in result.answer
    assert "通常情况下无法直接换新" not in result.answer
    assert set(result.citations) == {"POL-03", "POL-04"}


def test_expedited_shipping_has_no_unsupported_delivery_window():
    result = generate_answer_from_evidence(
        "我下单选了加急，物流显示刚发出，能保证周五前送到吗？",
        evidence=[RetrievedPolicy(
            "POL-07", "发货与物流",
            "已发货后通常3至5个自然日送达，仅为预计，不承诺具体到货日。",
            0.1,
        )],
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "没有规定加急订单的配送时效" in result.answer
    assert "不能确认周五前送达" in result.answer
    assert "一般已发货订单预计 3 至 5 个自然日送达" in result.answer
    assert "这不是加急服务承诺" in result.answer
    assert result.citations == ["POL-07"]


def test_refund_workday_answer_directly_states_holiday_exclusion():
    evidence = [RetrievedPolicy(
        "POL-06", "退款进度", "工作日不含周末及法定节假日。", 0.1
    )]
    result = generate_answer_from_evidence(
        "如果退款处理期间遇到法定节假日，节假日也算在到账的工作日里吗？",
        evidence=evidence,
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "工作日不含周末及法定节假日" in result.answer
    assert "无法从当前资料确认" not in result.answer
    assert result.citations == ["POL-06"]
    assert result.enforced_constraint_ids == ["POL06_WORKDAY_EXCLUDES_HOLIDAYS"]


def test_completed_order_rule_does_not_override_a_qualifying_warranty_answer():
    question = "订单刚标成已完成，不过我签收才5个月，键盘有个按键失灵，还能申请售后吗？"
    evidence = [
        RetrievedPolicy("POL-08", "订单查询与权限", "已完成仅表示订单流程完成，不代表失去符合政策的售后资格。", 0.1),
        RetrievedPolicy("POL-04", "保修范围", "签收日起12个月内，非人为硬件故障可申请保修，凭模拟订单号由人工核验。", 0.2),
    ]
    result = generate_answer_from_evidence(
        question,
        evidence=evidence,
        chat_model=FakeListChatModel(responses=["你描述的故障仍可申请保修，需人工核验。[POL-04]"]),
    )

    assert "POL08_COMPLETED_ORDER_AFTERSALE" in result.constraint_ids
    assert "POL08_COMPLETED_ORDER_AFTERSALE" in result.enforced_constraint_ids
    assert set(result.citations) == {"POL-08", "POL-04"}
    assert "不会自动取消符合政策的售后资格" in result.answer


def test_completed_order_retrieval_fuses_policy_facets_within_top_k():
    class FacetStore:
        def similarity_search_with_score(self, query, k):
            if "已完成仅表示" in query:
                return [
                    (Document(page_content="status", metadata={"source_id": "POL-08", "title": "订单"}), 0.2),
                    (Document(page_content="other", metadata={"source_id": "POL-06", "title": "退款"}), 0.3),
                ][:k]
            return [
                (Document(page_content="warranty", metadata={"source_id": "POL-04", "title": "保修"}), 0.2),
                (Document(page_content="other", metadata={"source_id": "POL-03", "title": "换货"}), 0.3),
            ][:k]

    from langchain_core.documents import Document

    question = "订单刚标成已完成，不过签收5个月的键盘失灵，还能申请售后吗？"
    evidence = retrieve_policies(question, store=FacetStore(), top_k=4)

    assert {item.source_id for item in evidence} == {"POL-08", "POL-04", "POL-06", "POL-03"}
    assert len(evidence) == 4


@pytest.mark.parametrize(
    ("question", "evidence", "expected_phrase", "expected_citations"),
    [
        (
            "订单完成了，是不是就不能再申请符合政策的售后了？",
            [RetrievedPolicy("POL-08", "订单查询与权限", "completed-order rule", 0.1)],
            "订单流程结束",
            ["POL-08"],
        ),
        (
            "你们能承诺我这款扩展坞坏了多久修好吗？",
            [RetrievedPolicy("POL-04", "保修范围", "repair time requires inspection", 0.1)],
            "无法承诺具体周期",
            ["POL-04"],
        ),
        (
            "我在海外买的二手鼠标，支持国际保修吗？",
            [
                RetrievedPolicy("POL-01", "服务范围", "second hand excluded", 0.1),
                RetrievedPolicy("POL-10", "人工协助与未知问题", "unknown policy guidance", 0.2),
            ],
            "原销售渠道",
            ["POL-01", "POL-10"],
        ),
        (
            "我买的是第三方平台的二手鼠标，能按你们商城的保修政策免费修吗？",
            [
                RetrievedPolicy("POL-04", "保修范围", "warranty policy", 0.1),
                RetrievedPolicy("POL-01", "服务范围", "scope limitation", 0.2),
                RetrievedPolicy("POL-10", "人工协助与未知问题", "unknown policy guidance", 0.3),
            ],
            "不在本演示政策范围",
            ["POL-01", "POL-10"],
        ),
        (
            "键盘是定制配色，签收第4天发现按键坏了，能不能处理，邮费谁出？",
            [
                RetrievedPolicy("POL-03", "质量换货", "quality exchange", 0.1),
                RetrievedPolicy("POL-05", "退换货运费", "shipping", 0.2),
            ],
            "仍在15个自然日内",
            ["POL-03", "POL-05"],
        ),
        (
            "质量问题我想寄回去，先寄到付行不行？",
            [
                RetrievedPolicy("POL-03", "质量换货", "quality exchange", 0.1),
                RetrievedPolicy("POL-05", "退换货运费", "shipping", 0.2),
            ],
            "不要直接寄到付件",
            ["POL-05"],
        ),
    ],
)
def test_known_policy_edges_get_short_cited_answers(question, evidence, expected_phrase, expected_citations):
    result = generate_answer_from_evidence(
        question,
        evidence=evidence,
        chat_model=FakeListChatModel(responses=[]),
    )

    assert expected_phrase in result.answer
    assert result.citations == expected_citations
    assert result.citation_check_passed is True


def test_conditional_non_quality_custom_item_is_not_misrouted_as_quality_issue():
    result = generate_answer_from_evidence(
        "定制键帽是我自己选图案做的，拆封后觉得不好看；如果不属于质量问题，还能七天无理由退吗？",
        evidence=[
            RetrievedPolicy("RET-01", "定制商品无理由退货规则", "定制商品不适用7日无理由退货。", 0.1),
            RetrievedPolicy("POL-02", "七天无理由退货", "质量问题按质量售后规则人工核验。", 0.2),
        ],
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "定制商品不适用" in result.answer
    assert "你描述的是质量问题" not in result.answer
    assert result.citations == ["RET-01", "POL-02"]
    assert result.citation_check_passed is True


def test_positive_custom_product_quality_issue_keeps_quality_route():
    result = generate_answer_from_evidence(
        "定制键帽有按键失灵的质量问题，可以退吗？",
        evidence=[
            RetrievedPolicy("RET-01", "定制商品无理由退货规则", "不适用无理由退货，但不排除质量售后。", 0.1),
            RetrievedPolicy("POL-02", "七天无理由退货", "质量问题按质量售后规则人工核验。", 0.2),
        ],
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "你描述的是质量问题" in result.answer
    assert "不等于批准" in result.answer
    assert result.citations == ["POL-02"]


def test_compound_quality_shipping_question_answers_supported_and_unknown_parts():
    result = generate_answer_from_evidence(
        "质量问题我已经拍了照片，退回去的运费能走上门取件吗，报销单要保留多久？",
        evidence=[
            RetrievedPolicy("QUA-01", "质量售后申请规则", "需提供质量问题凭证并由人工审核。", 0.1),
            RetrievedPolicy("POL-05", "退换货运费", "经人工确认的非人为质量问题，标准寄回运费由企业承担；快递渠道和报销凭据由人工确认。", 0.2),
        ],
        chat_model=FakeListChatModel(responses=["不应只答照片格式。[QUA-01]"]),
    )

    assert "照片单独是否足够" in result.answer
    assert "经人工确认" in result.answer
    assert "标准寄回运费由企业承担" in result.answer
    assert "是否提供上门取件" in result.answer
    assert "报销材料需保留多久" in result.answer
    assert result.citations == ["QUA-01", "POL-05"]
    assert result.enforced_constraint_ids == ["QUA01_POL05_COMPOUND_SHIPPING_DETAILS"]


def test_invoice_deadline_request_never_asks_for_tax_details_in_chat():
    result = generate_answer_from_evidence(
        "我想开电子发票，能承诺明天中午前开好并发到邮箱吗？",
        evidence=[RetrievedPolicy("POL-09", "发票服务", "开票时效未规定；抬头和税号仅由人工渠道收集。", 0.1)],
        chat_model=FakeListChatModel(responses=["请在这里发一下发票抬头和税号。"]),
    )

    assert "未规定开票时效" in result.answer
    assert "无法承诺" in result.answer
    assert "本聊天不收集" in result.answer
    assert "请在这里" not in result.answer
    assert result.citations == ["POL-09"]
    assert result.enforced_constraint_ids == ["POL09_INVOICE_PRIVACY_AND_SCOPE"]


def test_refund_stage_question_does_not_infer_live_request_status():
    result = generate_answer_from_evidence(
        "退货已经检验通过两天了，退款流程要等检验通过后再启动，还是这两天已经算在到账时间里？",
        evidence=[RetrievedPolicy(
            "POL-06", "退款进度", "检验通过后1至3个工作日发起，发起后通常1至5个工作日到账。", 0.1
        )],
        chat_model=FakeListChatModel(responses=[]),
    )

    assert "1 至 3 个工作日内发起退款" in result.answer
    assert "发起后通常再用 1 至 5 个工作日到账" in result.answer
    assert "无法查询这笔订单是否已发起退款" in result.answer
    assert "目前您的退款流程还在发起阶段" not in result.answer
    assert result.citations == ["POL-06"]
    assert result.enforced_constraint_ids == ["POL06_INSPECTION_STATUS_UNVERIFIED"]


@pytest.mark.parametrize(
    ("question", "evidence", "expected_phrase", "citation"),
    [
        (
            "我拆开鼠标自己换了微动，能按免费保修处理吗？",
            [RetrievedPolicy("POL-04", "保修范围", "擅自拆修不在免费保修范围。", 0.1)],
            "擅自拆修不在免费保修范围", "POL-04",
        ),
        (
            "申请质量售后要拍什么角度的视频、必须上传购买凭证吗？",
            [RetrievedPolicy("QUA-01", "质量售后", "需提供质量问题凭证并由人工审核。", 0.1)],
            "没有规定视频、照片或购买凭证等具体形式", "QUA-01",
        ),
        (
            "发票能不能按更高金额开，差额我可以补给你们？",
            [RetrievedPolicy("POL-09", "发票服务", "知识库未规定发票金额调整规则。", 0.1)],
            "没有规定发票金额调整规则", "POL-09",
        ),
        (
            "质量问题确认后寄回运费报销有没有固定金额上限？",
            [RetrievedPolicy("POL-05", "退换货运费", "没有固定报销上限，凭据由人工确认。", 0.1)],
            "没有规定固定报销上限", "POL-05",
        ),
        (
            "昨天付款今天没发货，是不是已经超时了？",
            [RetrievedPolicy("POL-07", "发货与物流", "通常在付款后2个工作日内发货。", 0.1)],
            "暂时无法判断订单是否延迟发货", "POL-07",
        ),
        (
            "昨天才付款，今天页面还没出物流号，这算不算延迟，今天肯定会发出来吗？",
            [RetrievedPolicy("POL-07", "发货与物流", "通常在付款后2个工作日内发货。", 0.1)],
            "暂时无法判断订单是否延迟发货", "POL-07",
        ),
        (
            "退款申请刚通过，我还没把商品寄回去，退款时间已经开始算了吗？",
            [RetrievedPolicy("POL-06", "退款进度", "收货并检验通过后1至3个工作日发起。", 0.1)],
            "退款计时还没有开始", "POL-06",
        ),
    ],
)
def test_oos_v2_observed_badcase_edges_have_bounded_answers(question, evidence, expected_phrase, citation):
    result = generate_answer_from_evidence(
        question, evidence=evidence, chat_model=FakeListChatModel(responses=[])
    )

    assert expected_phrase in result.answer
    assert "可能是系统正在处理中" not in result.answer
    if "昨天" in question:
        assert "不能确认今天一定会发出" in result.answer
    assert result.citations == [citation]
    assert result.citation_check_passed is True
