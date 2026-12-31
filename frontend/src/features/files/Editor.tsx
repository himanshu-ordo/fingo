import { indentWithTab } from '@codemirror/commands'
import { css } from '@codemirror/lang-css'
import { html } from '@codemirror/lang-html'
import { javascript } from '@codemirror/lang-javascript'
import { json } from '@codemirror/lang-json'
import { HighlightStyle, syntaxHighlighting } from '@codemirror/language'
import { Annotation, Compartment, EditorState } from '@codemirror/state'
import { EditorView, keymap } from '@codemirror/view'
import { tags } from '@lezer/highlight'
import { basicSetup } from 'codemirror'
import { useEffect, useRef } from 'react'

interface Props {
  id: string
  path: string
  value: string
  readOnly: boolean
  onChange: (text: string) => void
  /** Keeps the cursor and the undo steps of each file while another one is open. */
  states: Map<string, EditorState>
}

/** Loaded only when a text file is opened, because CodeMirror is large. */
export default function Editor({ id, path, value, readOnly, onChange, states }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const view = useRef<EditorView | null>(null)
  const change = useRef(onChange)
  useEffect(() => {
    change.current = onChange
  })
  // CodeMirror always counts lines with \n, so other line endings are no difference.
  const text = value.replace(/\r\n?/g, '\n')
  const first = useRef(text)

  useEffect(() => {
    const kept = states.get(id)
    const editor = new EditorView({
      parent: host.current!,
      state: kept?.doc.toString() === first.current ? kept : EditorState.create({ doc: first.current, extensions }),
      dispatchTransactions(transactions, target) {
        target.update(transactions)
        const typed = transactions.some((one) => one.docChanged && !one.annotation(fromOutside))
        if (typed) change.current(target.state.doc.toString())
      },
    })
    view.current = editor
    return () => {
      states.set(id, editor.state)
      editor.destroy()
    }
  }, [id, states])

  useEffect(() => {
    const editor = view.current
    if (editor && editor.state.doc.toString() !== text) {
      editor.dispatch({
        changes: { from: 0, to: editor.state.doc.length, insert: text },
        annotations: fromOutside.of(true),
      })
    }
  }, [text])

  useEffect(() => {
    view.current?.dispatch({
      effects: perFile.reconfigure([
        languageOf(path),
        EditorState.readOnly.of(readOnly),
        EditorView.contentAttributes.of({ 'aria-label': `Text of ${path}`, 'aria-describedby': 'editor-keys' }),
      ]),
    })
  }, [id, path, readOnly])

  return <div ref={host} className="flex min-h-80 grow flex-col overflow-hidden rounded-lg" />
}

const fromOutside = Annotation.define<boolean>()
const perFile = new Compartment()

function languageOf(path: string) {
  switch (path.slice(path.lastIndexOf('.') + 1).toLowerCase()) {
    case 'html':
    case 'svg':
      return html()
    case 'css':
      return css()
    case 'js':
      return javascript()
    case 'json':
      return json()
    default:
      return []
  }
}

const colours = HighlightStyle.define([
  { tag: [tags.tagName, tags.keyword, tags.modifier, tags.operatorKeyword], color: '#6fdfe0' },
  { tag: [tags.attributeName, tags.propertyName, tags.className], color: '#a9d3ff' },
  { tag: [tags.string, tags.attributeValue, tags.regexp], color: '#cfe98a' },
  { tag: [tags.number, tags.bool, tags.null, tags.color, tags.unit, tags.atom], color: '#ffc9a3' },
  { tag: [tags.definition(tags.variableName), tags.function(tags.variableName)], color: '#ffe08f' },
  { tag: [tags.comment, tags.documentMeta, tags.processingInstruction], color: '#93b4bb' },
])

const deepSea = EditorView.theme(
  {
    '&': { flexGrow: '1', maxHeight: '70vh', backgroundColor: '#031d29', color: '#e6f1f2', fontSize: '0.875rem' },
    '&.cm-focused': { outline: '2px solid var(--color-lime)', outlineOffset: '-2px' },
    '.cm-scroller': { fontFamily: 'var(--font-mono)', lineHeight: '1.6' },
    '.cm-content': { caretColor: '#c3e85c', padding: '0.75rem 0' },
    '.cm-cursor': { borderLeftColor: '#c3e85c', borderLeftWidth: '2px' },
    '.cm-gutters': { backgroundColor: '#031d29', color: '#8aa7ae', border: 'none' },
    '.cm-activeLine, .cm-activeLineGutter': { backgroundColor: 'rgb(255 255 255 / 0.05)' },
    '&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground': {
      backgroundColor: '#14566c',
    },
    '.cm-selectionMatch': { backgroundColor: '#12465a' },
    '&.cm-focused .cm-matchingBracket': { backgroundColor: '#1d6a80', color: 'inherit' },
    '.cm-foldPlaceholder': { backgroundColor: '#14566c', color: 'inherit', border: 'none', padding: '0 0.4em' },
    '.cm-panels, .cm-tooltip': { backgroundColor: '#0a3444', color: '#e6f1f2', border: 'none' },
    '.cm-tooltip-autocomplete > ul > li[aria-selected]': { backgroundColor: '#1d6a80', color: 'white' },
    '.cm-textfield': { backgroundColor: '#031d29', border: '1px solid #5b8593' },
    '.cm-button': { backgroundImage: 'none', backgroundColor: '#14566c', border: 'none', borderRadius: '6px' },
    '.cm-searchMatch': { backgroundColor: '#6b6320' },
    '.cm-searchMatch-selected': { backgroundColor: '#8f7a12' },
  },
  { dark: true },
)

const extensions = [
  basicSetup,
  keymap.of([indentWithTab]),
  EditorView.lineWrapping,
  deepSea,
  syntaxHighlighting(colours),
  perFile.of([]),
]
