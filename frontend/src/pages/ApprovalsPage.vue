<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import { api } from "../api";
import PageState from "../components/PageState.vue";
import StatusBadge from "../components/StatusBadge.vue";

const tasks = ref([]), history = ref([]), details = ref({}), timelines = ref({});
const comments = ref({}), loading = ref(true), error = ref(""), busy = ref("");
const search = ref(""), historyFilter = ref("all");
const filteredTasks = computed(() => tasks.value.filter((task) => `${task.order_id} ${task.requester_id} ${task.thread_id}`.toLowerCase().includes(search.value.trim().toLowerCase())));
const filteredHistory = computed(() => history.value.filter((task) => {
  const matchesSearch = `${task.order_id} ${task.requester_id} ${task.thread_id} ${task.task_id}`.toLowerCase().includes(search.value.trim().toLowerCase());
  const matchesStatus = historyFilter.value === "all" || (historyFilter.value === "approved" ? task.decision === "approve" : task.decision === "reject");
  return matchesSearch && matchesStatus;
}));

async function load() {
  loading.value = true; error.value = "";
  try { [tasks.value, history.value] = await Promise.all([api("/approvals"), api("/approvals/history")]); }
  catch (e) { error.value = e.message; }
  finally { loading.value = false; }
}

async function showDetails(task) {
  const thread = task.thread_id;
  if (details.value[thread]) { details.value[thread] = null; return; }
  busy.value = thread; error.value = "";
  try {
    const [context, events] = await Promise.all([
      api(`/approvals/${encodeURIComponent(thread)}`),
      api(`/approvals/${encodeURIComponent(thread)}/events`),
    ]);
    details.value[thread] = context;
    timelines.value[thread] = events;
  } catch (e) { error.value = e.message; }
  finally { busy.value = ""; }
}

async function decide(task, approved) {
  const thread = task.thread_id; busy.value = thread; error.value = "";
  try {
    const result = await api(`/approvals/${encodeURIComponent(thread)}/decision`, {
      method: "POST",
      body: JSON.stringify({ approved, comment: comments.value[thread] || "" }),
    });
    const [context, events] = await Promise.all([
      api(`/approvals/${encodeURIComponent(thread)}`),
      api(`/approvals/${encodeURIComponent(thread)}/events`),
    ]);
    details.value[thread] = context;
    timelines.value[thread] = events;
    if (result.resume_status === "failed") error.value = "决定已保存，但 Agent 恢复失败。可在审批历史中重试恢复。";
    await load();
  } catch (e) {
    error.value = e.message;
    // A timeout can happen after the server persisted the decision. Refresh the durable task state.
    try {
      const [context, events] = await Promise.all([
        api(`/approvals/${encodeURIComponent(thread)}`),
        api(`/approvals/${encodeURIComponent(thread)}/events`),
      ]);
      details.value[thread] = context; timelines.value[thread] = events;
      [tasks.value, history.value] = await Promise.all([api("/approvals"), api("/approvals/history")]);
    } catch { /* Keep the original request error visible. */ }
  } finally { busy.value = ""; }
}

const timelineLabel = (event) => ({
  assigned: "分配给审批人", approved: "演示批准", rejected: "已拒绝",
  resume_started: "Agent 恢复已开始", resume_completed: "Agent 恢复完成",
  resume_failed: "Agent 恢复失败，可重试",
}[event.type] || event.type);
async function copyId(value) { try { await navigator.clipboard.writeText(value); } catch { error.value = "无法复制标识；可手动选中复制。"; } }

onMounted(() => { load(); window.addEventListener("demo-identity-changed", load); });
onUnmounted(() => window.removeEventListener("demo-identity-changed", load));
</script>

<template>
  <div class="page-stack">
    <section class="welcome-row"><div><div class="eyebrow">HUMAN IN THE LOOP</div><h2>人工审批中心</h2><p>审批决定会持久记录；批准只允许演示 Agent 继续，不执行退款。</p></div><button class="button button-secondary" @click="load">↻ 刷新</button></section>
    <PageState v-if="loading" kind="loading" title="正在读取审批任务" description="正在向服务端确认当前审批人可见的任务。" />
    <PageState v-else-if="error && !tasks.length && !history.length" kind="error" title="审批数据读取失败" :description="`${error}。请确认当前身份有权访问，或稍后重试。`" action-label="重试" @action="load" />
    <template v-else>
      <p v-if="error" class="inline-error" role="alert">{{ error }}</p>
      <section class="content-card"><div class="section-heading"><div><h3>待处理任务 <span class="count-badge">{{tasks.length}}</span></h3><p>仅显示分配给当前审批人且仍待审批的任务。</p></div><input v-model="search" class="approval-search" type="search" placeholder="搜索订单、请求人或任务标识" aria-label="搜索审批任务" /></div>
        <PageState v-if="!tasks.length" kind="empty" title="当前没有待处理任务" description="新任务会由后端按租户和审批人分配，并在此处显示。" />
        <PageState v-else-if="!filteredTasks.length" kind="empty" title="没有匹配的待处理任务" description="调整搜索词后再试。" />
        <div v-else class="approval-list"><article v-for="task in filteredTasks" :key="task.task_id" class="approval-card"><div class="approval-title"><div><StatusBadge status="pending" label="待审批"/><h4>订单 {{task.order_id}} · 售后演示申请</h4></div><small>{{new Date(task.created_at).toLocaleString()}}</small></div>
          <dl class="approval-meta"><div><dt>请求人</dt><dd>{{task.requester_id}}</dd></div><div><dt>当前审批人</dt><dd>{{task.approver_id}}</dd></div><div><dt>Action ID</dt><dd class="mono">{{task.action_id || task.task_id}} <button class="id-copy" @click="copyId(task.action_id || task.task_id)">复制</button></dd></div><div><dt>Thread ID</dt><dd class="mono">{{task.thread_id}} <button class="id-copy" @click="copyId(task.thread_id)">复制</button></dd></div></dl>
          <button class="text-button" :disabled="busy===task.thread_id" @click="showDetails(task)">{{details[task.thread_id]?'收起任务详情':'查看请求、证据与处理记录'}}</button>
          <div v-if="details[task.thread_id]" class="approval-context">
            <p><b>请求内容</b><br>{{details[task.thread_id].question||'当前快照无请求文本'}}</p>
            <p><b>身份关系</b><br>请求人 {{details[task.thread_id].requester_id||'—'}} · 实际操作人 {{details[task.thread_id].actor_id||'—'}} · 当前审批人 {{details[task.thread_id].approver_id||'—'}}</p>
            <p><b>Agent 当前答复</b><br>{{details[task.thread_id].answer}}</p>
            <p v-if="details[task.thread_id].order"><b>订单状态</b><br>{{details[task.thread_id].order.status}} · {{details[task.thread_id].order.product}}</p>
            <p v-for="(ev, index) in details[task.thread_id].evidence||[]" :key="`${ev.source_id}-${index}`"><b>{{ev.source_id}} · {{ev.title}}</b><small v-if="ev.distance !== undefined"> · 检索距离 {{Number(ev.distance).toFixed(3)}}（仅用于排序参考）</small><br>{{ev.content}}</p>
            <div class="workbench-identifiers"><span>Run ID <code>{{details[task.thread_id].run_id || "—"}}</code><button v-if="details[task.thread_id].run_id" class="id-copy" @click="copyId(details[task.thread_id].run_id)">复制</button></span><span>Trace ID <code>{{details[task.thread_id].trace_id || "—"}}</code><button v-if="details[task.thread_id].trace_id" class="id-copy" @click="copyId(details[task.thread_id].trace_id)">复制</button></span><span>恢复状态 <StatusBadge :status="details[task.thread_id].resume_status || 'not_started'" /></span></div>
            <ol class="approval-timeline"><li v-for="event in timelines[task.thread_id]||[]" :key="event.id"><b>{{timelineLabel(event)}}</b><time>{{new Date(event.created_at).toLocaleString()}}</time><small v-if="event.details?.comment">审批意见：{{event.details.comment}}</small><small v-if="event.details?.error_type">错误类别：{{event.details.error_type}}</small></li></ol>
          </div>
          <label class="approval-comment">审批意见 <span>选填，最多 1000 字</span><textarea v-model="comments[task.thread_id]" maxlength="1000" rows="2" placeholder="填写决定依据或交接说明；内容会进入任务审计记录。" /></label>
          <p class="muted">审批决定由后端重新校验任务分配。批准只记录为演示状态，不执行退款。</p><div class="button-row"><button class="button button-primary" :disabled="busy===task.thread_id" @click="decide(task,true)">{{busy===task.thread_id?'处理中…':'演示批准'}}</button><button class="button button-danger" :disabled="busy===task.thread_id" @click="decide(task,false)">拒绝</button></div>
        </article></div>
      </section>
      <section class="content-card"><div class="section-heading"><div><h3>本人审批历史</h3><p>记录决定和 Agent 恢复状态；恢复失败时可安全重试原决定。</p></div><select v-model="historyFilter" class="approval-filter" aria-label="按决定筛选历史"><option value="all">全部历史</option><option value="approved">已批准</option><option value="rejected">已拒绝</option></select></div><PageState v-if="!history.length" kind="empty" title="暂无审批历史" description="已完成决定的分配任务会保留在这里。"/><PageState v-else-if="!filteredHistory.length" kind="empty" title="没有匹配的审批记录" description="调整搜索词或状态筛选后再试。"/><div v-else class="table-wrap"><table><thead><tr><th>任务</th><th>订单</th><th>状态</th><th>决定</th><th>恢复状态</th><th>更新时间</th><th>操作</th></tr></thead><tbody><tr v-for="t in filteredHistory" :key="t.task_id"><td class="mono">{{(t.action_id||t.task_id).slice(0,12)}}…</td><td>{{t.order_id}}</td><td><StatusBadge :status="t.status"/></td><td>{{t.decision || "—"}}</td><td><StatusBadge :status="t.resume_status || 'not_started'"/></td><td>{{new Date(t.updated_at).toLocaleString()}}</td><td><button v-if="t.decision && t.resume_status !== 'completed'" class="text-button" :disabled="busy===t.thread_id" @click="decide(t,t.decision==='approve')">重试恢复</button><button v-else class="text-button" :disabled="busy===t.thread_id" @click="showDetails(t)">{{details[t.thread_id]?'收起详情':'查看审计'}}</button></td></tr></tbody></table></div></section>
    </template>
  </div>
</template>
