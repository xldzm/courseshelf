import { useState, type FormEvent } from 'react';
import { FileText, LoaderCircle, ShieldCheck } from 'lucide-react';
import { api, message, type ResourceItem } from '@/api';
import { Modal } from './Common';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';

export default function ResourceForm({ resource, folderId = null, onClose, onSaved }: { resource: ResourceItem | null; folderId?: string | null; onClose: () => void; onSaved: (resource: ResourceItem) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [filename, setFilename] = useState('untitled.md');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError('');
    try {
      const form = new FormData(event.currentTarget);
      const tags = String(form.get('tags') || '').split(',').map(tag => tag.trim()).filter(Boolean);
      let result: ResourceItem;
      if (resource) result = await api<ResourceItem>(`resources/${resource.id}/`, 'PATCH', { title: form.get('title'), description: form.get('description'), tags, visibility: form.get('visibility') });
      else {
        const name = String(form.get('filename') || '').trim();
        if (!name) throw new Error('Enter a filename, including its extension.');
        result = await api<ResourceItem>('resources/text/', 'POST', { filename: name, content: '', title: form.get('title'), description: form.get('description'), tags, visibility: form.get('visibility'), folder_id: folderId || null });
      }
      onSaved(result);
    } catch (failure) { setError(message(failure)); }
    finally { setBusy(false); }
  }
  return <Modal title={resource ? 'Edit resource' : 'Add to your library'} onClose={onClose} busy={busy}><form className="space-y-5 p-6" onSubmit={submit}>
    {!resource && <div className="space-y-3 rounded-xl border border-dashed bg-muted/40 p-5"><Label htmlFor="resource-file" className="flex items-center gap-3"><FileText className="size-6 text-primary" /><span className="min-w-0 break-all">{filename || 'Choose a file to upload'}</span></Label><p className="text-xs text-muted-foreground">PDF, Markdown, or plain text · Up to 30 MB</p><Input id="resource-file" name="file" type="file" accept=".pdf,.md,.markdown,.txt,application/pdf,text/markdown,text/plain" required disabled={busy} onChange={event => setFilename(event.target.files?.[0]?.name || '')} /></div>}
    <div className="form-field"><Label htmlFor="resource-title">Title</Label><Input id="resource-title" name="title" required maxLength={200} defaultValue={resource?.title} placeholder="Give your resource a helpful title" disabled={busy} /></div>
    <div className="form-field"><Label htmlFor="resource-description">Description</Label><Textarea id="resource-description" name="description" rows={3} maxLength={2000} defaultValue={resource?.description} placeholder="What’s inside? What might someone find useful?" disabled={busy} /></div>
    <div className="form-field"><Label htmlFor="resource-tags">Tags <span className="text-xs font-normal text-muted-foreground">(optional, separated by commas)</span></Label><Input id="resource-tags" name="tags" defaultValue={resource?.tags.join(', ')} placeholder="revision, databases, lecture-notes" disabled={busy} /></div>
    <div className="form-field"><Label htmlFor="resource-visibility">Who can access this?</Label><select id="resource-visibility" className="native-select" name="visibility" defaultValue={resource?.visibility || 'private'} disabled={busy}><option value="private">Only me — private</option><option value="public">All invited students — shared</option><option value="restricted">Specified members — restricted</option></select></div>
    <p className="flex gap-2 rounded-lg bg-muted p-3 text-xs leading-5 text-muted-foreground"><ShieldCheck className="mt-0.5 size-4 shrink-0" />Only share material you are allowed to share. Making it private removes future online access, not previously downloaded copies.</p>
    {resource && <p className="text-xs text-muted-foreground">Metadata can be edited here. Markdown and text content can be edited from the resource details.</p>}
    {error && <div role="alert" className="error">{error}</div>}
    {!resource && <p className="text-xs text-muted-foreground">Destination: {folderId ? 'the selected folder' : 'Unfiled'}. You can move it later without changing its sharing settings.</p>}
    <div className="flex justify-end gap-2 border-t pt-4"><Button type="button" variant="outline" onClick={onClose} disabled={busy}>Cancel</Button><Button disabled={busy}>{busy && <LoaderCircle className="animate-spin" />}{resource ? 'Save changes' : 'Upload resource'}</Button></div>
  </form></Modal>;
}
