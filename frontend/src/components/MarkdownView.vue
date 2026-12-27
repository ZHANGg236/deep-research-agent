<script setup lang="ts">
import { computed } from "vue";
import { renderMarkdown } from "../utils/markdown";

const props = defineProps<{ source: string }>();
const emit = defineEmits<{ (event: "evidence", id: string): void }>();
const html = computed(() => renderMarkdown(props.source || ""));

function handleClick(event: MouseEvent) {
  const target = event.target as HTMLElement | null;
  const button = target?.closest<HTMLElement>("[data-evidence]");
  if (!button) return;
  event.preventDefault();
  const id = button.dataset.evidence;
  if (id) emit("evidence", id);
}
</script>

<template>
  <div class="markdown-view" v-html="html" @click="handleClick"></div>
</template>
