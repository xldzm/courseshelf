export type User = {
  id: number; username: string; is_staff: boolean; display_name: string;
  bio: string; avatar_color: 'sage' | 'blue' | 'violet' | 'amber'; avatar_url: string | null; date_joined: string;
  capabilities: { manage_invitations: boolean; manage_users: boolean; moderate_content: boolean; technical_admin: boolean };
};
export type Course = { id: number; code: string; name: string; is_active: boolean };
export type ResourceItem = {
  id: string; title: string; description: string; owner: string; owner_display_name: string; owner_avatar_url: string | null; is_owner: boolean;
  course_id: number | null; course_code: string | null; course_name: string | null; folder_id?: string | null;
  visibility: 'private' | 'public' | 'restricted'; is_blocked: boolean; tags: string[];
  created_at: string; updated_at: string; processing_status: string; processing_error: string;
  filename: string; file_kind: 'pdf' | 'markdown' | 'text'; mime_type: string; file_extension: string; syntax_language: string; editable: boolean; preview_available: boolean; size_bytes: number; average_rating: number | null; rating_count: number;
  is_bookmarked: boolean; my_rating: number | null; excerpt: string;
};
export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };
export type BookmarkItem = { id: number; available: boolean; resource?: ResourceItem };
export type CommentItem = { id: number; author: string; author_display_name: string; author_avatar_url: string | null; is_author: boolean; body: string; created_at: string; updated_at: string };
export type FileType = { extension: string; file_kind: 'pdf' | 'markdown' | 'text'; mime_type: string; syntax_language: string };
export type Member = { id: number; username: string; display_name: string; avatar_url: string | null; created_at?: string };
export type Session = { user: User | null; csrf_token: string };
export type Folder = { id: string; name: string; parent_id: string | null; has_children: boolean; file_count: number; created_at: string; updated_at: string; ancestors?: { id: string; name: string }[] };
export type InvitationItem = { id: string; status: 'available' | 'used' | 'revoked' | 'expired'; created_at: string; expires_at: string; used_at: string | null; revoked_at: string | null; created_by: string; used_by: string | null };
export type ManagedUser = { id: number; username: string; display_name: string; is_active: boolean; is_staff: boolean; is_superuser: boolean; date_joined: string };
let csrfToken = '';

function errorMessage(value: unknown): string {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(errorMessage).join(' ');
  if (value && typeof value === 'object') return Object.entries(value).map(([key, detail]) => `${key === 'detail' || key === 'non_field_errors' ? '' : `${key}: `}${errorMessage(detail)}`).join(' ');
  return 'The request could not be completed.';
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== 'GET') headers['X-CSRFToken'] = csrfToken;
  if (body !== undefined && !(body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const response = await fetch(`/api/${path}`, {
    method, headers, credentials: 'same-origin', cache: 'no-store', signal,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => ({ detail: `Request failed (${response.status}). Please refresh and try again.` }));
  if (!response.ok) {
    if ((response.status === 401 || response.status === 403) && path !== 'session/') {
      const session = await api<Session>('session/').catch(() => null);
      if (session && !session.user) window.dispatchEvent(new Event('session-expired'));
    }
    throw new ApiError(errorMessage(data), response.status);
  }
  if (typeof data.csrf_token === 'string') csrfToken = data.csrf_token;
  return data as T;
}

export const message = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong. Please try again.';
export const dateLabel = (value: string) => new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(value));
export const statusLabel: Record<string, string> = { queued: 'Queued', processing: 'Processing', retry_wait: 'Retrying', ready: 'Full text ready', unavailable: 'Metadata only', failed: 'Processing failed' };
