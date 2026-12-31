import { expect, test } from 'vitest'
import { describe } from './api'

const none = { added: [], changed: [], removed: [] }

test.each([
  [none, 'Your files are already the same as in this version.'],
  [{ added: ['a.html'], changed: ['b.css', 'c.js'], removed: ['d.txt'] },
    'Changes b.css, c.js. Brings back a.html. Removes d.txt.'],
  [{ ...none, removed: ['1', '2', '3', '4', '5', '6', '7'] }, 'Removes 1, 2, 3, 4, 5 and 2 more.'],
])('says what going back does', (changes, text) => {
  expect(describe(changes)).toBe(text)
})
