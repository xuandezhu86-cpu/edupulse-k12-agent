import katex from 'katex'
import MarkdownIt from 'markdown-it'
import type StateBlock from 'markdown-it/lib/rules_block/state_block.mjs'
import type StateInline from 'markdown-it/lib/rules_inline/state_inline.mjs'

function renderKatex(tex: string, displayMode: boolean): string {
  try {
    return katex.renderToString(tex.trim(), {
      displayMode,
      throwOnError: false,
      strict: false,
      output: 'htmlAndMathml',
    })
  } catch {
    return tex
  }
}

function isEscaped(src: string, pos: number): boolean {
  let backslashes = 0
  let i = pos - 1
  while (i >= 0 && src.charCodeAt(i) === 0x5c /* \ */) {
    backslashes += 1
    i -= 1
  }
  return backslashes % 2 === 1
}

function mathBlockRule(
  state: StateBlock,
  startLine: number,
  endLine: number,
  silent: boolean,
): boolean {
  const startPos = state.bMarks[startLine] + state.tShift[startLine]
  const maxPos = state.eMarks[startLine]
  if (startPos + 2 > maxPos) return false

  const firstTwo = state.src.slice(startPos, startPos + 2)
  let closeMarker = ''
  if (firstTwo === '$$') {
    closeMarker = '$$'
  } else if (firstTwo === '\\[') {
    closeMarker = '\\]'
  } else {
    return false
  }

  // Single-line block formula: $$ ... $$ or \[ ... \]
  const restOfFirstLine = state.src.slice(startPos + 2, maxPos)
  const singleLineCloseIdx = restOfFirstLine.indexOf(closeMarker)
  if (singleLineCloseIdx !== -1 && restOfFirstLine.slice(singleLineCloseIdx + 2).trim() === '') {
    if (silent) return true
    const content = restOfFirstLine.slice(0, singleLineCloseIdx)
    const token = state.push('math_block', 'math', 0)
    token.block = true
    token.content = content
    token.map = [startLine, startLine + 1]
    state.line = startLine + 1
    return true
  }

  // Multi-line block formula
  let nextLine = startLine
  let foundClosing = false
  let lastLineContent = ''

  while (nextLine + 1 < endLine) {
    nextLine += 1
    const lineStart = state.bMarks[nextLine] + state.tShift[nextLine]
    const lineMax = state.eMarks[nextLine]
    if (lineStart < lineMax && state.sCount[nextLine] < state.blkIndent) {
      break
    }
    const lineText = state.src.slice(lineStart, lineMax)
    const closeIdx = lineText.indexOf(closeMarker)
    if (closeIdx !== -1 && !isEscaped(lineText, closeIdx)) {
      lastLineContent = lineText.slice(0, closeIdx)
      foundClosing = true
      break
    }
  }

  if (!foundClosing) return false
  if (silent) return true

  const middleLines =
    nextLine > startLine + 1
      ? state.getLines(startLine + 1, nextLine, state.tShift[startLine], false)
      : ''

  const content = [restOfFirstLine, middleLines, lastLineContent]
    .filter((part) => part.length > 0)
    .join('\n')

  const token = state.push('math_block', 'math', 0)
  token.block = true
  token.content = content
  token.map = [startLine, nextLine + 1]
  state.line = nextLine + 1
  return true
}

function mathInlineRule(state: StateInline, silent: boolean): boolean {
  const start = state.pos
  const src = state.src

  // Support \( ... \) and \[ ... \] inline
  if (src.startsWith('\\(', start) || src.startsWith('\\[', start)) {
    const isDisplay = src[start + 1] === '['
    const closeSeq = isDisplay ? '\\]' : '\\)'
    const closeIdx = src.indexOf(closeSeq, start + 2)
    if (closeIdx === -1) return false

    const content = src.slice(start + 2, closeIdx)
    if (!content.trim()) return false

    if (!silent) {
      const token = state.push(isDisplay ? 'math_inline_display' : 'math_inline', 'math', 0)
      token.content = content
      token.markup = closeSeq
    }
    state.pos = closeIdx + 2
    return true
  }

  if (src.charCodeAt(start) !== 0x24 /* $ */) return false
  if (isEscaped(src, start)) return false

  const isDouble = src.charCodeAt(start + 1) === 0x24
  const openLen = isDouble ? 2 : 1
  let searchPos = start + openLen

  while (searchPos < src.length) {
    const idx = src.indexOf('$', searchPos)
    if (idx === -1) return false

    if (isEscaped(src, idx)) {
      searchPos = idx + 1
      continue
    }

    if (isDouble) {
      if (src.charCodeAt(idx + 1) === 0x24) {
        const content = src.slice(start + 2, idx)
        if (!content.trim()) return false
        if (!silent) {
          const token = state.push('math_inline_display', 'math', 0)
          token.content = content
          token.markup = '$$'
        }
        state.pos = idx + 2
        return true
      }
      searchPos = idx + 1
      continue
    } else {
      // Avoid matching $$ as single $ closing
      if (src.charCodeAt(idx + 1) === 0x24) {
        searchPos = idx + 2
        continue
      }
      const content = src.slice(start + 1, idx)
      if (!content.trim() || content.includes('\n\n')) {
        return false
      }
      if (!silent) {
        const token = state.push('math_inline', 'math', 0)
        token.content = content
        token.markup = '$'
      }
      state.pos = idx + 1
      return true
    }
  }

  return false
}

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  typographer: false,
})

md.block.ruler.before('fence', 'math_block', mathBlockRule, {
  alt: ['paragraph', 'reference', 'blockquote', 'list'],
})
md.inline.ruler.after('escape', 'math_inline', mathInlineRule)

md.renderer.rules.math_inline = (tokens, idx) =>
  renderKatex(tokens[idx].content, false)

md.renderer.rules.math_inline_display = (tokens, idx) =>
  `<div class="katex-block-wrap">${renderKatex(tokens[idx].content, true)}</div>`

md.renderer.rules.math_block = (tokens, idx) =>
  `<div class="katex-block-wrap">${renderKatex(tokens[idx].content, true)}</div>`

/** Render Markdown + KaTeX math safely into HTML. */
export function renderMathMarkdown(source: string): string {
  if (!source) return ''
  return md.render(source)
}
