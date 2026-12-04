<script setup>
import { computed } from "vue";

const props = defineProps({ status: { type: String, required: true }, label: { type: String, default: "" } });
const labels = {
  pending: "待处理", running: "执行中", completed: "已完成", failed: "失败",
  approved_demo: "演示已批准", rejected: "已拒绝", cancelled: "已取消",
  not_started: "未开始", recorded: "已记录", resume_started: "恢复中",
  approved: "已批准", decision_recorded: "决定已记录", resumed: "已恢复",
};
const tone = computed(() => ["approved_demo", "approved", "completed", "resume_completed"].includes(props.status) ? "success"
  : ["rejected", "failed", "resume_failed"].includes(props.status) ? "danger"
    : props.status === "pending" ? "warning" : props.status === "running" ? "info" : "neutral");
const text = computed(() => props.label || labels[props.status] || props.status || "未知");
</script>

<template><span class="status-badge" :class="`status-badge-${tone}`">{{ text }}</span></template>
