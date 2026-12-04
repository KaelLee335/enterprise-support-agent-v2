<script setup>
defineProps({
  kind: { type: String, default: "empty" },
  title: { type: String, required: true },
  description: { type: String, default: "" },
  actionLabel: { type: String, default: "" },
});
defineEmits(["action"]);
</script>

<template>
  <section class="page-state" :class="`page-state-${kind}`" role="status" aria-live="polite">
    <span class="page-state-mark" aria-hidden="true">{{ kind === "loading" ? "…" : kind === "error" ? "!" : "✓" }}</span>
    <strong>{{ title }}</strong>
    <p v-if="description">{{ description }}</p>
    <button v-if="actionLabel" class="button button-secondary" @click="$emit('action')">{{ actionLabel }}</button>
  </section>
</template>
