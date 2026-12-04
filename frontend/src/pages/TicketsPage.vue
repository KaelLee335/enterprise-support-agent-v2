<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "../api";
import StatusBadge from "../components/StatusBadge.vue";

const router = useRouter();
const tickets = ref([]);
const metrics = ref(null);
const selected = ref(null);
const runs = ref(null);
const statusFilter = ref("");
const subject = ref("");
const customerId = ref("customer-demo-a");
const busy = ref(false);
const error = ref("");
const role = computed(() => localStorage.getItem("demo-role") || "requester");
const canCreate = computed(() => ["requester", "requester-b", "service"].includes(role.value));
const isService = computed(() => role.value === "service");
const linkageByMessage = computed(() => {
  const map = {};
  for (const link of runs.value?.links || []) map[link.message_id] = link.linkage;
  return map;
});
const runCount = computed(() => runs.value?.runs.length || 0);

const LINKAGE_LABELS = {
  linked: "运行已核对",
  foreign_run: "运行属他人",
  missing_run: "运行记录缺失",
  unlinked: "无运行编号",
};

async function loadRuns(ticketId) {
  runs.value = null;
  if (!ticketId) return;
  try { runs.value = await api(`/tickets/${ticketId}/runs`); }
  catch (e) { error.value = e.message; }
}

async function load() {
  busy.value = true;
  error.value = "";
  try {
    const params = new URLSearchParams();
    if (statusFilter.value) params.set("status", statusFilter.value);
    [tickets.value, metrics.value] = await Promise.all([
      api(`/tickets?${params}`), api("/tickets/metrics").catch(() => null),
    ]);
    if (selected.value) {
      const stillVisible = tickets.value.find((item) => item.ticket_id === selected.value.ticket_id);
      selected.value = stillVisible ? await api(`/tickets/${selected.value.ticket_id}`) : null;
      await loadRuns(selected.value?.ticket_id);
    }
  } catch (e) { error.value = e.message; }
  finally { busy.value = false; }
}

async function openTicket(ticket) {
  error.value = "";
  try {
    selected.value = await api(`/tickets/${ticket.ticket_id}`);
    await loadRuns(ticket.ticket_id);
  }
  catch (e) { error.value = e.message; }
}

async function createTicket() {
  if (!subject.value.trim() || busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    const body = { subject: subject.value.trim() };
    if (isService.value) body.customer_id = customerId.value;
    selected.value = await api("/tickets", { method: "POST", body: JSON.stringify(body) });
    subject.value = "";
    await load();
  } catch (e) { error.value = e.message; }
  finally { busy.value = false; }
}

async function changeStatus(status) {
  if (!selected.value) return;
  try {
    selected.value = await api(`/tickets/${selected.value.ticket_id}/status`, {
      method: "PATCH", body: JSON.stringify({ status }),
    });
    await load();
  } catch (e) { error.value = e.message; }
}

function duration(seconds) {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 3600) return `${Math.round(seconds / 60)} 分`;
  if (seconds < 86400) return `${(seconds / 3600).toFixed(1)} 小时`;
  return `${(seconds / 86400).toFixed(1)} 天`;
}

function openConversation() {
  if (!selected.value) return;
  router.push({ path: "/chat", query: { ticket_id: selected.value.ticket_id } });
}

onMounted(() => { load(); window.addEventListener("demo-identity-changed", load); });
onUnmounted(() => window.removeEventListener("demo-identity-changed", load));
</script>

<template>
  <div class="page-stack ticket-workspace">
    <section class="welcome-row">
      <div><div class="eyebrow">CUSTOMER SUPPORT</div><h2>售后工单</h2><p>工单按当前演示身份加载；客户归属、客服授权和审批分配由服务端校验。</p></div>
      <button class="button button-secondary" :disabled="busy" @click="load">↻ 刷新</button>
    </section>
    <section v-if="canCreate" class="content-card ticket-create">
      <div><h3>创建工单</h3><p>创建后可在工单详情中开启绑定的 Agent 对话。</p></div>
      <select v-if="isService" v-model="customerId" aria-label="客户"><option value="customer-demo-a">演示客户 A</option><option value="customer-demo-b">演示客户 A2</option></select>
      <input v-model="subject" maxlength="300" placeholder="简要描述客户问题" @keyup.enter="createTicket">
      <button class="button button-primary" :disabled="busy || !subject.trim()" @click="createTicket">新建工单</button>
    </section>
    <p v-if="error" class="state-card state-error">{{ error }}</p>
    <section v-if="metrics" class="metric-grid">
      <article class="metric-card"><span>可见工单</span><strong>{{ metrics.total }}</strong><small>当前身份范围内 · 未结 {{ metrics.open_age.count }}</small></article>
      <article class="metric-card"><span>平均未结时长</span><strong>{{ duration(metrics.open_age.avg_seconds) }}</strong><small>仅计待处理/处理中/等待客户/等待审批</small></article>
      <article class="metric-card"><span>平均首响时长</span><strong>{{ duration(metrics.first_response.avg_seconds) }}</strong><small>{{ metrics.first_response.answered }} 条已回应工单</small></article>
      <article class="metric-card"><span>未回复工单</span><strong>{{ metrics.first_response.unanswered }}</strong><small>未计入首响均值</small></article>
    </section>
    <p v-if="metrics && metrics.first_response.unmeasurable" class="metric-note"><span class="notice-icon">i</span><div><strong>有回应但无法计时</strong><p>{{ metrics.first_response.unmeasurable }} 条工单缺少客户首条消息，未计入首响均值。</p></div></p>
    <section class="ticket-layout">
      <section class="content-card ticket-queue">
        <div class="section-heading"><div><h3>工单队列</h3><p>{{ tickets.length }} 条当前可见记录</p></div><select v-model="statusFilter" class="approval-filter" @change="load"><option value="">全部状态</option><option value="open">待处理</option><option value="in_progress">处理中</option><option value="waiting_customer">等待客户</option><option value="waiting_approval">等待审批</option><option value="resolved">已解决</option><option value="closed">已关闭</option></select></div>
        <div v-if="busy && !tickets.length" class="state-card">正在加载工单…</div>
        <div v-else-if="!tickets.length" class="empty-state"><span class="empty-mark">▣</span><strong>当前没有可见工单</strong><p>新建工单或切换到有授权数据的演示身份。</p></div>
        <button v-for="ticket in tickets" :key="ticket.ticket_id" class="ticket-row" :class="{ selected: selected?.ticket_id === ticket.ticket_id }" @click="openTicket(ticket)">
          <span class="ticket-row-main"><strong>{{ ticket.subject }}</strong><small>{{ ticket.customer_id }} · 更新于 {{ new Date(ticket.updated_at).toLocaleString() }}</small></span><span class="status-pill">{{ ticket.status }}</span>
        </button>
      </section>
      <section class="content-card ticket-detail">
        <template v-if="selected">
          <div class="section-heading"><div><div class="eyebrow">TICKET · {{ selected.ticket_id.slice(0, 12) }}</div><h3>{{ selected.subject }}</h3><p>客户 {{ selected.customer_id }} · {{ selected.order_id ? `订单 ${selected.order_id}` : "未关联订单" }}</p></div><StatusBadge :status="selected.status" /></div>
          <div class="ticket-actions"><button v-if="selected.thread_id && selected.status !== 'closed'" class="button button-primary" @click="openConversation">继续 Agent 对话</button><select v-if="isService" :value="selected.status" aria-label="工单状态" @change="changeStatus($event.target.value)"><option value="open">待处理</option><option value="in_progress">处理中</option><option value="waiting_customer">等待客户</option><option value="waiting_approval">等待审批</option><option value="resolved">已解决</option><option value="closed">已关闭</option></select></div>
          <p v-if="runs && runs.messages.total" class="run-summary" :class="{ warning: runs.verdict.checked && (!runs.verdict.resolvable || !runs.verdict.openable) }">
            <span v-if="!runs.verdict.checked">运行核对：{{ runs.messages.total }} 条消息均无运行编号，暂无可核对内容</span>
            <span v-else>运行核对：{{ runs.messages.total }} 条消息、{{ runs.messages.with_run }} 条带运行编号、{{ runCount }} 次可查看运行</span>
            <span v-if="runs.missing_run_ids.length" class="run-flag">{{ runs.missing_run_ids.length }} 个编号查不到运行记录（{{ runs.missing_run_ids.join("、") }}）</span>
            <span v-else-if="runs.verdict.checked && runs.foreign_run_ids.length" class="run-flag">其中 {{ runs.foreign_run_ids.length }} 次运行属于其他用户，仅能确认编号存在</span>
          </p>
          <div class="ticket-timeline"><div v-if="!selected.messages?.length" class="empty-state"><strong>暂无消息</strong><p>开启 Agent 对话后，消息和运行编号会记录在这里。</p></div><article v-for="message in selected.messages" :key="message.message_id" class="ticket-message" :class="`sender-${message.sender_role}`"><div><strong>{{ message.sender_role === 'agent' ? 'Support Agent' : message.sender_role === 'service' ? '客服' : '客户' }}</strong><time>{{ new Date(message.created_at).toLocaleString() }}</time></div><p>{{ message.content }}</p><small v-if="message.run_id" class="mono">Run {{ message.run_id }}<span v-if="linkageByMessage[message.message_id]" class="run-badge" :class="`run-${linkageByMessage[message.message_id]}`">{{ LINKAGE_LABELS[linkageByMessage[message.message_id]] }}</span></small></article></div>
          <div class="ticket-footer"><span>Thread {{ selected.thread_id || "尚未启动" }}</span><span>证据与执行事件仍由 Agent 对话页展开</span></div>
        </template>
        <div v-else class="empty-state"><span class="empty-mark">▤</span><strong>选择一条工单</strong><p>查看消息时间线、处理状态和绑定的 Agent 会话。</p></div>
      </section>
    </section>
  </div>
</template>

<style scoped>
.ticket-create { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.ticket-create div { flex:1 1 220px; }.ticket-create h3,.ticket-create p { margin:0 0 5px; }.ticket-create p,.ticket-queue .section-heading p { color:var(--muted); font-size:13px; }
.ticket-create input,.ticket-create select,.ticket-actions select { min-height:40px; border:1px solid var(--line); border-radius:9px; padding:0 11px; background:#fff; color:var(--ink); }
.ticket-layout { display:grid; grid-template-columns:minmax(280px,.85fr) minmax(360px,1.4fr); gap:18px; align-items:start; }
.ticket-queue,.ticket-detail { padding:20px; min-height:440px; }.ticket-row { width:100%; display:flex; justify-content:space-between; align-items:center; gap:12px; text-align:left; border:0; border-top:1px solid var(--line); background:transparent; padding:15px 8px; color:var(--ink); cursor:pointer; }.ticket-row:hover,.ticket-row.selected { background:#f5f7fc; }.ticket-row-main { display:flex; flex-direction:column; gap:5px; min-width:0; }.ticket-row-main strong { overflow:hidden; text-overflow:ellipsis; }.ticket-row-main small,.ticket-footer { color:var(--muted); font-size:12px; }.ticket-actions { display:flex; align-items:center; gap:10px; margin:16px 0; }.ticket-timeline { display:flex; flex-direction:column; gap:12px; max-height:520px; overflow:auto; }.ticket-message { border:1px solid var(--line); border-radius:12px; padding:13px 15px; background:#fafbfe; }.ticket-message.sender-agent { background:#f1f5ff; }.ticket-message>div { display:flex; justify-content:space-between; gap:10px; font-size:13px; }.ticket-message time { color:var(--muted); font-size:11px; }.ticket-message p { white-space:pre-wrap; margin:8px 0; }.ticket-message small { color:var(--muted); }.ticket-footer { display:flex; justify-content:space-between; gap:10px; border-top:1px solid var(--line); margin-top:14px; padding-top:12px; overflow-wrap:anywhere; }
@media(max-width:900px) { .ticket-layout { grid-template-columns:1fr; } .ticket-queue,.ticket-detail { min-height:unset; } }
.run-summary { display:flex; flex-wrap:wrap; gap:8px 14px; align-items:center; margin:0 0 14px; padding:9px 12px; border:1px solid var(--line); border-radius:10px; background:#fafbfe; color:var(--muted); font-size:12px; }
.run-summary.warning { border-color:#f0d3ac; background:#fff8ee; }
.run-flag { color:#9a6516; }
.run-badge { margin-left:8px; padding:1px 7px; border-radius:999px; border:1px solid var(--line); font-size:11px; }
.run-linked { color:#1f7a48; border-color:#bfe3ce; background:#f0faf4; }
.run-foreign_run { color:#8a6a12; border-color:#ecdcae; background:#fdf8e8; }
.run-missing_run { color:#a3321f; border-color:#f0c3ba; background:#fdf0ed; }
</style>
