import { expect, test } from 'vitest'
import { DEMO_STEPS, momentAt, totalSeconds } from './task-run'

const steps = [
  { title: 'A', seconds: 2, log: ['a1', 'a2'] },
  { title: 'B', seconds: 1, log: ['b1'] },
]

test.each([
  [-1, 0, 'a1'],
  [0, 0, 'a1'],
  [1.5, 0, 'a2'],
  [2, 1, 'b1'],
  [2.99, 1, 'b1'],
])('after %s seconds, step %s says %s', (elapsed, active, line) => {
  expect(momentAt(steps, elapsed)).toMatchObject({ active, line })
})

test('a run ends, and stays ended', () => {
  expect(momentAt(steps, 3).active).toBe(2)
  expect(momentAt(steps, 999).active).toBe(2)
})

test('the demo always has a line to show', () => {
  for (let t = 0; t < totalSeconds(DEMO_STEPS); t += 0.05) expect(momentAt(DEMO_STEPS, t).line).toBeTruthy()
})
