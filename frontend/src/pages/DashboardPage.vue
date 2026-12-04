<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import { api } from "../api";
import StatusBadge from "../components/StatusBadge.vue";
const data = ref(null); const approvals = ref([]); const error = ref(""); const loading = ref(true);
async function load() { loading.value = true; error.value = ""; try { const isApprover = localStorage.getItem("demo-role") === "approver"; [data.value, approvals.value] = await Promise.all([api("/dashboard"), isApprover ? api("/approvals/history") : Promise.resolve([])]); } catch (e) { error.value = e.message; } finally { loading.value = false; } }
onMounted(() => { load(); window.addEventListener("demo-identity-changed", load); }); onUnmounted(() => window.removeEventListener("demo-identity-changed", load));
</script>

<template>
  <div class="page-stack">
    <section class="welcome-row"><div><div class="eyebrow">OPERATIONS OVERVIEW</div><h2>售后运营概览</h2><p>这里汇总了当前演示账号能查看的客服处理记录。</p></div><button class="button button-secondary" @click="load">↻ 刷新数据</button></section>
    <div v-if="loading" class="state-card">正在读取工作区数据…</div><div v-else-if="error" class="state-card state-error">{{ error }} <button @click="load">重试</button></div>
    <template v-else-if="data">
      <section class="metric-grid">
        <article class="metric-card"><span>Agent 执行</span><strong>{{ data.runs.total }}</strong><small>当前用户 · 当前租户</small></article>
        <article class="metric-card"><span>成功完成</span><strong>{{ data.runs.completed }}</strong><small>来自当前演示运行记录</small></article>
        <article class="metric-card"><span>执行失败</span><strong>{{ data.runs.failed }}</strong><small>仅计已记录失败</small></article>
        <article class="metric-card"><span>待审批</span><strong>{{ data.pending_approvals }}</strong><small>当前审批人被分配的任务</small></article>
      </section>
      <section class="content-card"><div class="section-heading"><div><h3>最近处理记录</h3><p>点进运行与观测页面，可以查看每次处理的详细过程。</p></div><RouterLink class="text-link" to="/observability">查看全部记录 →</RouterLink></div>
        <div v-if="!data.recent_runs.length" class="empty-state"><span class="empty-mark">⌁</span><strong>还没有处理记录</strong><p>去客服对话里试着问一个问题，完成后记录会显示在这里。</p><RouterLink class="button button-primary" to="/chat">开始对话</RouterLink></div>
        <div v-else class="table-wrap"><table><thead><tr><th>运行 ID</th><th>意图</th><th>状态</th><th>开始时间</th></tr></thead><tbody><tr v-for="run in data.recent_runs" :key="run.run_id"><td class="mono">{{ run.run_id.slice(0, 12) }}…</td><td>{{ run.intent || "待路由" }}</td><td><span class="status-pill" :class="`status-${run.status}`">{{ run.status }}</span></td><td>{{ new Date(run.started_at).toLocaleString() }}</td></tr></tbody></table></div>
      </section>
      <section v-if="approvals.length" class="content-card"><div class="section-heading"><div><h3>最近审批</h3><p>仅展示当前审批人被分配的任务。</p></div><RouterLink class="text-link" to="/approvals">打开审批工作台 →</RouterLink></div><div class="table-wrap"><table><thead><tr><th>任务</th><th>订单</th><th>决定</th><th>恢复状态</th><th>更新时间</th></tr></thead><tbody><tr v-for="task in approvals.slice(0,5)" :key="task.task_id"><td class="mono">{{task.task_id.slice(0,12)}}…</td><td>{{task.order_id}}</td><td>{{task.decision||"待处理"}}</td><td><StatusBadge :status="task.resume_status || 'not_started'"/></td><td>{{new Date(task.updated_at).toLocaleString()}}</td></tr></tbody></table></div></section>
      <section class="metric-note"><span class="notice-icon">i</span><div><strong>未采集的指标不会显示估算值</strong><p>平均耗时、Token 用量和最近 Bad Case 尚未持久化到本地数据，因此暂不绘制图表。</p></div></section>
    </template>
  </div>
</template>
