<script setup>
import { computed, ref, watch } from "vue";
import { RouterLink, RouterView, useRoute } from "vue-router";

const route = useRoute();
const role = ref(localStorage.getItem("demo-role") || "requester");
const token = ref(localStorage.getItem("demo-token") || "demo-a-local-token");
const pageTitle = computed(() => ({ dashboard: "工作台", chat: "智能客服", orders: "订单管理", tickets: "售后工单", approvals: "人工审批", knowledge: "知识库", evaluation: "评估中心", observability: "可观测性" }[route.name] || "工作台"));
function switchRole() {
  token.value = role.value === "approver" ? "demo-a-approver-local-token" : role.value === "requester-b" ? "demo-b-local-token" : role.value === "service" ? "demo-a-service-local-token" : "demo-a-local-token";
  localStorage.setItem("demo-role", role.value);
  localStorage.setItem("demo-token", token.value);
  window.dispatchEvent(new CustomEvent("demo-identity-changed"));
}
watch(() => route.name, (name) => {
  if (name === "approvals" && role.value !== "approver") {
    role.value = "approver";
    switchRole();
  }
}, { immediate: true });
</script>

<template>
  <div class="app-frame">
    <aside class="sidebar">
      <RouterLink class="brand" to="/dashboard"><span class="brand-mark">S</span><span>Support<span class="brand-light">Agent</span></span></RouterLink>
      <nav class="primary-nav">
        <div class="nav-group"><div class="nav-caption">运营工作区</div>
          <RouterLink to="/dashboard" aria-label="工作台"><span class="nav-icon">▦</span><span>工作台</span></RouterLink>
          <RouterLink to="/orders" aria-label="订单管理"><span class="nav-icon">▤</span><span>订单管理</span></RouterLink>
          <RouterLink to="/tickets" aria-label="售后工单"><span class="nav-icon">▣</span><span>售后工单</span></RouterLink>
        </div>
        <div class="nav-group"><div class="nav-caption">Agent 工作流</div>
          <RouterLink to="/chat" aria-label="智能客服"><span class="nav-icon">◌</span><span>智能客服</span></RouterLink>
          <RouterLink to="/approvals" aria-label="人工审批"><span class="nav-icon">✓</span><span>人工审批</span></RouterLink>
          <RouterLink to="/knowledge" aria-label="RAG 知识库"><span class="nav-icon">▱</span><span>RAG 知识库</span></RouterLink>
        </div>
        <div class="nav-group"><div class="nav-caption">质量与观测</div>
          <RouterLink to="/evaluation" aria-label="评估中心"><span class="nav-icon">⌁</span><span>评估中心</span></RouterLink>
          <RouterLink to="/observability" aria-label="可观测性"><span class="nav-icon">⌘</span><span>可观测性</span></RouterLink>
        </div>
      </nav>
      <div class="sidebar-bottom"><span class="status-dot"></span><span>本地演示环境</span><small>V2 · 虚构业务数据</small></div>
    </aside>
    <main class="main-area">
      <header class="main-header"><div><div class="breadcrumbs">Enterprise Support Agent <span>/</span> {{ pageTitle }}</div><h1>{{ pageTitle }}</h1></div>
        <div class="identity-switch" aria-label="当前演示身份"><span class="identity-dot"></span><span v-if="route.name === 'approvals'" class="identity-static">审批人 · demo-a</span><select v-else v-model="role" aria-label="切换演示身份" @change="switchRole"><option value="requester">客户 · demo-a</option><option value="requester-b">客户 · demo-b</option><option value="service">客服 · demo-a</option><option value="approver">审批人 · demo-a</option></select><span class="demo-label">DEMO</span></div>
      </header>
      <div class="page-content"><RouterView :key="route.fullPath" /></div>
      <footer class="app-footer">Enterprise Support Agent V2 <span>用于学习与本地演示 · 不连接真实电商平台</span></footer>
    </main>
  </div>
</template>
