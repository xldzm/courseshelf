import { useState, type FormEvent } from 'react';
import { FilePlus2, LoaderCircle } from 'lucide-react';
import { api, message, type ResourceItem } from '@/api';
import { Modal } from './Common';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';

export default function NewFileForm({ folderId, onClose, onSaved }: { folderId: string | null; onClose: () => void; onSaved: (resource: ResourceItem) => void }) {
  const [filename, setFilename] = useState('untitled.md');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError('');
    const form = new FormData(event.currentTarget);
    try {
      const resource = await api<ResourceItem>('resources/text/', 'POST', {
        filename: String(form.get('filename') || '').trim(),
        content: '',
        title: String(form.get('title') || ''),
        description: String(form.get('description') || ''),
        tags: String(form.get('tags') || '').split(',').map(value => value.trim()).filter(Boolean),
        visibility: form.get('visibility') || 'private',
        folder_id: folderId,
      });
      onSaved(resource);
    } catch (failure) { setError(message(failure)); }
    finally { setBusy(false); }
  }
  return <Modal title="New file" onClose={onClose} busy={busy}><form className="space-y-5 p-6" onSubmit={submit}>
    <div className="space-y-3 rounded-xl border border-dashed bg-muted/40 p-5"><Label htmlFor="new-file-name" className="flex items-center gap-3"><FilePlus2 className="size-5 text-primary" />Filename</Label><Input id="new-file-name" name="filename" value={filename} onChange={event => setFilename(event.target.value)} placeholder="notes.md" required disabled={busy} /><p className="text-xs text-muted-foreground">Choose a supported text, configuration, or code extension.</p></div>
    <div className="form-field"><Label htmlFor="new-file-title">Title</Label><Input id="new-file-title" name="title" placeholder="Optional title" maxLength={200} disabled={busy} /></div>
    <div className="form-field"><Label htmlFor="new-file-description">Description</Label><Textarea id="new-file-description" name="description" rows={3} maxLength={2000} placeholder="Optional description" disabled={busy} /></div>
    <div className="form-field"><Label htmlFor="new-file-tags">Tags</Label><Input id="new-file-tags" name="tags" placeholder="Optional, comma-separated" disabled={busy} /></div>
    <div className="form-field"><Label htmlFor="new-file-visibility">Who can access this?</Label><select id="new-file-visibility" className="native-select" name="visibility" defaultValue="private" disabled={busy}><option value="private">Only me - private</option><option value="public">All invited students - shared</option><option value="restricted">Specified members - restricted</option></select></div>
    {error && <div role="alert" className="error">{error}</div>}
    <div className="flex justify-end gap-2 border-t pt-4"><Button type="button" variant="outline" onClick={onClose} disabled={busy}>Cancel</Button><Button disabled={busy}>{busy && <LoaderCircle className="animate-spin" />}Create file</Button></div>
  </form></Modal>;
}
