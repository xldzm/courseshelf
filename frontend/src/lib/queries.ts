import { useIsMutating, useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { api, ApiError, message, type BookmarkItem, type Page, type ResourceItem } from '@/api';

export const pendingText = (resource: ResourceItem) => ['queued', 'processing', 'retry_wait'].includes(resource.processing_status);
export const denied = (error: unknown) => error instanceof ApiError && [401, 403, 404].includes(error.status);

export function updateResource(client: QueryClient, identifier: string, update: (resource: ResourceItem) => ResourceItem) {
  client.setQueriesData<Page<ResourceItem>>({ queryKey: ['resources'] }, old => old && ({ ...old, results: old.results.map(item => item.id === identifier ? update(item) : item) }));
  client.setQueriesData<Page<BookmarkItem>>({ queryKey: ['bookmarks'] }, old => old && ({ ...old, results: old.results.map(item => item.resource?.id === identifier ? { ...item, resource: update(item.resource) } : item) }));
  client.setQueryData<ResourceItem>(['resource', identifier], old => old && update(old));
}

export function forgetResource(client: QueryClient, identifier: string) {
  client.setQueriesData<Page<ResourceItem>>({ queryKey: ['resources'] }, old => {
    if (!old) return old;
    const results = old.results.filter(item => item.id !== identifier);
    return { ...old, results, count: old.count - (old.results.length - results.length) };
  });
  client.setQueriesData<Page<BookmarkItem>>({ queryKey: ['bookmarks'] }, old => old && ({ ...old, results: old.results.map(item => item.resource?.id === identifier ? { id: item.id, available: false } : item) }));
  client.removeQueries({ queryKey: ['comments', identifier] });
  client.removeQueries({ queryKey: ['resource', identifier], type: 'inactive' });
}

export async function refreshResources(client: QueryClient) {
  await Promise.all(['resources', 'bookmarks', 'resource', 'comments'].map(key => client.invalidateQueries({ queryKey: [key] })));
}

export function useBookmark(resource: ResourceItem) {
  const client = useQueryClient();
  const mutationKey = ['bookmark', resource.id];
  const pending = useIsMutating({ mutationKey }) > 0;
  const mutation = useMutation({
    mutationKey,
    mutationFn: (previous: boolean) => api(`resources/${resource.id}/bookmark/`, previous ? 'DELETE' : 'PUT'),
    onMutate: async (previous: boolean) => {
      await Promise.all(['resources', 'bookmarks', 'resource'].map(key => client.cancelQueries({ queryKey: [key] })));
      updateResource(client, resource.id, item => ({ ...item, is_bookmarked: !previous }));
      return previous;
    },
    onError: (error, previous) => {
      if (denied(error)) forgetResource(client, resource.id);
      else updateResource(client, resource.id, item => ({ ...item, is_bookmarked: previous }));
      toast.error(message(error));
    },
    onSettled: async () => {
      if (client.isMutating({ mutationKey: ['bookmark'] }) === 1) await refreshResources(client);
    },
  });
  return { pending, toggle: () => { if (!client.isMutating({ mutationKey })) mutation.mutate(resource.is_bookmarked); } };
}
