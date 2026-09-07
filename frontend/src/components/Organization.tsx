import { createContext, useContext, useRef, useState, type DragEvent, type FormEvent, type ReactNode } from 'react';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useLocation, useSearchParams } from 'react-router';
import { ChevronDown, ChevronRight, FilePlus2, FileText, Files, Folder as FolderIcon, FolderPlus, Home, LoaderCircle, MoreHorizontal, Pencil, Trash2, Upload } from 'lucide-react';
import { toast } from 'sonner';
import { api, message, type Folder, type Page, type ResourceItem } from '@/api';
import { refreshResources } from '@/lib/queries';
import { Modal } from './Common';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';

export type DragPayload = { kind: 'files'; ids: string[] } | { kind: 'folder'; id: string; name: string; parent_id: string | null };
type Action = { kind: 'create'; parent_id: string | null } | { kind: 'rename'; folder: Folder } | { kind: 'delete-folder'; folder: Folder } | { kind: 'move'; payload: DragPayload } | { kind: 'delete-files'; ids: string[] };
type OrganizationValue = {
  busy: boolean; revision: number;
  createFolder: (parent: string | null) => void;
  renameFolder: (folder: Folder) => void;
  deleteFolder: (folder: Folder) => void;
  move: (payload: DragPayload) => void;
  deleteFiles: (ids: string[]) => void;
  drop: (payload: DragPayload, target: string | null) => void;
  startDrag: (event: DragEvent, payload: DragPayload) => void;
  endDrag: () => void;
};
const OrganizationContext = createContext<OrganizationValue | null>(null);
const dragType = 'application/x-courseshelf';

export function useOrganization() {
  const value = useContext(OrganizationContext);
  if (!value) throw new Error('OrganizationProvider is missing.');
  return value;
}

function useChildren(parent: string | null) {
  return useInfiniteQuery({
    queryKey: ['folders', parent], initialPageParam: 1,
    queryFn: ({ pageParam, signal }) => api<Page<Folder>>(`folders/?page_size=100&page=${pageParam}${parent ? `&parent_id=${parent}` : ''}`, 'GET', undefined, signal),
    getNextPageParam: (last, pages) => last.next ? pages.length + 1 : undefined,
  });
}

export function DropTarget({ target, children, className = '' }: { target: string | null; children: ReactNode; className?: string }) {
  const organization = useOrganization();
  const [over, setOver] = useState(false);
  function receive(event: DragEvent) {
    event.preventDefault(); event.stopPropagation(); setOver(false);
    if (organization.busy) return;
    try {
      const payload = JSON.parse(event.dataTransfer.getData(dragType)) as DragPayload;
      if (payload.kind === 'files' && Array.isArray(payload.ids) && payload.ids.length > 0 && payload.ids.length <= 100 || payload.kind === 'folder' && typeof payload.id === 'string') organization.drop(payload, target);
    } catch { toast.error('This item cannot be moved here.'); }
  }
  return <div className={className} data-drop-target={target || 'unfiled'} data-drop-over={over} onDragOver={event => { if (!organization.busy && event.dataTransfer.types.includes(dragType)) { event.preventDefault(); event.stopPropagation(); event.dataTransfer.dropEffect = 'move'; setOver(true); } }} onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false); }} onDrop={receive}>{children}</div>;
}

function TreeFiles({ folderId, depth, onNavigate }: { folderId: string; depth: number; onNavigate: () => void }) {
  const [params] = useSearchParams();
  const organization = useOrganization();
  const query = useQuery({
    queryKey: ['resources', 'tree', folderId],
    queryFn: ({ signal }) => api<Page<ResourceItem>>(`resources/?${new URLSearchParams({ scope: 'mine', folder_id: folderId, page_size: '100', sort: 'title' })}`, 'GET', undefined, signal),
  });
  const active = params.get('resource');
  const files = query.data?.results || [];
  const indent = depth * 12 + 24;
  return <div>
    {query.isPending && <p className="py-1.5 text-[11px] text-muted-foreground" style={{ paddingLeft: indent }}>Loading files…</p>}
    {query.error && <p className="py-1.5 text-[11px] text-muted-foreground" style={{ paddingLeft: indent }}>Files unavailable.</p>}
    {files.map(file => <Link key={file.id} to={`/files?folder_id=${folderId}&resource=${file.id}`} onClick={onNavigate} title={file.title} className="folder-line file-line gap-2 pr-2" data-resource-id={file.id} data-active={active === file.id} style={{ paddingLeft: indent }} draggable={!organization.busy} onDragStart={event => organization.startDrag(event, { kind: 'files', ids: [file.id] })} onDragEnd={organization.endDrag}><FileText className="size-3.5 shrink-0 text-muted-foreground" /><span className="min-w-0 flex-1 truncate">{file.title}</span></Link>)}
    {query.data && query.data.count > files.length && <Link to={`/files?folder_id=${folderId}`} onClick={onNavigate} className="folder-line gap-2 pr-2 text-muted-foreground" style={{ paddingLeft: indent }}><span className="min-w-0 flex-1 truncate">View all in file list</span></Link>}
  </div>;
}

export function UnfiledLine({ onNavigate }: { onNavigate: () => void }) {
  const [expanded, setExpanded] = useState(false);
  const [params] = useSearchParams();
  return <div className="mt-1">
    <DropTarget target={null}><div className="folder-line" data-active={params.get('folder_id') === 'unfiled'}>
      <Button variant="ghost" size="icon-xs" className="shrink-0" aria-label={`${expanded ? 'Collapse' : 'Expand'} unfiled files`} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? <ChevronDown /> : <ChevronRight />}</Button>
      <Link to="/files?folder_id=unfiled" onClick={onNavigate} className="flex min-w-0 flex-1 items-center gap-2 py-1.5"><Files className="size-3.5 shrink-0 text-muted-foreground" /><span className="truncate">Unfiled</span></Link>
    </div></DropTarget>
    {expanded && <TreeFiles folderId="unfiled" depth={1} onNavigate={onNavigate} />}
  </div>;
}

function FolderLine({ folder, depth, onNavigate }: { folder: Folder; depth: number; onNavigate: () => void }) {
  const [expanded, setExpanded] = useState(false);
  const [params] = useSearchParams();
  const organization = useOrganization();
  return <div>
    <DropTarget target={folder.id}><div className="folder-line" data-folder-id={folder.id} data-active={params.get('folder_id') === folder.id} style={{ paddingLeft: depth * 12 }} draggable={!organization.busy} onDragStart={event => organization.startDrag(event, { kind: 'folder', id: folder.id, name: folder.name, parent_id: folder.parent_id })} onDragEnd={organization.endDrag}>
      <Button variant="ghost" size="icon-xs" className="shrink-0" aria-label={`${expanded ? 'Collapse' : 'Expand'} folder ${folder.name}`} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? <ChevronDown /> : <ChevronRight />}</Button>
      <Link to={`/files?folder_id=${folder.id}`} onClick={onNavigate} className="flex min-w-0 flex-1 items-center gap-2 py-1.5" title={folder.name}><FolderIcon className="size-3.5 shrink-0 text-muted-foreground" /><span className="truncate">{folder.name}</span>{folder.file_count > 0 && <span className="file-count">{folder.file_count}</span>}</Link>
      <DropdownMenu modal={false}><DropdownMenuTrigger asChild><Button variant="ghost" size="icon-xs" className="folder-tools mr-1 shrink-0" aria-label={`Folder actions: ${folder.name}`}><MoreHorizontal /></Button></DropdownMenuTrigger><DropdownMenuContent align="start"><DropdownMenuItem onSelect={() => organization.createFolder(folder.id)}><FolderPlus />New subfolder</DropdownMenuItem><DropdownMenuItem onSelect={() => organization.renameFolder(folder)}><Pencil />Rename</DropdownMenuItem><DropdownMenuItem onSelect={() => organization.move({ kind: 'folder', id: folder.id, name: folder.name, parent_id: folder.parent_id })}><FolderIcon />Move to…</DropdownMenuItem><DropdownMenuItem className="text-destructive" onSelect={() => organization.deleteFolder(folder)}><Trash2 />Delete empty folder</DropdownMenuItem></DropdownMenuContent></DropdownMenu>
    </div></DropTarget>
    {expanded && <><FolderBranch parent={folder.id} depth={depth + 1} onNavigate={onNavigate} /><TreeFiles folderId={folder.id} depth={depth + 1} onNavigate={onNavigate} /></>}
  </div>;
}

function FolderBranch({ parent, depth = 0, onNavigate }: { parent: string | null; depth?: number; onNavigate: () => void }) {
  const query = useChildren(parent);
  return <div>{query.isPending && <p className="px-7 py-2 text-[11px] text-muted-foreground">Loading folders…</p>}{query.error && <Button variant="ghost" size="sm" onClick={() => void query.refetch()}>Retry folders</Button>}{query.data?.pages.flatMap(page => page.results).map(folder => <FolderLine key={folder.id} folder={folder} depth={depth} onNavigate={onNavigate} />)}{query.data?.pages[0].count === 0 && <p className="px-7 py-2 text-[11px] text-muted-foreground">{parent ? 'No subfolders' : 'No folders yet'}</p>}{query.hasNextPage && <Button variant="ghost" size="sm" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Load more folders</Button>}</div>;
}

export function SidebarFolders({ onNavigate }: { onNavigate: () => void }) {
  const organization = useOrganization();
  const location = useLocation();
  if (location.pathname !== '/files') return null;
  return <section className="mt-5" aria-label="Personal folders"><div className="mb-1 flex items-center justify-between pl-3 pr-1"><span className="eyebrow">Folders</span><Button variant="ghost" size="icon-xs" aria-label="New folder" disabled={organization.busy} onClick={() => organization.createFolder(null)}><FolderPlus /></Button></div><div className="workspace-quick-actions"><Button variant="ghost" size="sm" onClick={() => window.dispatchEvent(new Event('courseshelf:new-file'))}><FilePlus2 />New File</Button><Button variant="ghost" size="sm" onClick={() => window.dispatchEvent(new Event('courseshelf:upload'))}><Upload />Upload files</Button></div><FolderBranch parent={null} onNavigate={onNavigate} /></section>;
}

function DestinationPicker({ payload, onSelect, busy }: { payload: DragPayload; onSelect: (identifier: string | null) => void; busy: boolean }) {
  const [trail, setTrail] = useState<{ id: string; name: string }[]>([]);
  const parent = trail.at(-1)?.id || null;
  const query = useChildren(parent);
  return <div className="space-y-4 p-6"><p className="text-sm text-muted-foreground">Choose a destination for {payload.kind === 'folder' ? `“${payload.name}”` : `${payload.ids.length} file(s)`}. Sharing settings stay unchanged.</p><nav className="flex flex-wrap items-center gap-1 text-xs" aria-label="Destination path"><Button variant="ghost" size="sm" onClick={() => setTrail([])}><Home />Unfiled / root</Button>{trail.map((folder, index) => <Button variant="ghost" size="sm" key={folder.id} onClick={() => setTrail(trail.slice(0, index + 1))}><ChevronRight />{folder.name}</Button>)}</nav><div className="max-h-64 min-h-36 overflow-y-auto rounded-lg border p-2">{query.data?.pages.flatMap(page => page.results).map(folder => <Button key={folder.id} variant="ghost" className="w-full justify-start" disabled={busy || payload.kind === 'folder' && payload.id === folder.id} onClick={() => setTrail([...trail, { id: folder.id, name: folder.name }])}><FolderIcon /><span className="truncate">{folder.name}</span><ChevronRight className="ml-auto" /></Button>)}{query.isPending && <p className="p-4 text-sm text-muted-foreground">Loading…</p>}{query.error && <Button variant="ghost" onClick={() => void query.refetch()}>Retry folders</Button>}{query.data?.pages[0].count === 0 && <p className="p-4 text-sm text-muted-foreground">No subfolders. You can move here.</p>}{query.hasNextPage && <Button variant="ghost" size="sm" onClick={() => void query.fetchNextPage()}>Load more</Button>}</div><div className="flex justify-end"><Button disabled={busy || query.isPending || query.isError} onClick={() => onSelect(parent)}>{busy && <LoaderCircle className="animate-spin" />}Move here</Button></div></div>;
}

function NameForm({ initial, busy, submit }: { initial: string; busy: boolean; submit: (name: string) => void }) {
  function save(event: FormEvent<HTMLFormElement>) { event.preventDefault(); submit(String(new FormData(event.currentTarget).get('name'))); }
  return <form onSubmit={save} className="space-y-5 p-6"><div className="form-field"><Label htmlFor="folder-name">Folder name</Label><Input id="folder-name" name="name" required maxLength={80} defaultValue={initial} disabled={busy} autoFocus /><p className="text-xs text-muted-foreground">Up to 80 characters. No slashes; at most five folder levels.</p></div><div className="flex justify-end"><Button disabled={busy}>{busy && <LoaderCircle className="animate-spin" />}Save folder</Button></div></form>;
}

export function OrganizationProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [action, setAction] = useState<Action | null>(null);
  const [revision, setRevision] = useState(0);
  const [dragLabel, setDragLabel] = useState('');
  const locked = useRef(false);
  const mutation = useMutation({
    mutationFn: (operation: { path: string; method: string; body?: unknown }) => api(operation.path, operation.method, operation.body),
    onSuccess: async () => { setAction(null); setRevision(value => value + 1); await Promise.all([client.invalidateQueries({ queryKey: ['folders'] }), client.invalidateQueries({ queryKey: ['folder'] }), refreshResources(client)]); toast.success('Your files and folders are up to date.'); },
    onError: error => toast.error(message(error)),
    onSettled: () => { locked.current = false; },
  });
  function execute(path: string, method: string, body?: unknown) { if (locked.current) return; locked.current = true; mutation.mutate({ path, method, body }); }
  function move(payload: DragPayload, target: string | null) {
    if (payload.kind === 'folder') execute(`folders/${payload.id}/`, 'PATCH', { parent_id: target });
    else execute('resources/bulk/', 'POST', { action: 'move', ids: payload.ids, folder_id: target });
    setDragLabel('');
  }
  const value: OrganizationValue = {
    busy: mutation.isPending, revision,
    createFolder: parent_id => setAction({ kind: 'create', parent_id }),
    renameFolder: folder => setAction({ kind: 'rename', folder }),
    deleteFolder: folder => setAction({ kind: 'delete-folder', folder }),
    move: payload => setAction({ kind: 'move', payload }),
    deleteFiles: ids => { if (ids.length) setAction({ kind: 'delete-files', ids }); },
    drop: move,
    startDrag: (event, payload) => {
      if (locked.current) { event.preventDefault(); return; }
      event.stopPropagation(); event.dataTransfer.setData(dragType, JSON.stringify(payload)); event.dataTransfer.effectAllowed = 'move';
      setDragLabel(payload.kind === 'folder' ? `Moving folder: ${payload.name}` : `Moving ${payload.ids.length} file(s)`);
    },
    endDrag: () => setDragLabel(''),
  };
  return <OrganizationContext.Provider value={value}>{children}
    {dragLabel && <div className="pointer-events-none fixed bottom-5 left-1/2 z-50 -translate-x-1/2 rounded-lg border bg-popover px-4 py-3 text-xs shadow-lg" role="status">{dragLabel} · Drop on a folder, or press Esc to cancel</div>}
    {action && <Modal title={action.kind === 'create' ? 'New folder' : action.kind === 'rename' ? 'Rename folder' : action.kind === 'move' ? 'Move to folder' : 'Confirm deletion'} busy={mutation.isPending} onClose={() => setAction(null)}>
      {action.kind === 'create' || action.kind === 'rename' ? <NameForm key={action.kind === 'rename' ? action.folder.id : action.parent_id || 'root'} initial={action.kind === 'rename' ? action.folder.name : ''} busy={mutation.isPending} submit={name => action.kind === 'create' ? execute('folders/', 'POST', { name, parent_id: action.parent_id }) : execute(`folders/${action.folder.id}/`, 'PATCH', { name })} /> : action.kind === 'move' ? <DestinationPicker payload={action.payload} busy={mutation.isPending} onSelect={target => move(action.payload, target)} /> : <div className="space-y-5 p-6"><p className="text-sm leading-6">{action.kind === 'delete-folder' ? `Delete “${action.folder.name}”? Only empty folders can be deleted.` : `Permanently delete ${action.ids.length} file(s) and their discussions? Shared files will also disappear from the public library. Downloaded copies cannot be recalled.`}</p><div className="flex justify-end gap-2"><Button variant="outline" disabled={mutation.isPending} onClick={() => setAction(null)}>Cancel</Button><Button variant="destructive" disabled={mutation.isPending} onClick={() => action.kind === 'delete-folder' ? execute(`folders/${action.folder.id}/`, 'DELETE') : execute('resources/bulk/', 'POST', { action: 'delete', ids: action.ids })}>{mutation.isPending && <LoaderCircle className="animate-spin" />}Delete permanently</Button></div></div>}
    </Modal>}
  </OrganizationContext.Provider>;
}
