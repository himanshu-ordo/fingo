import type { ProjectFile } from './api'
import { buildTree, nameOf, type Folder } from './tree'

interface Props {
  files: ProjectFile[]
  current: string | null
  unsaved: (id: string) => boolean
  onOpen: (id: string) => void
}

export function FileTree({ files, ...props }: Props) {
  return <Level folder={buildTree(files)} {...props} />
}

function Level({ folder, ...props }: { folder: Folder<ProjectFile> } & Omit<Props, 'files'>) {
  const { current, unsaved, onOpen } = props
  return (
    <ul>
      {folder.folders.map((child) => (
        <li key={child.name}>
          <p className="truncate px-3 pt-2.5 pb-1 text-sm opacity-85">{child.name}/</p>
          <div className="ml-3 border-l border-white/20 pl-1">
            <Level folder={child} {...props} />
          </div>
        </li>
      ))}
      {folder.files.map((file) => (
        <li key={file.id}>
          <button
            type="button"
            aria-current={file.id === current ? 'true' : undefined}
            onClick={() => onOpen(file.id)}
            className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left font-mono text-sm transition-colors hover:bg-white/10 aria-current:bg-white/20"
          >
            <span className="truncate">{nameOf(file.path)}</span>
            {unsaved(file.id) && (
              <span className="ml-auto size-2 shrink-0 rounded-full bg-lime">
                <span className="sr-only">Not saved</span>
              </span>
            )}
          </button>
        </li>
      ))}
    </ul>
  )
}
