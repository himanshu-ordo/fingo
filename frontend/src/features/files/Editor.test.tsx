import type { EditorState } from '@codemirror/state'
import { EditorView } from '@codemirror/view'
import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import Editor from './Editor'

const setUp = () => {
  const onChange = vi.fn()
  const states = new Map<string, EditorState>()
  const at = (id: string, value: string, readOnly = false) => (
    <Editor key={id} {...{ id, value, readOnly, onChange, states }} path={`${id}.html`} />
  )
  return { onChange, at }
}
const view = () => EditorView.findFromDOM(screen.getByRole('textbox'))!
const type = (text: string) => view().dispatch({ changes: { from: 0, insert: text } })

test('typing is reported, and text from outside is not', () => {
  const { onChange, at } = setUp()
  const { rerender } = render(at('a', 'one'))
  expect(screen.getByLabelText('Text of a.html')).toHaveTextContent('one')
  type('X')
  expect(onChange).toHaveBeenLastCalledWith('Xone')
  rerender(at('a', 'two'))
  expect(view().state.doc.toString()).toBe('two')
  expect(onChange).toHaveBeenCalledTimes(1)
})

test('Windows line endings are not a change by the user', () => {
  const { onChange, at } = setUp()
  render(at('a', 'one\r\ntwo'))
  expect(view().state.doc.lines).toBe(2)
  expect(onChange).not.toHaveBeenCalled()
})

test('each file keeps its cursor while another one is open, unless its text changed', () => {
  const { at } = setUp()
  const { rerender } = render(at('a', 'one'))
  view().dispatch({ selection: { anchor: 2 } })
  rerender(at('b', 'other'))
  rerender(at('a', 'one'))
  expect(view().state.selection.main.head).toBe(2)
  rerender(at('b', 'other'))
  rerender(at('a', 'newer'))
  expect(view().state.doc.toString()).toBe('newer')
})

test('a locked file cannot be edited', () => {
  const { at } = setUp()
  const { rerender } = render(at('a', 'one', true))
  expect(view().state.readOnly).toBe(true)
  rerender(at('a', 'one'))
  expect(view().state.readOnly).toBe(false)
})
