import { useState } from 'react';
import { LoaderCircle, UserPlus, X } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, message, type Member, type ResourceItem } from '@/api';
import { Input } from '@/components/ui/input';
import { UserAvatar } from './Common';
import { toast } from 'sonner';

export default function MemberSharing({ resource }: { resource: ResourceItem }) {
  const client = useQueryClient();
  const [query, setQuery] = useState('');
  const members = useQuery({ queryKey: ['resource-members', resource.id], enabled: resource.is_owner, queryFn: ({ signal }) => api<Member[]>(`resources/${resource.id}/members/`, 'GET', undefined, signal) });
  const search = useQuery({ queryKey: ['member-search', query], enabled: resource.is_owner && query.trim().length >= 2, queryFn: ({ signal }) => api<Member[]>(`users/search/?q=${encodeURIComponent(query.trim())}`, 'GET', undefined, signal) });
  const update = useMutation({ mutationFn: (ids: number[]) => api(`resources/${resource.id}/members/`, 'PUT', { user_ids: ids }), onSuccess: async () => { await client.invalidateQueries({ queryKey: ['resource-members', resource.id] }); toast.success('Sharing members updated.'); }, onError: error => toast.error(message(error)) });
  if (!resource.is_owner) return null;
  const current = members.data || [];
  function setIds(ids: number[]) { if (!update.isPending) update.mutate(Array.from(new Set(ids))); }
  return <section className="space-y-3 border-y py-5"><h3 className="text-sm font-semibold">Specified members</h3><p className="text-xs text-muted-foreground">These members can read, download, comment on, and rate this resource when access is set to restricted.</p><div className="relative"><Input aria-label="Search members" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search by username" disabled={update.isPending} />{search.data && search.data.length > 0 && <div className="absolute z-10 mt-1 w-full rounded-lg border bg-popover p-1 shadow-lg">{search.data.map(user => <button type="button" className="flex w-full items-center gap-2 rounded-md p-2 text-left text-xs hover:bg-muted" key={user.id} onClick={() => { setIds([...current.map(item => item.id), user.id]); setQuery(''); }}><UserAvatar user={{ ...user, avatar_color: 'sage' }} className="size-6" /><span className="min-w-0 truncate">{user.display_name || user.username}</span><span className="text-muted-foreground">@{user.username}</span><UserPlus className="ml-auto size-3.5" /></button>)}</div>}</div><div className="flex flex-wrap gap-2">{current.map(user => <span key={user.id} className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs"><span>{user.display_name || user.username}</span><button type="button" aria-label={`Remove ${user.username}`} onClick={() => setIds(current.filter(item => item.id !== user.id).map(item => item.id))} disabled={update.isPending}><X className="size-3" /></button></span>)}{update.isPending && <LoaderCircle className="size-4 animate-spin text-muted-foreground" />}</div></section>;
}
