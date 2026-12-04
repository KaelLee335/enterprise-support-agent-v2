<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import { api } from "../api";
import PageState from "../components/PageState.vue";
import StatusBadge from "../components/StatusBadge.vue";

const runs = ref([]), status = ref(null), selected = ref(null), loading = ref(true), detailLoading = ref(false), error = ref("");
async function load() {
  loading.value = true; error.value = "";
  try { [runs.value, status.value] = await Promise.all([api("/agent-runs?limit=50"), api("/langfuse/status")]); }
  catch (e) { error.value = e.message; }
  finally { loading.value = false; }
}
async function showRun(run) {
  detailLoading.value = true; error.value = "";
  try { selected.value = await api(`/agent-runs/${encodeURIComponent(run.run_id)}`); }
  catch (e) { error.value = e.message; }
  finally { detailLoading.value = false; }
}
async function copy(value) { try { await navigator.clipboard.writeText(value); } catch { error.value = "复制失败，请手动选择标识。"; } }
onMounted(() => { load(); window.addEventListener("demo-identity-changed", load); });
onUnmounted(() => window.removeEventListener("demo-identity-changed", load));
</script>

<template>
  <div class="page-stack">
    <section class="welcome-row"><div><div class="eyebrow">TRACE OBSERVABILITY</div><h2>运行与可观测性</h2><p>本地 Agent Run 与 Langfuse Trace 分开展示；两者通过 Trace ID 关联，但不是同一条记录。</p></div><button class="button button-secondary" @click="load">↻ 刷新</button></section>
    <PageState v-if="loading" kind="loading" title="正在读取运行记录" description="正在读取当前身份有权查看的数据。" />
    <PageState v-else-if="error && !status" kind="error" title="可观测数据读取失败" :description="error" action-label="重试" @action="load" />
    <template v-else>
      <p v-if="error" class="inline-error" role="alert">{{error}}</p>
      <section class="content-card langfuse-status"><div class="langfuse-mark">L</div><div class="langfuse-info"><h3>Langfuse 集成</h3><p v-if="status.enabled">已配置 · 后端会把脱敏后的结构化执行记录发送到 Langfuse。</p><p v-else-if="status.reason==='missing_credentials'">启用开关已打开，但后端密钥未完整配置；当前不会发送数据。</p><p v-else>未启用 · 本地 Agent 运行不受影响。</p><small>密钥只从后端环境读取。Trace 浏览器仍使用 Langfuse 自身控制台；当前应用没有 Langfuse Trace 查询 API。</small></div><span class="status-pill" :class="status.enabled?'status-completed':'status-idle'">{{status.enabled?'已启用':'未启用'}}</span></section>
      <section class="content-card"><div class="section-heading"><div><h3>本地 Agent Run</h3><p>列表按当前认证用户和租户过滤；最多显示最近 50 条。</p></div><span class="read-only-badge">本地数据库</span></div>
        <PageState v-if="!runs.length" kind="empty" title="暂无运行记录" description="发起一次演示请求后，这里会出现真实的运行状态与关联 ID。" />
        <div v-else class="table-wrap"><table><thead><tr><th>开始时间</th><th>意图</th><th>执行状态</th><th>Run ID</th><th>Trace ID</th><th></th></tr></thead><tbody><tr v-for="run in runs" :key="run.run_id"><td>{{new Date(run.started_at).toLocaleString()}}</td><td>{{run.intent||"待路由"}}</td><td><StatusBadge :status="run.status"/></td><td class="mono">{{run.run_id.slice(0,12)}}…</td><td class="mono">{{run.trace_id.slice(0,12)}}…</td><td><button class="text-button" :disabled="detailLoading" @click="showRun(run)">运行详情</button></td></tr></tbody></table></div>
      </section>
      <section class="metric-note"><span class="notice-icon">i</span><div><strong>当前页面不伪装 Langfuse Trace 树</strong><p>本地 API 只提供 Run 状态、时间、意图和错误类别；Token、模型调用、Observation 树与耗时尚未由本项目提供可查询接口，因此不显示推测值。</p></div></section>
    </template>
    <div v-if="selected" class="modal-backdrop" @click.self="selected=null"><section class="detail-modal"><button class="modal-close" @click="selected=null">关闭</button><div class="eyebrow">LOCAL RUN DETAIL</div><h3>Agent 执行记录</h3><dl class="run-detail-grid"><div><dt>状态</dt><dd><StatusBadge :status="selected.status"/></dd></div><div><dt>意图</dt><dd>{{selected.intent||"—"}}</dd></div><div><dt>开始时间</dt><dd>{{new Date(selected.started_at).toLocaleString()}}</dd></div><div><dt>结束时间</dt><dd>{{selected.finished_at?new Date(selected.finished_at).toLocaleString():"仍在运行"}}</dd></div><div><dt>错误类别</dt><dd>{{selected.error_type||"—"}}</dd></div><div><dt>演示记录</dt><dd>{{selected.is_demo?"是":"否"}}</dd></div><div><dt>Run ID</dt><dd class="mono">{{selected.run_id}} <button class="id-copy" @click="copy(selected.run_id)">复制</button></dd></div><div><dt>Trace ID</dt><dd class="mono">{{selected.trace_id}} <button class="id-copy" @click="copy(selected.trace_id)">复制</button></dd></div></dl><p class="muted">Thread ID 与检查点状态属于 LangGraph；此 Run 详情不包含检查点或 Langfuse Observation 明细。</p></section></div>
  </div>
</template>
<style scoped>.run-detail-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.run-detail-grid>div{min-width:0;padding:10px;background:#f8f9fc;border-radius:7px}.run-detail-grid dt{font-size:9px;color:#8390a5;margin-bottom:5px}.run-detail-grid dd{margin:0;font-size:10px;color:#394861;overflow-wrap:anywhere}.run-detail-grid .mono{font-family:ui-monospace,Consolas,monospace}</style>
