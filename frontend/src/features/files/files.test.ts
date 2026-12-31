import { expect, test } from 'vitest'
import { formatSize, uploadPath } from './api'
import { buildTree } from './tree'

test('folders come from the paths', () => {
  const tree = buildTree(['js/app.js', 'index.html', 'css/a/b.css', 'CSS/site.css'].map((path) => ({ path })))
  expect(tree.files).toEqual([{ path: 'index.html' }])
  expect(tree.folders.map((folder) => folder.name.toLowerCase())).toEqual(['css', 'js'])
  expect(tree.folders[0].folders[0].files).toEqual([{ path: 'css/a/b.css' }])
  expect(tree.folders[0].files).toEqual([{ path: 'CSS/site.css' }])
})

test.each([
  ['My Photo (1).PNG', 'images/My-Photo-1.png'],
  ['Café menü.jpg', 'images/Cafe-menu.jpg'],
  ['index.html', 'index.html'],
  ['.hidden.css', 'hidden.css'],
  ['日本.png', 'images/file.png'],
  ['notes', 'images/notes'],
])('%s is uploaded as %s', (name, path) => {
  expect(uploadPath(name)).toBe(path)
})

test('sizes are short', () => {
  expect([12, 2048, 3_400_000].map(formatSize)).toEqual(['12 B', '2 KB', '3.2 MB'])
})
