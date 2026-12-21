import { Marked } from 'marked'

// Tokenize before Markdown can consume TeX escapes, subscripts or inequalities.
// Only insert KaTeX's generated markup after the surrounding Markdown is sanitized.
export function parseMathMarkdown(value) {
  const formulas = []
  const parser = new Marked({
    extensions: [{
      name: 'tex',
      level: 'inline',
      start: src => src.indexOf('$'),
      tokenizer(src) {
        const match = /^\$\$((?:\\[\s\S]|[^\\$])+?)\$\$/.exec(src)
          || /^\$((?:\\[^\n]|[^\\$\n])+)\$/.exec(src)
        if (!match || !match[1].trim()) return
        return { type: 'tex', raw: match[0], text: match[1].trim() }
      },
      renderer({ raw, text }) {
        const i = formulas.push({ text, displayMode: raw.startsWith('$$') }) - 1
        return '<span data-tex="' + i + '"></span>'
      },
    }],
  })
  return { html: parser.parse(value, { async: false }), formulas }
}
