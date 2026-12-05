import { useEffect, useState, type ChangeEvent, type DragEvent, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router';
import { Bookmark, ArrowLeft, ChevronRight, Download, FilePlus2, FileText, FolderInput, FolderPlus, Globe2, LockKeyhole, MoreHorizontal, Pencil, RefreshCw, Search, Star, Trash2, Upload } from 'lucide-react';
import { toast } from 'sonner';
import { api, dateLabel, message, statusLabel, type BookmarkItem, type FileType, type Folder, type Page, type ResourceItem } from '@/api';
import { denied, pendingText, refreshResources, useBookmark } from '@/lib/queries';
import { formatSize, titleFromFilename } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { Pager } from './Common';
import { useOrganization } from './Organization';
import ResourceDetail, { ResourceDetailView } from './ResourceDetail';
import ResourceForm from './ResourceForm';
import NewFileForm from './NewFileForm';

type UploadItem = { id: string; name: string; status: 'queued' | 'uploading' | 'done' | 'error'; error?: string };

function FolderPath({ folderId, ancestors, searching }: { folderId: string; ancestors?: { id: string; name: string }[]; searching: boolean }) {
  return <nav className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground" aria-label="Folder path"><Link to="/files" className="hover:text-foreground">All files</Link>{folderId === 'unfiled' && <><ChevronRight className="size-3" /><span>Unfiled</span></>}{ancestors?.map(item => <span className="inline-flex items-center gap-1" key={item.id}><ChevronRight className="size-3" /><Link to={`/files?folder_id=${item.id}`} className="max-w-48 truncate hover:text-foreground">{item.name}</Link></span>)}{!!folderId && searching && folderId !== 'unfiled' && <span className="ml-2 rounded bg-muted px-2 py-1 text-[10px]">Searching this folder and subfolders</span>}</nav>;
}

function UploadQueue({ items, onClear }: { items: UploadItem[]; onClear: () => void }) {
  return <div className="upload-queue mb-4" aria-live="polite"><div className="flex items-center justify-between gap-3"><h2 className="text-xs font-semibold">Upload queue</h2><Button variant="ghost" size="sm" onClick={onClear}>Clear</Button></div>{items.map(item => <div className="upload-row" key={item.id}><FileText className="size-4 shrink-0 text-muted-foreground" /><span className="min-w-0 flex-1 truncate" title={item.name}>{item.name}</span><span className={`text-[11px] ${item.status === 'error' ? 'text-destructive' : 'text-muted-foreground'}`}>{item.status === 'queued' ? 'Queued' : item.status === 'uploading' ? 'Uploading…' : item.status === 'done' ? 'Uploaded' : item.error || 'Failed'}</span></div>)}</div>;
}

function ResourceRow({ resource, mine, selected, selection, onSelect, onOpen, onEdit, onRemove }: { resource: ResourceItem; mine: boolean; selected: boolean; selection: string[]; onSelect: () => void; onOpen: () => void; onEdit: () => void; onRemove?: () => void }) {
  const organization = useOrganization();
  const bookmark = useBookmark(resource);
  const client = useQueryClient();
  const share = useMutation({ mutationFn: (visibility: 'private' | 'public') => api(`resources/${resource.id}/`, 'PATCH', { visibility }), onSuccess: () => refreshResources(client), onError: error => toast.error(message(error)) });
  const shareTarget = resource.visibility === 'public' ? 'private' : resource.visibility === 'private' ? 'public' : null;
  return <tr className="resource-row" data-resource-id={resource.id} data-selected={selected} draggable={mine && !organization.busy} onDragStart={event => organization.startDrag(event, { kind: 'files', ids: selected ? selection : [resource.id] })} onDragEnd={organization.endDrag}>
    {mine && <td><input type="checkbox" aria-label={`Select ${resource.title}`} checked={selected} onChange={onSelect} disabled={organization.busy} /></td>}
    <td><div className="flex min-w-0 items-center gap-3"><FileText className="size-[17px] shrink-0 text-muted-foreground" /><div className="min-w-0"><button className="file-name" onClick={onOpen} title={resource.title}>{resource.title}</button><span className="text-[10px] text-muted-foreground sm:hidden">{mine ? `${resource.visibility === 'public' ? 'Shared' : resource.visibility === 'restricted' ? 'Restricted' : 'Private'} · ${formatSize(resource.size_bytes)}` : resource.owner_display_name || resource.owner}</span></div></div></td>
    {mine ? <><td className="secondary-column"><Badge variant="outline" className="gap-1 rounded-md px-1.5 text-[10px] font-normal">{resource.visibility === 'public' ? <Globe2 className="size-3" /> : <LockKeyhole className="size-3" />}{resource.is_blocked ? 'Blocked' : resource.visibility === 'public' ? 'Shared' : resource.visibility === 'restricted' ? 'Restricted' : 'Private'}</Badge></td><td className="optional-column text-[11px] text-muted-foreground">{statusLabel[resource.processing_status]}</td><td className="secondary-column text-[11px] text-muted-foreground">{dateLabel(resource.updated_at)}</td><td className="optional-column text-[11px] text-muted-foreground tabular-nums">{formatSize(resource.size_bytes)}</td></> : <><td className="optional-column"><div className="tags flex-nowrap overflow-hidden">{resource.tags.slice(0, 2).map(tag => <span key={tag}>{tag}</span>)}</div></td><td className="secondary-column"><span className="block truncate text-[11px] text-muted-foreground" title={`@${resource.owner}`}>{resource.owner_display_name || resource.owner}</span></td><td className="optional-column text-[11px] text-muted-foreground">{dateLabel(resource.created_at)}</td><td className="secondary-column"><span className="flex items-center gap-1 text-[11px] text-muted-foreground tabular-nums"><Star className="size-3" />{resource.average_rating === null ? '—' : resource.average_rating.toFixed(1)}</span></td></>}
    <td><div className="flex items-center justify-end gap-1"><Button variant="ghost" size="icon-sm" aria-label={onRemove ? `Remove bookmark: ${resource.title}` : `${resource.is_bookmarked ? 'Unsave' : 'Save'} ${resource.title}`} aria-pressed={resource.is_bookmarked} disabled={bookmark.pending || organization.busy} onClick={onRemove || bookmark.toggle}><Bookmark className="size-3.5" fill={resource.is_bookmarked ? 'currentColor' : 'none'} /></Button><DropdownMenu modal={false}><DropdownMenuTrigger asChild><Button variant="ghost" size="icon-sm" aria-label={`Actions for ${resource.title}`}><MoreHorizontal /></Button></DropdownMenuTrigger><DropdownMenuContent align="end"><DropdownMenuItem asChild><a href={`/api/resources/${resource.id}/download/`}><Download />Download {resource.file_kind === 'pdf' ? 'PDF' : 'file'}</a></DropdownMenuItem>{resource.is_owner && <><DropdownMenuSeparator /><DropdownMenuItem onSelect={onEdit}><Pencil />Edit details</DropdownMenuItem><DropdownMenuItem onSelect={() => organization.move({ kind: 'files', ids: [resource.id] })}><FolderInput />Move to…</DropdownMenuItem>{shareTarget ? <DropdownMenuItem disabled={share.isPending} onSelect={() => share.mutate(shareTarget)}>{shareTarget === 'public' ? <Globe2 /> : <LockKeyhole />}{shareTarget === 'public' ? 'Make public' : 'Make private'}</DropdownMenuItem> : <DropdownMenuItem onSelect={onOpen}><Pencil />Manage members</DropdownMenuItem>}<DropdownMenuSeparator /><DropdownMenuItem className="text-destructive" onSelect={() => organization.deleteFiles([resource.id])}><Trash2 />Delete file</DropdownMenuItem></>}</DropdownMenuContent></DropdownMenu></div></td>
  </tr>;
}

export default function FilesPage({ scope }: { scope: 'mine' | 'shared' | 'bookmarks' }) {
  const client = useQueryClient();
  const organization = useOrganization();
  const [params, setParams] = useSearchParams();
  const query = params.get('q') || '';
  const tag = params.get('tag') || '';
  const sort = params.get('sort') || (scope === 'mine' ? 'modified' : scope === 'bookmarks' ? 'saved' : 'relevance');
  const page = Math.max(1, Number(params.get('page')) || 1);
  const pageSize = ['25', '50', '100'].includes(params.get('page_size') || '') ? params.get('page_size')! : '25';
  const folderId = scope === 'mine' ? params.get('folder_id') || '' : '';
  const [draft, setDraft] = useState(query);
  const [draftTag, setDraftTag] = useState(tag);
  const [selected, setSelected] = useState<string[]>([]);
  const detail = params.get('resource');
  const [editor, setEditor] = useState<ResourceItem | null>(null);
  const [newFile, setNewFile] = useState(false);
  const [uploadItems, setUploadItems] = useState<UploadItem[]>([]);
  const uploadInputId = `workspace-upload-${scope}`;
  const mine = scope === 'mine';
  const fileTypes = useQuery({ queryKey: ['file-types'], queryFn: ({ signal }) => api<FileType[]>('file-types/', 'GET', undefined, signal), staleTime: 300000 });
  const supportedExtensions = fileTypes.data?.map(item => item.extension) || ['.pdf', '.md', '.markdown', '.txt'];
  const acceptValue = supportedExtensions.join(',');
  const isSupportedFile = (file: File) => supportedExtensions.some(extension => file.name.toLowerCase().endsWith(extension));
  useEffect(() => { const input = document.getElementById(uploadInputId) as HTMLInputElement | null; if (input) input.accept = acceptValue; }, [uploadInputId, acceptValue]);
  useEffect(() => { setDraft(query); setDraftTag(tag); setSelected([]); }, [query, tag, sort, page, pageSize, folderId, organization.revision]);
  useEffect(() => {
    const openUpload = () => document.getElementById(uploadInputId)?.click();
    const newMarkdown = () => { setNewFile(true); };
    window.addEventListener('courseshelf:upload', openUpload);
    window.addEventListener('courseshelf:new-markdown', newMarkdown);
    window.addEventListener('courseshelf:new-file', newMarkdown);
    return () => { window.removeEventListener('courseshelf:upload', openUpload); window.removeEventListener('courseshelf:new-markdown', newMarkdown); window.removeEventListener('courseshelf:new-file', newMarkdown); };
  }, [uploadInputId, folderId, mine]);
  function change(values: Record<string, string>, replace = false) {
    const next = new URLSearchParams(params);
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value); else next.delete(key); });
    setParams(next, { replace });
  }
  const folder = useQuery({ queryKey: ['folder', folderId], enabled: !!folderId && folderId !== 'unfiled', queryFn: ({ signal }) => api<Folder>(`folders/${folderId}/`, 'GET', undefined, signal) });
  const resources = useQuery({
    queryKey: ['resources', scope, query, tag, sort, page, pageSize, folderId], enabled: scope !== 'bookmarks',
    queryFn: ({ signal }) => { const search = new URLSearchParams({ scope, q: query, tag, sort, page: String(page), page_size: pageSize }); if (folderId) search.set('folder_id', folderId); return api<Page<ResourceItem>>(`resources/?${search}`, 'GET', undefined, signal); },
    refetchInterval: current => current.state.data?.results.some(pendingText) ? 2500 : 20000,
  });
  const bookmarks = useQuery({ queryKey: ['bookmarks', query, tag, sort, page, pageSize], enabled: scope === 'bookmarks', queryFn: ({ signal }) => api<Page<BookmarkItem>>(`bookmarks/?${new URLSearchParams({ q: query, tag, sort, page: String(page), page_size: pageSize })}`, 'GET', undefined, signal), refetchInterval: 20000 });
  const listing = scope === 'bookmarks' ? bookmarks : resources;
  const remove = useMutation({ mutationFn: (identifier: number) => api(`bookmarks/${identifier}/`, 'DELETE'), onSuccess: async () => { if (page > 1 && bookmarks.data?.results.length === 1) change({ page: String(page - 1) }); await refreshResources(client); }, onError: error => toast.error(message(error)) });
  const rows = scope === 'bookmarks' ? bookmarks.data?.results.flatMap(item => item.resource ? [item.resource] : []) || [] : resources.data?.results || [];
  const selectedHere = selected.filter(identifier => rows.some(item => item.id === identifier));
  function search(event: FormEvent) { event.preventDefault(); change({ q: draft.trim(), tag: draftTag.trim(), page: '' }); }
  async function uploadFiles(files: File[], title?: string) {
    if (!mine || !files.length) return;
    const items: UploadItem[] = files.map(file => ({ id: `${file.name}-${file.lastModified}-${Math.random()}`, name: file.name, status: 'queued' }));
    const pending = files.map((file, index) => ({ file, index })).filter(({ file }) => isSupportedFile(file) && file.size > 0 && file.size <= 30 * 1024 * 1024);
    items.forEach((item, index) => {
      if (pending.some(entry => entry.index === index)) return;
      item.status = 'error';
      item.error = !isSupportedFile(files[index]) ? 'Unsupported file type.' : files[index].size === 0 ? 'Empty files are not allowed.' : 'Files must be 30 MB or smaller.';
    });
    setUploadItems(items);
    let cursor = 0;
    async function worker() {
      while (cursor < pending.length) {
        const entry = pending[cursor++];
        const item = items[entry.index];
        setUploadItems(current => current.map(row => row.id === item.id ? { ...row, status: 'uploading' } : row));
        try {
          const form = new FormData();
          form.append('file', entry.file);
          form.append('title', title && pending.length === 1 ? title : titleFromFilename(entry.file.name));
          if (folderId && folderId !== 'unfiled') form.append('folder_id', folderId);
          await api<ResourceItem>('resources/', 'POST', form);
          setUploadItems(current => current.map(row => row.id === item.id ? { ...row, status: 'done' } : row));
        } catch (error) {
          setUploadItems(current => current.map(row => row.id === item.id ? { ...row, status: 'error', error: message(error) } : row));
        }
      }
    }
    if (pending.length) await Promise.all(Array.from({ length: Math.min(3, pending.length) }, worker));
    await refreshResources(client);
    await client.invalidateQueries({ queryKey: ['folders'] });
  }
  function createMarkdown() { setNewFile(true); }
  function onFileInput(event: ChangeEvent<HTMLInputElement>) { void uploadFiles(Array.from(event.target.files || [])); event.currentTarget.value = ''; }
  function onDrop(event: DragEvent) { event.preventDefault(); if (event.dataTransfer.files.length) void uploadFiles(Array.from(event.dataTransfer.files)); }
  const loading = listing.isPending;
  const inaccessible = denied(listing.error) || denied(folder.error);
  const inlineDetail = mine && detail ? detail : null;
  return <>
    {mine && <input id={uploadInputId} className="sr-only" type="file" multiple accept={acceptValue} onChange={onFileInput} />}
    {inlineDetail ? <section aria-label="Resource details" className="resource-detail">
      <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1">
        <Button variant="ghost" size="sm" className="-ml-2" onClick={() => change({ resource: '' }, true)}><ArrowLeft />Back to files</Button>
        <FolderPath folderId={folderId} ancestors={folder.data?.ancestors} searching={false} />
      </div>
      <h1 id="workspace-heading" tabIndex={-1} className="sr-only">Resource details</h1>
      {uploadItems.length > 0 && <UploadQueue items={uploadItems} onClear={() => setUploadItems([])} />}
      <div className="table-frame"><ResourceDetailView key={inlineDetail} id={inlineDetail} onClose={() => change({ resource: '' }, true)} onEdit={setEditor} /></div>
    </section> : <>
    <div className="mb-5 flex flex-wrap items-start justify-between gap-4"><div className="min-w-0"><h1 id="workspace-heading" tabIndex={-1} className="text-[23px] font-semibold tracking-tight outline-none">{mine ? 'My files' : scope === 'shared' ? 'Shared library' : 'Saved'}</h1><p className="mt-1.5 text-xs text-muted-foreground">{mine ? 'Your files. Organized your way. Shared only by choice.' : scope === 'shared' ? 'Discover shared files from invited members.' : 'Bookmarks follow the owner’s sharing settings.'}</p></div>{mine && <div className="flex flex-wrap items-center gap-2"><Button variant="outline" onClick={() => document.getElementById(uploadInputId)?.click()}><Upload /><span>Upload files</span></Button><Button onClick={() => void createMarkdown()}><FilePlus2 /><span>New File</span></Button></div>}</div>
    {mine && <div className="upload-dropzone mb-4" onDragOver={event => { event.preventDefault(); event.dataTransfer.dropEffect = 'copy'; }} onDrop={onDrop}><Upload className="size-5 text-muted-foreground" /><span>Drop supported files here</span><span className="text-[11px] text-muted-foreground">Files upload to {folderId && folderId !== 'unfiled' ? 'this folder' : 'Unfiled'}</span></div>}
    {mine && uploadItems.length > 0 && <UploadQueue items={uploadItems} onClear={() => setUploadItems([])} />}
    {mine && <div className="mb-4"><FolderPath folderId={folderId} ancestors={folder.data?.ancestors} searching={!!query} /></div>}
    <form onSubmit={search} className="mb-3 flex flex-wrap items-center gap-2"><div className="relative min-w-40 flex-1 sm:max-w-md"><Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-muted-foreground" /><Input className="pl-9" aria-label="Search resources" placeholder={mine ? 'Search your files…' : scope === 'bookmarks' ? 'Search saved PDFs…' : 'Search shared PDFs…'} value={draft} onChange={event => setDraft(event.target.value)} maxLength={200} /></div><Input aria-label="Filter by tag" className="w-36" placeholder="Exact tag" value={draftTag} onChange={event => setDraftTag(event.target.value)} maxLength={50} /><Button type="submit" variant="outline">Search</Button><select className="native-select sm:ml-auto" aria-label="Sort resources" value={sort} onChange={event => change({ sort: event.target.value, page: '' })}>{scope === 'bookmarks' && <option value="saved">Recently saved</option>}<option value="relevance">Most relevant</option><option value="newest">Newest first</option>{mine ? <><option value="modified">Last modified</option><option value="title">Name A–Z</option><option value="size">Largest first</option></> : <option value="rating">Highest rated</option>}</select>{(query || tag) && <Button type="button" variant="ghost" size="sm" onClick={() => change({ q: '', tag: '', page: '' })}>Clear filters</Button>}</form>
    <div className="mb-3 flex min-h-9 flex-wrap items-center justify-between gap-2"><div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground"><span className="tabular-nums">{selectedHere.length ? `${selectedHere.length} selected` : `${listing.data?.count ?? '—'} file${listing.data?.count === 1 ? '' : 's'}`}</span>{mine && (selectedHere.length ? <><Button variant="outline" size="sm" disabled={organization.busy} onClick={() => organization.move({ kind: 'files', ids: selectedHere })}><FolderInput />Move</Button><Button variant="outline" size="sm" className="text-destructive" disabled={organization.busy} onClick={() => organization.deleteFiles(selectedHere)}><Trash2 />Delete</Button><Button variant="ghost" size="sm" onClick={() => setSelected([])}>Clear</Button></> : <Button variant="ghost" size="sm" disabled={organization.busy || inaccessible} onClick={() => organization.createFolder(folderId && folderId !== 'unfiled' ? folderId : null)}><FolderPlus />New folder</Button>)}</div><div className="flex items-center gap-2"><label className="hidden text-[11px] text-muted-foreground sm:block" htmlFor="page-size">Per page</label><select id="page-size" aria-label="Files per page" className="native-select h-8 text-[11px]" value={pageSize} onChange={event => change({ page_size: event.target.value, page: '' })}><option>25</option><option>50</option><option>100</option></select><Button variant="ghost" size="icon-sm" aria-label="Refresh resources" disabled={listing.isFetching} onClick={() => void listing.refetch()}><RefreshCw className="size-3.5" /></Button></div></div>
    {(listing.error || folder.error) && <div className="error mb-4" role="alert">{message(listing.error || folder.error)} <Button variant="link" onClick={() => { void listing.refetch(); if (folderId && folderId !== 'unfiled') void folder.refetch(); }}>Try again</Button></div>}
    <div className="table-frame"><table className="file-table" aria-label={mine ? 'My files' : scope === 'shared' ? 'Shared files' : 'Saved files'}><thead><tr>{mine && <th style={{ width: 38 }}><input type="checkbox" aria-label="Select all files on this page" checked={rows.length > 0 && selectedHere.length === rows.length} disabled={loading || inaccessible || organization.busy || !rows.length} onChange={event => setSelected(event.target.checked ? rows.map(item => item.id) : [])} /></th>}<th>Name</th>{mine ? <><th className="secondary-column" style={{ width: 90 }}>Access</th><th className="optional-column" style={{ width: 126 }}>Text status</th><th className="secondary-column" style={{ width: 120 }}>Modified</th><th className="optional-column" style={{ width: 84 }}>Size</th></> : <><th className="optional-column" style={{ width: 164 }}>Tags</th><th className="secondary-column" style={{ width: 130 }}>Shared by</th><th className="optional-column" style={{ width: 120 }}>Added</th><th className="secondary-column" style={{ width: 65 }}>Rating</th></>}<th style={{ width: 85 }}><span className="sr-only">Actions</span></th></tr></thead><tbody>
      {loading ? Array.from({ length: 10 }, (_, index) => <tr key={index} aria-hidden="true"><td colSpan={mine ? 7 : 6}><Skeleton className="h-4 w-3/5" /></td></tr>) : inaccessible ? <tr><td colSpan={mine ? 7 : 6}><p className="py-12 text-center text-sm text-muted-foreground">These files are unavailable.</p></td></tr> : <>
        {scope !== 'bookmarks' && rows.map(resource => <ResourceRow key={resource.id} resource={resource} mine={mine} selected={selectedHere.includes(resource.id)} selection={selectedHere} onSelect={() => setSelected(selectedHere.includes(resource.id) ? selectedHere.filter(identifier => identifier !== resource.id) : [...selectedHere, resource.id])} onOpen={() => change({ resource: resource.id })} onEdit={() => setEditor(resource)} />)}
        {scope === 'bookmarks' && bookmarks.data?.results.map(item => item.available && item.resource ? <ResourceRow key={item.id} resource={item.resource} mine={false} selected={false} selection={[]} onSelect={() => {}} onOpen={() => change({ resource: item.resource!.id })} onEdit={() => setEditor(item.resource!)} onRemove={() => { if (!remove.isPending) remove.mutate(item.id); }} /> : <tr key={item.id}><td colSpan={5}><div className="flex items-center gap-3 py-2"><LockKeyhole className="size-4 shrink-0 text-muted-foreground" /><div><h3 className="text-xs font-medium">Resource unavailable</h3><p className="mt-1 text-[10px] text-muted-foreground">Its owner may have made it private or removed it.</p></div></div></td><td><Button variant="ghost" size="icon-sm" aria-label="Remove bookmark" disabled={remove.isPending} onClick={() => remove.mutate(item.id)}><Trash2 /></Button></td></tr>)}
        {listing.data?.count === 0 && <tr><td colSpan={mine ? 7 : 6}><div className="py-14 text-center"><FileText className="mx-auto mb-3 size-7 text-muted-foreground/50" /><h3 className="text-sm font-medium">{query || tag ? 'No matching files' : 'No files here yet'}</h3><p className="mt-2 text-xs text-muted-foreground">{query || tag ? 'Try another keyword or clear your filters.' : mine ? 'Upload a file or move one into this folder.' : scope === 'bookmarks' ? 'Save a shared file to find it here later.' : 'Files appear here when their owners choose to share.'}</p></div></td></tr>}
      </>}
    </tbody></table></div>
    {listing.data && (listing.data.next || listing.data.previous) && <Pager page={page} previous={!!listing.data.previous} next={!!listing.data.next} onChange={value => change({ page: String(value) })} />}
    <p className="mt-4 text-[10px] text-muted-foreground">{mine ? 'Folders are private. Moving files does not change who can access them.' : 'Shared with invited members, not the anonymous internet.'}</p>
    </>}
    {!mine && detail && !editor && !newFile && <ResourceDetail key={detail} id={detail} onClose={() => change({ resource: '' }, true)} onEdit={setEditor} />}
    {editor && <ResourceForm resource={editor} folderId={mine && folderId !== 'unfiled' ? folderId || null : null} onClose={() => setEditor(null)} onSaved={resource => { setEditor(null); change({ resource: resource.id }, true); void refreshResources(client); void client.invalidateQueries({ queryKey: ['folders'] }); void client.invalidateQueries({ queryKey: ['folder'] }); toast.success('File saved. Text processing runs in the background when needed.'); }} />}
    {newFile && <NewFileForm folderId={mine && folderId !== 'unfiled' ? folderId || null : null} onClose={() => setNewFile(false)} onSaved={resource => { setNewFile(false); change({ resource: resource.id }, true); void refreshResources(client); void client.invalidateQueries({ queryKey: ['folders'] }); toast.success('File created.'); }} />}
  </>;
}
