import assert from 'node:assert/strict'
import test from 'node:test'
import { parseMathMarkdown } from '../site-src/math.js'

test('TeX survives Markdown punctuation, CJK text and line breaks', () => {
  const inline = String.raw`a_i < b_j \leqslant 10^9`
  const display = String.raw`\frac{a_1 + a_2}{2}`
  const { formulas, html } = parseMathMarkdown('给定$' + inline + '$。\n\n$$\n' + display + '\n$$')
  assert.deepEqual(formulas, [
    { text: inline, displayMode: false },
    { text: display, displayMode: true },
  ])
  assert.equal((html.match(/data-tex=/g) || []).length, 2)
  assert.ok(!html.includes('a_i'))
})

test('sample blocks, code spans and escaped dollar signs remain literal', () => {
  const { formulas, html } = parseMathMarkdown('`$x$` and \\$5\n\n~~~text\n$A+B$\n~~~\n\n$A$ 与 $B$')
  assert.deepEqual(formulas.map(f => f.text), ['A', 'B'])
  assert.ok(html.includes('<code>$x$</code>'))
  assert.ok(html.includes('$A+B$'))
})

test('blockquote paragraphs and inline formulas retain their Markdown structure', () => {
  const { html, formulas } = parseMathMarkdown(
    '> 绝代有佳人，幽居在空谷。\n>\n> 第二段含有 $n$。\n\n正文。\n\n> 天寒翠袖薄，日暮倚修竹。',
  )
  assert.equal((html.match(/<blockquote>/g) || []).length, 2)
  assert.match(html, /<blockquote>\s*<p>绝代有佳人，幽居在空谷。<\/p>\s*<p>第二段含有 <span data-tex="0"><\/span>。<\/p>\s*<\/blockquote>/)
  assert.match(html, /<p>正文。<\/p>\s*<blockquote>/)
  assert.deepEqual(formulas, [{ text: 'n', displayMode: false }])
})
