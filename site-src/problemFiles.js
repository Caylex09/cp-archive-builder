const order = new Intl.Collator('en', { numeric: true, sensitivity: 'base' })

export function fileTree(paths) {
  const root = new Map()
  for (const path of paths) {
    const parts = path.split('/')
    let level = root
    for (const [depth, name] of parts.entries()) {
      if (!level.has(name)) level.set(name, {
        name, path: parts.slice(0, depth + 1).join('/'), depth,
        children: depth < parts.length - 1 ? new Map() : null,
      })
      level = level.get(name).children
    }
  }
  function sorted(level) {
    return [...level.values()]
      .sort((a, b) => Number(!!b.children) - Number(!!a.children) || order.compare(a.name, b.name))
      .map(node => ({ ...node, children: node.children && sorted(node.children) }))
  }
  return sorted(root)
}

export function fileType(path) {
  const ext = path.split('.').pop().toLowerCase()
  if (['png', 'jpg', 'jpeg', 'gif', 'webp'].includes(ext)) return 'image'
  if (ext === 'pdf') return 'pdf'
  if (ext === 'md') return 'markdown'
  if (/^(cpp|cc|c|h|hpp|py|sh|js|txt|ya?ml|json|in|out|ans|java|pas|rs|csv|log|xml|svg)$/.test(ext)) return 'text'
  return 'binary'
}
