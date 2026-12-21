import hljs from 'highlight.js/lib/core'
import cpp from 'highlight.js/lib/languages/cpp'
import python from 'highlight.js/lib/languages/python'
import bash from 'highlight.js/lib/languages/bash'
import yaml from 'highlight.js/lib/languages/yaml'
import json from 'highlight.js/lib/languages/json'

for (const [name, syntax] of Object.entries({ cpp, python, bash, yaml, json })) {
  hljs.registerLanguage(name, syntax)
}

export function highlight(path, source) {
  const ext = path.split('.').pop().toLowerCase()
  const language = ['cpp', 'c', 'h', 'hpp', 'cc'].includes(ext) ? 'cpp' : ext
  if (!hljs.getLanguage(language)) return ''
  return hljs.highlight(source, { language, ignoreIllegals: true }).value
}
