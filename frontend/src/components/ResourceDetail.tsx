import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowDownToLine, Bookmark, FileText, Globe2, Link2, LoaderCircle, LockKeyhole, MessageSquare, Pencil, Save, Star, Trash2, Users } from 'lucide-react';
import { toast } from 'sonner';
import { api, dateLabel, message, statusLabel, type CommentItem, type Page, type ResourceItem } from '@/api';
import { denied, forgetResource, pendingText, refreshResources, useBookmark } from '@/lib/queries';
import { formatSize } from '@/lib/utils';
import { Modal, Pager, UserAvatar } from './Common';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Skeleton } from '@/components/ui/skeleton';
import MemberSharing from './MemberSharing';

const CodeEditor = lazy(() => import('./CodeEditor'));

function inlineMarkdown(value: string) {
  return value.split(/(\*\*[^*]+\*\*|https?:\/\/[^\s)]+)/g).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (/^https?:\/\//.test(part)) return <a key={index} href={part} rel="noreferrer" target="_blank" className="underline">{part}</a>;
    return <span key={index}>{part}</span>;
  });
}

function MarkdownPreview({ value }: { value: string }) {
  return <div className="markdown-preview">{value.split('\n').map((line, index) => {
    const content = line.startsWith('# ') ? line.slice(2) : line.startsWith('## ') ? line.slice(3) : line.startsWith('### ') ? line.slice(4) : line.startsWith('- ') ? line.slice(2) : line;
    const children = inlineMarkdown(content);
    if (line.startsWith('# ')) return <h2 key={index}>{children}</h2>;
    if (line.startsWith('## ')) return <h3 key={index}>{children}</h3>;
    if (line.startsWith('### ')) return <h4 key={index}>{children}</h4>;
    if (line.startsWith('- ')) return <li key={index}>{children}</li>;
    return line ? <p key={index}>{children}</p> : <br key={index} />;
  })}</div>;
}

function DetailBody({ resource, onClose, onEdit }: { resource: ResourceItem; onClose: () => void; onEdit: (resource: ResourceItem) => void }) {
  const client = useQueryClient();
  const { id } = resource;
  const bookmark = useBookmark(resource);
  const [page, setPage] = useState(1);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [commentEdit, setCommentEdit] = useState<CommentItem | null>(null);
  const [commentBody, setCommentBody] = useState('');
  const [contentDraft, setContentDraft] = useState('');
  const [editingContent, setEditingContent] = useState(false);
  const contentQuery = useQuery({ queryKey: ['resource-content', id], enabled: resource.file_kind !== 'pdf', queryFn: ({ signal }) => api<{ content: string }>(`resources/${id}/content/`, 'GET', undefined, signal) });
  const comments = useQuery({ queryKey: ['comments', id, page], queryFn: ({ signal }) => api<Page<CommentItem>>(`resources/${id}/comments/?page=${page}`, 'GET', undefined, signal), refetchInterval: 20000 });
  const mutation = useMutation({
    mutationFn: (action: () => Promise<void>) => action(),
    onSuccess: () => refreshResources(client),
    onError: async error => {
      toast.error(message(error));
      if (denied(error)) { forgetResource(client, id); await client.invalidateQueries({ queryKey: ['resource', id] }); }
    },
  });
  const busy = mutation.isPending;
  useEffect(() => {
    if (denied(comments.error)) { forgetResource(client, id); void client.invalidateQueries({ queryKey: ['resource', id] }); }
  }, [comments.error, client, id]);
  useEffect(() => { if (contentQuery.data) setContentDraft(contentQuery.data.content); }, [contentQuery.data]);
  function perform(action: () => Promise<void>) { if (!busy) mutation.mutate(action); }
  function submitComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    perform(async () => {
      await api(`resources/${id}/comments/${commentEdit ? `${commentEdit.id}/` : ''}`, commentEdit ? 'PATCH' : 'POST', { body: commentBody });
      setCommentBody(''); setCommentEdit(null); setPage(1);
    });
  }
  return <div className="space-y-6 p-6">
    <div className="flex items-start gap-4"><UserAvatar user={{ username: resource.owner, display_name: resource.owner_display_name, avatar_color: 'sage', avatar_url: resource.owner_avatar_url }} className="size-12" /><span className="pdf-icon h-14 w-12"><FileText className="size-7" /></span><div className="min-w-0"><p className="eyebrow">{resource.file_kind === 'pdf' ? 'PDF document' : resource.file_kind === 'markdown' ? 'Markdown note' : 'Plain text file'}</p><h2 className="mt-2 text-xl font-semibold leading-snug">{resource.title}</h2><p className="mt-2 text-xs text-muted-foreground">By {resource.owner_display_name || resource.owner} <span className="text-muted-foreground/80">(@{resource.owner})</span> · {dateLabel(resource.created_at)}</p></div></div>
    <p className="whitespace-pre-wrap text-sm leading-7 text-muted-foreground">{resource.description || 'No description provided.'}</p><div className="tags">{resource.tags.map(tag => <span key={tag}>{tag}</span>)}</div>
    <div className="file-info"><FileText className="size-5 shrink-0 text-muted-foreground" /><div className="min-w-0 flex-1"><p className="truncate text-xs font-medium" title={resource.filename}>{resource.filename}</p><p className="mt-1 text-[11px] text-muted-foreground">{formatSize(resource.size_bytes)} · {statusLabel[resource.processing_status]}{resource.processing_error && ` (${resource.processing_error.replaceAll('_', ' ')})`}</p></div><Badge variant="outline" className="visibility-badge bg-background text-[10px]">{resource.is_blocked ? 'Blocked' : resource.visibility === 'private' ? <><LockKeyhole className="size-3" />Private</> : resource.visibility === 'restricted' ? <><Users className="size-3" />Restricted</> : <><Globe2 className="size-3" />Shared</>}</Badge></div>
    {resource.file_kind !== 'pdf' && <section className="content-editor space-y-3"><div className="flex items-center justify-between gap-3"><h3 className="text-sm font-semibold">Content</h3>{resource.editable && <Button variant="outline" size="sm" onClick={() => setEditingContent(value => !value)}>{editingContent ? <><Pencil />Close editor</> : <><Pencil />Edit content</>}</Button>}</div>{contentQuery.isPending ? <Skeleton className="h-40 w-full" /> : contentQuery.error ? <div className="error" role="alert">Text content could not be loaded.</div> : editingContent ? <><div className="editor-grid"><Suspense fallback={<Skeleton className="h-60 w-full" />}><CodeEditor value={contentDraft} onChange={setContentDraft} language={resource.syntax_language} readOnly={!resource.editable || busy} /></Suspense><div className={`content-preview ${resource.file_kind === 'text' ? 'whitespace-pre-wrap' : ''}`}>{resource.file_kind === 'markdown' ? <MarkdownPreview value={contentDraft} /> : <pre className="code-preview">{contentDraft}</pre>}</div></div><div className="flex justify-end"><Button size="sm" disabled={busy || !resource.editable} onClick={() => perform(async () => { await api(`resources/${id}/content/`, 'PUT', { content: contentDraft }); setEditingContent(false); await contentQuery.refetch(); await client.invalidateQueries({ queryKey: ['resource', id] }); })}>{busy && <LoaderCircle className="animate-spin" />}<Save />Save content</Button></div></> : <div className={`content-preview ${resource.file_kind === 'text' ? 'whitespace-pre-wrap' : ''}`}>{resource.file_kind === 'markdown' ? <MarkdownPreview value={contentDraft} /> : <pre className="code-preview">{contentDraft}</pre>}</div>}</section>}
    {resource.file_kind === 'pdf' && <section className="pdf-preview-section"><h3 className="mb-3 text-sm font-semibold">Preview</h3><iframe className="pdf-preview" title={`Preview of ${resource.filename}`} src={`/api/resources/${id}/download/?preview=1#toolbar=0&navpanes=0`} /></section>}
    {resource.is_owner && resource.visibility === 'restricted' && <MemberSharing resource={resource} />}
    <div className="flex flex-wrap gap-2"><Button asChild><a href={`/api/resources/${id}/download/`}><ArrowDownToLine />Download {resource.file_kind === 'pdf' ? 'PDF' : 'file'}</a></Button><Button variant="outline" className="w-36" disabled={bookmark.pending} aria-pressed={resource.is_bookmarked} onClick={bookmark.toggle}><Bookmark fill={resource.is_bookmarked ? 'currentColor' : 'none'} />{resource.is_bookmarked ? 'Saved' : 'Save resource'}</Button><Button variant="outline" onClick={() => { const url = `${window.location.origin}${window.location.pathname}?resource=${id}`; navigator.clipboard.writeText(url).then(() => toast.success('Link copied to clipboard.'), () => toast.error('Could not copy the link.')); }}><Link2 />Copy link</Button>{resource.is_owner && <Button variant="outline" disabled={busy} onClick={() => onEdit(resource)}>Edit details</Button>}</div>
    {resource.is_owner && <div className="min-h-9">{confirmDelete ? <div className="rounded-lg border border-destructive/20 bg-destructive/5 p-4"><p className="mb-3 text-xs leading-5 text-destructive">Delete this file and its discussions? This cannot be undone.</p><div className="flex gap-2"><Button variant="destructive" size="sm" disabled={busy} onClick={() => perform(async () => { await api(`resources/${id}/`, 'DELETE'); forgetResource(client, id); onClose(); })}>Confirm deletion</Button><Button variant="outline" size="sm" onClick={() => setConfirmDelete(false)}>Cancel</Button></div></div> : <Button variant="ghost" size="sm" className="text-destructive" onClick={() => setConfirmDelete(true)}><Trash2 />Delete resource</Button>}</div>}
    <section className="flex flex-wrap items-center justify-between gap-4 border-y py-5"><div><h3 className="flex items-center gap-2 text-sm font-semibold"><Star className="size-4 text-amber-600" />Student ratings</h3><p className="mt-2 text-xs text-muted-foreground tabular-nums">{resource.average_rating === null ? 'No ratings yet.' : `${resource.average_rating.toFixed(1)} out of 5 · ${resource.rating_count} rating(s)`}</p></div>{!resource.is_owner && <div className="form-field"><Label htmlFor="resource-rating" className="text-xs">Your rating</Label><select id="resource-rating" className="native-select w-32" value={resource.my_rating || ''} disabled={busy} onChange={event => { const score = Number(event.target.value); perform(async () => { await api(`resources/${id}/rating/`, score ? 'PUT' : 'DELETE', score ? { score } : undefined); }); }}><option value="">Not rated</option>{[1, 2, 3, 4, 5].map(score => <option key={score} value={score}>{score} star{score > 1 ? 's' : ''}</option>)}</select></div>}</section>
    <section><h3 className="mb-5 flex items-center gap-2 text-sm font-semibold"><MessageSquare className="size-4" />Discussion <Badge variant="secondary" className="text-[10px]">{comments.data?.count ?? 0}</Badge></h3>
      {((resource.visibility === 'public' || resource.visibility === 'restricted') && !resource.is_blocked || commentEdit) && <form onSubmit={submitComment} className="space-y-3"><Label className="sr-only" htmlFor="comment-body">Your comment</Label><Textarea id="comment-body" rows={3} required maxLength={2000} placeholder="Share what you found helpful, or ask a question…" value={commentBody} onChange={event => setCommentBody(event.target.value)} disabled={busy} /><div className="flex justify-end gap-2">{commentEdit && <Button type="button" variant="ghost" size="sm" onClick={() => { setCommentEdit(null); setCommentBody(''); }}>Cancel edit</Button>}<Button size="sm" disabled={busy || !commentBody.trim()}>{busy && <LoaderCircle className="animate-spin" />}{commentEdit ? 'Save comment' : 'Post comment'}</Button></div></form>}
      {comments.isPending && <Skeleton className="mt-5 h-20 w-full" />}
      {comments.error && <div className="error mt-5" role="alert">Discussion could not be loaded. <Button variant="link" onClick={() => void comments.refetch()}>Retry</Button></div>}
      {!denied(comments.error) && comments.data?.results.map(comment => <article className="comment" key={comment.id}><header className="flex flex-wrap items-center justify-between gap-2 text-xs"><div className="flex items-center gap-2"><UserAvatar user={{ username: comment.author, display_name: comment.author_display_name, avatar_color: 'sage', avatar_url: comment.author_avatar_url }} className="size-6" /><strong>{comment.author_display_name || comment.author} <span className="font-normal text-muted-foreground">@{comment.author}</span></strong></div><span className="text-muted-foreground">{dateLabel(comment.created_at)}</span></header><p>{comment.body}</p>{comment.is_author && <div className="mt-2 flex gap-2"><Button variant="ghost" size="sm" disabled={busy} onClick={() => { setCommentEdit(comment); setCommentBody(comment.body); document.getElementById('comment-body')?.focus(); }}>Edit</Button><Button variant="ghost" size="sm" className="text-destructive" disabled={busy} onClick={() => perform(async () => { await api(`resources/${id}/comments/${comment.id}/`, 'DELETE'); if (commentEdit?.id === comment.id) { setCommentEdit(null); setCommentBody(''); } if (page > 1 && comments.data?.results.length === 1) setPage(page - 1); })}>Delete</Button></div>}</article>)}
      {comments.data?.count === 0 && <p className="py-6 text-xs text-muted-foreground">No comments yet. Start a useful conversation.</p>}
      {comments.data && (comments.data.next || comments.data.previous) && <Pager page={page} previous={!!comments.data.previous} next={!!comments.data.next} onChange={setPage} />}
    </section>
  </div>;
}

export function ResourceDetailView({ id, onClose, onEdit }: { id: string; onClose: () => void; onEdit: (resource: ResourceItem) => void }) {
  const client = useQueryClient();
  const detail = useQuery({ queryKey: ['resource', id], queryFn: ({ signal }) => api<ResourceItem>(`resources/${id}/`, 'GET', undefined, signal), refetchInterval: current => current.state.data && pendingText(current.state.data) ? 2000 : 20000 });
  useEffect(() => { if (denied(detail.error)) forgetResource(client, id); }, [detail.error, client, id]);
  return denied(detail.error) ? <div className="flex flex-col items-center gap-4 px-6 py-20 text-center"><LockKeyhole className="size-8 text-muted-foreground" /><h3 className="font-semibold">Resource unavailable</h3><p className="text-sm text-muted-foreground">It may be private, removed, or no longer accessible.</p><Button variant="outline" onClick={onClose}>Back to library</Button></div> : <>{detail.error && <div className="error m-6" role="alert">We couldn’t refresh this resource. <Button variant="link" onClick={() => void detail.refetch()}>Retry</Button></div>}{detail.data ? <DetailBody resource={detail.data} onClose={onClose} onEdit={onEdit} /> : detail.isPending ? <div className="space-y-6 p-6" aria-label="Loading resource"><Skeleton className="h-16 w-3/4" /><Skeleton className="h-20 w-full" /><Skeleton className="h-14 w-full" /><Skeleton className="h-10 w-2/3" /></div> : null}</>;
}

export default function ResourceDetail({ id, onClose, onEdit }: { id: string; onClose: () => void; onEdit: (resource: ResourceItem) => void }) {
  return <Modal title="Resource details" onClose={onClose} wide><ResourceDetailView id={id} onClose={onClose} onEdit={onEdit} /></Modal>;
}
