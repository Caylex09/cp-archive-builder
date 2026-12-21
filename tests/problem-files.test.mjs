import { test } from 'node:test'
import assert from 'node:assert/strict'
import { fileTree, fileType } from '../site-src/problemFiles.js'
import { highlight } from '../site-src/highlight.js'

test('problem tree keeps folders first and numbers and duplicate filenames in context', () => {
  const tree = fileTree(['solution.cpp', 'cases/10.in', 'cases/2.in', 'cases/extra/2.in', 'README.md'])
  assert.deepEqual(tree.map(n => n.name), ['cases', 'README.md', 'solution.cpp'])
  assert.deepEqual(tree[0].children.map(n => n.name), ['extra', '2.in', '10.in'])
  assert.deepEqual(tree[0].children[0].children[0],
    { name: '2.in', path: 'cases/extra/2.in', depth: 2, children: null })
  assert.deepEqual(fileTree([]), [])
})

test('file previews handle answers, Markdown, images and download-only binaries', () => {
  assert.equal(fileType('cases/a.out'), 'text')
  assert.equal(fileType('editorials/solution.MD'), 'markdown')
  assert.equal(fileType('diagram.svg'), 'text')
  assert.equal(fileType('sample.png'), 'image')
  assert.equal(fileType('handout.pdf'), 'pdf')
  assert.equal(fileType('data.zip'), 'binary')
})

test('highlighted source escapes embedded markup and supports problem languages', () => {
  for (const file of ['solution.cpp', 'solution.py', 'gen.sh', 'problem.yml', 'data.json']) {
    const output = highlight(file, '"<img src=x>"')
    assert.ok(output.includes('&lt;img'))
    assert.ok(!output.includes('<img'))
  }
  assert.equal(highlight('foo.out', '10'), '')
})
