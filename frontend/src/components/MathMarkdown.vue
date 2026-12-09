<script setup lang="ts">
import { computed } from 'vue'
import { renderMathMarkdown } from '../utils/markdown'

const props = withDefaults(
  defineProps<{
    content: string
    inline?: boolean
  }>(),
  {
    inline: false,
  },
)

const renderedHtml = computed(() => renderMathMarkdown(props.content))
</script>

<template>
  <div
    class="math-markdown"
    :class="{ 'math-markdown--inline': inline }"
    v-html="renderedHtml"
  />
</template>

<style scoped>
.math-markdown {
  color: inherit;
  font-size: 0.9375rem;
  line-height: 1.7;
  word-break: break-word;
}

.math-markdown :deep(p) {
  margin: 0 0 0.6em;
}

.math-markdown :deep(p:last-child) {
  margin-bottom: 0;
}

.math-markdown--inline :deep(p) {
  display: inline;
  margin: 0;
}

.math-markdown :deep(ul),
.math-markdown :deep(ol) {
  margin: 0.4em 0 0.6em;
  padding-left: 1.35em;
}

.math-markdown :deep(li + li) {
  margin-top: 0.25em;
}

.math-markdown :deep(code) {
  background: #f1f5f9;
  color: #0f172a;
  padding: 0.1em 0.35em;
  border-radius: 4px;
  font-size: 0.88em;
}

.math-markdown :deep(.katex-block-wrap) {
  margin: 0.65em 0;
  padding: 0.55em 0.75em;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow-x: auto;
  text-align: center;
}

.math-markdown :deep(.katex) {
  font-size: 1.04em;
}
</style>
