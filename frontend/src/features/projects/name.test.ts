import { expect, test } from 'vitest'
import { nameFrom } from './name'

test.each([
  ['Build me a site for my bakery, with a menu', 'Site for my bakery'],
  ['I want you to create an online CV.', 'Online CV'],
  ['  tip calculator\nwith dark colours', 'Tip calculator with dark colours'],
  ['Una web para mi panadería', 'Una web para mi panadería'],
  ['A page that explains how the tides work to children of about ten years', 'Page that explains how the tides work to'],
  ['x'.repeat(100), 'X' + 'x'.repeat(47)],
  ['', ''],
  ['...', ''],
])('%s', (goal, name) => expect(nameFrom(goal)).toBe(name))
