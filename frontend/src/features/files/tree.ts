export interface Folder<T> {
  name: string
  folders: Folder<T>[]
  files: T[]
}

/** Folders are not stored. They are read from the paths. */
export function buildTree<T extends { path: string }>(files: T[]): Folder<T> {
  const root: Folder<T> = { name: '', folders: [], files: [] }
  for (const file of [...files].sort((a, b) => a.path.localeCompare(b.path))) {
    let folder = root
    for (const name of file.path.split('/').slice(0, -1)) {
      // "CSS" and "css" are one folder on most computers.
      let next = folder.folders.find((child) => child.name.toLowerCase() === name.toLowerCase())
      if (!next) folder.folders.push((next = { name, folders: [], files: [] }))
      folder = next
    }
    folder.files.push(file)
  }
  return root
}

export const nameOf = (path: string) => path.slice(path.lastIndexOf('/') + 1)
