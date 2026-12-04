<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "./api";

const route = useRoute();
const router = useRouter();

const token = ref(localStorage.getItem("demo-token") || "demo-a-local-token");
const role = ref(localStorage.getItem("demo-role") || "requester");
const activeRole = ref(role.value);
const question = ref("");
const loading = ref(false);
const error = ref("");
const conversations = ref({ requester: [], approver: [] });
const messages = ref(conversations.value[role.value] || []);
const pending = ref(null);
const commerceOrderId = ref("2003");
const commerceReason = ref("商品存在质量问题（虚构演示）");
const commerceEligibility = ref(null);
const commerceResult = ref(null);
const checkedOrderId = ref("");
const langfuseReady = ref(false);
const feedbackState = ref({});
const copiedId = ref("");
const lastPrompt = ref("");
const activeThreadId = ref(localStorage.getItem(`chat-thread-${role.value}`) || "");
const activeTicketId = ref("");
const selectedScenario = ref("订单与物流");
const scenarioGroups = [
  { name: "订单与物流", samples: ["我那单 1001 现在是什么状态？", "订单 1001 的快递到哪儿了？", "帮我看看 MockShop 店铺订单 2003"] },
  { name: "退款与退货", samples: ["钱退回来通常要等多久？", "我想申请订单 1001 退款", "定制商品买错了还能退吗？"] },
  { name: "商品质量", samples: ["新买的东西刚到就坏了，该怎么办？", "定制商品有质量问题怎么处理？", "普通商品有质量问题，政策怎么说？"] },
  { name: "售后进度", samples: ["本次提交后会在这里展示申请编号和模拟状态", "历史售后申请进度暂未接入", "需要查询既有售后任务时，请联系人工处理"], pending: true },
  { name: "复杂问题", samples: ["订单 1001 已发货了，退货政策和退款时效分别是什么？", "普通商品和定制商品的质量处理规则一样吗？", "我有两笔订单 1001 和 1002，哪笔先到？"] },
];
const activeSamples = computed(() => scenarioGroups.find((group) => group.name === selectedScenario.value)?.samples || []);
const ready = computed(() => Boolean(token.value.trim()) && !loading.value);
const intentLabels = { order_lookup: "订单查询", logistics_lookup: "物流查询", policy_qa: "政策问答", approval_required: "审批申请", mockshop_order_lookup: "平台订单查询", mockshop_logistics_lookup: "平台物流查询", mockshop_aftersale_check: "售后资格检查", clarify: "需要补充信息", write_request: "安全边界拦截" };
const nodeLabels = { route_request: "识别请求类型", lookup_order: "查询订单", lookup_logistics: "查询物流", lookup_mockshop_order: "查询 MockShop 订单", lookup_mockshop_logistics: "查询 MockShop 物流", check_mockshop_aftersale: "检查售后资格", retrieve_policy: "检索政策证据", generate_policy_answer: "生成政策答复", compose_mockshop_aftersale_guidance: "整理售后建议", prepare_refund_approval: "准备审批任务", wait_for_refund_approval: "等待人工审批", clarify_request: "生成澄清问题", refuse_write_request: "执行安全拒答" };
const eventStatusLabels = { running: "执行中", completed: "完成", paused: "暂停等待", failed: "失败" };

function authHeaders() {
  localStorage.setItem("demo-role", role.value);
  localStorage.setItem("demo-token", token.value.trim());
  return { Authorization: `Bearer ${token.value.trim()}`, "Content-Type": "application/json" };
}

async function refreshObservability() {
  try { const state = await api("/langfuse/status"); langfuseReady.value = state.enabled; }
  catch { langfuseReady.value = false; }
}

async function sendFeedback(runId, label) {
  try {
    await api("/feedback", { method: "POST", body: JSON.stringify({ run_id: runId, label }) });
    feedbackState.value[runId] = label;
  } catch (e) { error.value = e.message; }
}

function syncGlobalIdentity() {
  role.value = localStorage.getItem("demo-role") || "requester";
  selectRole();
}

onMounted(() => { refreshObservability(); if (route.query.ticket_id) restoreTicketConversation(String(route.query.ticket_id)); else restoreConversation(); window.addEventListener("demo-identity-changed", syncGlobalIdentity); });
onUnmounted(() => window.removeEventListener("demo-identity-changed", syncGlobalIdentity));
watch(() => route.query.ticket_id, (ticketId) => {
  if (ticketId) restoreTicketConversation(String(ticketId));
  else activeTicketId.value = "";
});

async function restoreTicketConversation(ticketId) {
  activeTicketId.value = ticketId;
  error.value = "";
  try {
    const ticket = await api(`/tickets/${encodeURIComponent(ticketId)}`);
    activeThreadId.value = ticket.thread_id || "";
    if (ticket.thread_id) {
      try {
        const transcript = await api(`/chat/${encodeURIComponent(ticket.thread_id)}`);
        messages.value = transcript.conversation || [];
        conversations.value[role.value] = messages.value;
        return;
      } catch { /* Ticket messages remain the authorized fallback. */ }
    }
    messages.value = (ticket.messages || []).map((message) => message.sender_role === "agent"
      ? { role: "assistant", data: { answer: message.content, intent: "ticket_message", run_id: message.run_id, ticket_id: ticketId, thread_id: ticket.thread_id } }
      : { role: "user", text: message.content });
    conversations.value[role.value] = messages.value;
  } catch (e) { error.value = `无法打开工单对话：${e.message}`; }
}

async function ask(text = question.value) {
  const prompt = text.trim();
  if (!prompt || !ready.value) return;
  question.value = "";
  lastPrompt.value = prompt;
  error.value = "";
  messages.value.push({ role: "user", text: prompt });
  loading.value = true;
  try {
    const response = await fetch("/api/chat", { method: "POST", headers: authHeaders(), body: JSON.stringify({ question: prompt, ...(activeThreadId.value ? { thread_id: activeThreadId.value } : {}), ...(activeTicketId.value ? { ticket_id: activeTicketId.value } : {}) }) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `请求失败 (${response.status})`);
    messages.value.push({ role: "assistant", data });
    activeThreadId.value = data.thread_id;
    localStorage.setItem(`chat-thread-${role.value}`, data.thread_id);
    if (data.approval_status === "pending" && data.thread_id) pending.value = data;
  } catch (e) {
    error.value = `${e.message}。确认 FastAPI 服务已启动后重试。`;
  } finally {
    loading.value = false;
  }
}

async function retryLast() {
  if (!lastPrompt.value || loading.value) return;
  const failed = [...messages.value].reverse().find((message) => message.role === "user" && message.text === lastPrompt.value);
  if (failed) messages.value.splice(messages.value.lastIndexOf(failed), 1);
  await ask(lastPrompt.value);
}

async function copyId(label, value) {
  if (!value) return;
  try {
    await navigator.clipboard.writeText(value);
    copiedId.value = label;
    window.setTimeout(() => { copiedId.value = ""; }, 1600);
  } catch {
    error.value = "浏览器未允许复制，请手动选择并复制该编号。";
  }
}

async function decide(approved) {
  if (!pending.value) return;
  loading.value = true;
  error.value = "";
  try {
    const response = await fetch(`/api/approvals/${encodeURIComponent(pending.value.thread_id)}/decision`, {
      method: "POST", headers: authHeaders(), body: JSON.stringify({ approved }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `审批请求失败 (${response.status})`);
    const decisionMessage = { role: "assistant", data: { answer: data.answer, intent: "approval", approval_status: data.approval_status, thread_id: data.thread_id } };
    messages.value.push(decisionMessage);
    conversations.value.approver = messages.value;
    const requesterMessage = [...conversations.value.requester].reverse().find(
      (message) => message.role === "assistant" && message.data.thread_id === data.thread_id,
    );
    if (requesterMessage) {
      requesterMessage.data.answer = data.answer;
      requesterMessage.data.approval_status = data.approval_status;
    }
    pending.value = null;
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
}

async function checkAftersaleEligibility() {
  loading.value = true;
  error.value = "";
  commerceEligibility.value = null;
  commerceResult.value = null;
  checkedOrderId.value = "";
  try {
    const response = await fetch(`/api/ecommerce/orders/${encodeURIComponent(commerceOrderId.value)}/aftersale-eligibility?reason=${encodeURIComponent(commerceReason.value)}`, { headers: authHeaders() });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `资格检查失败 (${response.status})`);
    commerceEligibility.value = data;
    checkedOrderId.value = commerceOrderId.value;
  } catch (e) {
    error.value = `${e.message}。仅使用虚构 MockShop 数据。`;
  } finally {
    loading.value = false;
  }
}

async function submitAftersale() {
  if (!["requester", "requester-b", "service"].includes(role.value)) return;
  if (!commerceEligibility.value?.eligible || checkedOrderId.value !== commerceOrderId.value) return;
  loading.value = true;
  error.value = "";
  try {
    const headers = authHeaders();
    const response = await fetch(`/api/ecommerce/orders/${encodeURIComponent(commerceOrderId.value)}/aftersales`, {
      method: "POST", headers,
      body: JSON.stringify({ reason: commerceReason.value, idempotency_key: crypto.randomUUID(), confirmed: true }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `申请失败 (${response.status})`);
    commerceResult.value = data;
  } catch (e) {
    error.value = `${e.message}。仅使用虚构 MockShop 数据。`;
  } finally {
    loading.value = false;
  }
}

function selectRole() {
  if (loading.value) {
    role.value = activeRole.value;
    return;
  }
  conversations.value[activeRole.value] = messages.value;
  activeRole.value = role.value;
  messages.value = conversations.value[activeRole.value] || [];
  // Approval workbench tasks are loaded from the assignee-only approvals API;
  // never carry the requester's in-memory pending object across role changes.
  pending.value = null;
  activeThreadId.value = localStorage.getItem(`chat-thread-${role.value}`) || "";
  token.value = role.value === "approver" ? "demo-a-approver-local-token" : role.value === "requester-b" ? "demo-b-local-token" : role.value === "service" ? "demo-a-service-local-token" : "demo-a-local-token";
  localStorage.setItem("demo-role", role.value);
  localStorage.setItem("demo-token", token.value);
  if (activeTicketId.value) restoreTicketConversation(activeTicketId.value);
  else if (!messages.value.length) restoreConversation();
}

async function restoreConversation() {
  if (!activeThreadId.value) return;
  try {
    const response = await fetch(`/api/chat/${encodeURIComponent(activeThreadId.value)}`, { headers: authHeaders() });
    if (!response.ok) throw new Error("会话不可用");
    const data = await response.json();
    messages.value = data.conversation || [];
    conversations.value[role.value] = messages.value;
    const lastAssistant = [...messages.value].reverse().find((item) => item.role === "assistant");
    pending.value = role.value !== "approver" && lastAssistant?.data?.approval_status === "pending"
      ? lastAssistant.data : null;
  } catch {
    localStorage.removeItem(`chat-thread-${role.value}`);
    activeThreadId.value = "";
  }
}

function startNewConversation() {
  messages.value = [];
  conversations.value[role.value] = messages.value;
  activeThreadId.value = "";
  activeTicketId.value = "";
  if (route.query.ticket_id) router.replace({ path: "/chat" });
  pending.value = null;
  error.value = "";
  localStorage.removeItem(`chat-thread-${role.value}`);
}
</script>

<template>
  <main class="shell">
    <header class="topbar">
      <a class="brand" href="#"><span class="brand-mark">S</span><span>Support<span class="brand-light">Agent</span></span></a>
      <div class="demo-badge"><i></i> 本地演示环境</div>
    </header>

    <section class="hero">
      <div class="eyebrow">ENTERPRISE SUPPORT · V2</div>
      <h1>售后问题，我来帮你一起处理</h1>
      <p>查订单、问售后政策，或者看看申请接下来怎么走。你也可以直接告诉我遇到的情况。</p>
    </section>

    <section class="workspace">
      <div class="chat-panel">
        <div class="panel-heading"><div><strong>对话</strong><span>基于订单数据与政策知识库</span></div><div class="chat-heading-actions"><span class="online"><i></i> API</span><button class="new-chat" @click="startNewConversation">新对话</button></div></div>
        <div class="conversation" aria-live="polite">
          <div v-if="messages.length === 0" class="welcome"><div class="sparkle">✳</div><h2>{{ role === 'approver' ? (pending ? '有一笔待审批任务' : '暂时没有待审批任务') : '你好，有什么售后问题？' }}</h2><p>{{ role === 'approver' ? (pending ? '看看下面的申请信息，再决定是否通过。通过后只会继续演示流程，不会真的退款。' : '分配给你的审批任务会显示在这里。') : '我可以帮你查演示订单、看看政策怎么说；信息不够时会先问清楚。' }}</p><template v-if="role !== 'approver'"><nav class="scenario-tabs" aria-label="业务场景"><button v-for="group in scenarioGroups" :key="group.name" :class="{ active: selectedScenario === group.name }" @click="selectedScenario = group.name">{{ group.name }}</button></nav><div class="suggestions"><button v-for="item in activeSamples" :key="item" :disabled="selectedScenario === '售后进度'" @click="ask(item)">{{ item }}<span v-if="selectedScenario !== '售后进度'">↗</span></button></div><small class="scenario-note">{{ selectedScenario === '售后进度' ? '申请进度查询还没接上；刚提交的演示申请结果可以在这里查看。' : '下面只是几个例子，你也可以直接描述自己的情况。' }}</small></template></div>
          <template v-for="(message, index) in messages" :key="index">
            <div v-if="message.role === 'user'" class="user-message">{{ message.text }}</div>
            <article v-else class="assistant-message"><div class="assistant-avatar">S</div><div class="answer-card"><div class="answer-meta"><strong>处理结果</strong><span>{{ intentLabels[message.data.intent] || message.data.intent }}</span><span v-if="message.data.error" class="intent-error">未完成</span></div><p class="answer-text">{{ message.data.answer }}</p>
              <section v-if="message.data.order || message.data.platform_order || message.data.platform_logistics || message.data.shipment || message.data.aftersale_eligibility" class="chat-result-section"><h4>业务查询结果</h4>
                <div v-if="message.data.order" class="order-card"><div class="order-title">订单 {{ message.data.order.order_id }} <span>{{ message.data.order.status }}</span></div><div>{{ message.data.order.product }} · {{ message.data.order.issue_description || '演示数据' }}</div></div>
                <div v-if="message.data.platform_order" class="order-card"><div class="order-title">MockShop 订单 {{ message.data.platform_order.order_id }} <span>{{ message.data.platform_order.status }}</span></div><div>{{ message.data.platform_order.product_name }} · 店铺 {{ message.data.platform_order.store_id }} · {{ message.data.platform_order.demo_only ? '虚构数据' : '' }}</div></div>
                <div v-if="message.data.platform_logistics" class="order-card"><div class="order-title">平台物流 <span>{{ message.data.platform_logistics.status }}</span></div><div>运单 {{ message.data.platform_logistics.tracking_number || '暂无' }}</div><ul><li v-for="(event, eventIndex) in message.data.platform_logistics.events" :key="eventIndex">{{ event.time }} · {{ event.status }} · {{ event.location }}</li></ul></div>
                <div v-if="message.data.aftersale_eligibility" class="status-line">售后资格：{{ message.data.aftersale_eligibility.eligible ? '符合模拟规则' : '不符合模拟规则' }} · {{ message.data.aftersale_eligibility.explanation }}</div>
                <div v-if="message.data.shipment" class="order-card"><div class="order-title">模拟物流 <span>{{ message.data.shipment.status }}</span></div><div>运单 {{ message.data.shipment.tracking_number }} · {{ message.data.shipment.demo_only ? '虚构数据' : '' }}</div><ul><li v-for="(event, eventIndex) in message.data.shipment.events" :key="eventIndex">{{ event.time }} · {{ event.status }} · {{ event.location }}</li></ul></div>
              </section>
              <section v-if="message.data.evidence?.length || message.data.citations?.length" class="chat-result-section evidence-section"><h4>政策证据 <small>检索到不代表结论已被证据完全证明</small></h4>
                <div v-if="message.data.citations?.length" class="citations">引用来源：<span v-for="cite in message.data.citations" :key="cite">{{ cite }}</span><small v-if="message.data.citations_valid === false">引用编号校验未通过</small></div>
                <details v-if="message.data.evidence?.length" class="evidence"><summary>展开 {{ message.data.evidence.length }} 条检索证据</summary><div v-for="item in message.data.evidence" :key="item.source_id" class="evidence-item"><b>{{ item.source_id }} · {{ item.title }}</b><p>{{ item.content }}</p><small v-if="item.distance != null">检索距离 {{ Number(item.distance).toFixed(4) }} · 用于排序参考</small></div></details>
              </section>
              <div v-if="message.data.approval_status" class="status-line chat-approval-status">审批状态：{{ message.data.approval_status === 'pending' ? '等待审批' : message.data.approval_status === 'approved_demo' ? '演示已批准（未执行退款）' : message.data.approval_status === 'rejected' ? '已拒绝' : message.data.approval_status }}</div>
              <section v-if="message.data.events?.length" class="chat-result-section execution-section"><h4>Agent 执行过程 <small>以下为服务端返回的节点事件，不含模型隐藏推理</small></h4><div class="event-timeline"><div v-for="(event,eventIndex) in message.data.events" :key="`${event.node}-${eventIndex}`" class="event-row"><span class="event-dot" :class="`event-${event.status}`"></span><strong>{{ nodeLabels[event.node] || event.node }}</strong><span class="event-status">{{ eventStatusLabels[event.status] || event.status }}</span><small v-if="event.duration_ms != null">{{ event.duration_ms }} ms</small><small v-if="event.evidence_ids?.length">证据 {{ event.evidence_ids.join('、') }}</small><small v-if="event.error_type">错误 {{ event.error_type }}</small></div></div></section>
              <div class="chat-identifiers"><span v-if="message.data.thread_id"><b>Thread</b><code>{{ message.data.thread_id }}</code><button @click="copyId('thread',message.data.thread_id)">{{ copiedId==='thread'?'已复制':'复制' }}</button></span><span v-if="message.data.run_id"><b>Run</b><code>{{ message.data.run_id }}</code><button @click="copyId('run',message.data.run_id)">{{ copiedId==='run'?'已复制':'复制' }}</button></span><span v-if="message.data.trace_id"><b>Trace</b><code>{{ message.data.trace_id }}</code><button @click="copyId('trace',message.data.trace_id)">{{ copiedId==='trace'?'已复制':'复制' }}</button></span></div>
              <div v-if="message.data.run_id" class="message-feedback"><span>{{feedbackState[message.data.run_id] ? '感谢反馈' : '这条答复对你有帮助吗？'}}</span><template v-if="langfuseReady && !feedbackState[message.data.run_id]"><button @click="sendFeedback(message.data.run_id,'helpful')">有帮助</button><button @click="sendFeedback(message.data.run_id,'incorrect')">答案有误</button><button @click="sendFeedback(message.data.run_id,'unsupported')">缺少依据</button></template><small v-else-if="!langfuseReady">反馈需在后端启用 Langfuse 后记录</small></div>
            </div></article>
          </template>
          <div v-if="loading" class="typing"><i></i><i></i><i></i><span>我看一下，马上回复你…</span></div>
          <div v-if="pending && role === 'approver'" class="approval-box"><strong>待处理演示审批</strong><p>订单 {{ pending.pending_action?.order_id || '—' }} 的退款申请。任务卡仅向审批人显示。</p><div class="order-title">原订单状态：{{ pending.pending_action?.order_status || '—' }} <span>{{ pending.approval_status }}</span></div><button class="approve" :disabled="loading" @click="decide(true)">演示批准</button><button class="reject" :disabled="loading" @click="decide(false)">拒绝</button></div>
        </div>
        <div v-if="error" class="error-banner">{{ error }} <button v-if="lastPrompt" :disabled="loading" @click="retryLast">重试上一条</button></div>
        <form class="composer" @submit.prevent="ask()"><textarea v-model="question" rows="1" maxlength="4000" placeholder="说说你遇到什么问题…" @keydown.enter.exact.prevent="ask()"></textarea><button class="send" :disabled="!question.trim() || loading" aria-label="发送">↑</button><small>按 Enter 发送 · 刷新后可接着最近一次对话继续</small></form>
      </div>

      <aside class="side-panel"><div class="side-card"><div class="side-icon">⌘</div><h3>演示身份</h3><p>固定映射的本地演示身份，不是真实认证。请求人、另一店铺请求人和审批人为虚构用户。</p><label for="role">当前角色</label><select id="role" v-model="role" :disabled="loading" @change="selectRole"><option value="requester">请求人（店铺 A）</option><option value="requester-b">请求人（店铺 B）</option><option value="approver">审批人（店铺 A）</option></select><label for="token">Demo Token</label><input id="token" v-model="token" type="password" autocomplete="off" placeholder="本地演示令牌"/><small>每个角色保留独立对话。待审批任务只向审批人显示。仅发送给当前本地 API。</small><div class="observability-state"><span class="status-dot" :class="langfuseReady?'':'status-dot-muted'"></span>Langfuse {{langfuseReady?'已启用':'未启用'}}</div></div>
        <div class="side-card"><h3>MockShop 售后演示</h3><label for="commerce-order">虚构订单号</label><input id="commerce-order" v-model="commerceOrderId" @input="commerceEligibility = null; checkedOrderId = ''; commerceResult = null" placeholder="例如 2003"/><label for="commerce-reason">申请原因</label><input id="commerce-reason" v-model="commerceReason" maxlength="500" @input="commerceEligibility = null; checkedOrderId = ''; commerceResult = null"/><button class="send" :disabled="loading || role === 'approver'" @click="checkAftersaleEligibility">第一步：检查售后资格</button><div v-if="commerceEligibility" class="status-line">资格：{{ commerceEligibility.eligible ? '符合' : '不符合' }} · {{ commerceEligibility.explanation }}</div><button v-if="commerceEligibility?.eligible" class="approve" :disabled="loading || checkedOrderId !== commerceOrderId || role === 'approver'" @click="submitAftersale">第二步：确认创建演示申请</button><small>申请人身份需要先检查资格，再通过第二个按钮明确确认。结果只记录 pending_demo，不执行退款。</small><div v-if="commerceResult" class="status-line">申请 {{ commerceResult.request_id }} · {{ commerceResult.status }} · {{ commerceResult.message }}</div></div>
        <div class="side-card flow-card"><h3>处理流程</h3><ol><li>确定性规则识别意图</li><li>Adapter 统一订单、物流与资格数据</li><li>后端校验租户、店铺和请求人</li><li>明确确认后创建演示申请</li><li>Webhook 验签、去重并同步状态</li></ol></div><div class="demo-note">演示项目 · 使用虚构数据<br/>不连接真实电商平台或商业物流 API</div></aside>
    </section>
    <footer>Enterprise Support Agent V2 <span>用于学习与本地演示</span></footer>
  </main>
</template>
