import { useState, type FormEvent } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Check, ImagePlus, LoaderCircle, LockKeyhole, Trash2, UserRound } from 'lucide-react';
import { toast } from 'sonner';
import { api, dateLabel, message, type Session, type User } from '@/api';
import { UserAvatar, PasswordInput } from './Common';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription, CardFooter } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';

type AccountTab = 'profile' | 'security';

function ProfileForm({ user, onUpdate }: { user: User; onUpdate: (user: User) => void }) {
  const client = useQueryClient();
  const [name, setName] = useState(user.display_name);
  const [bio, setBio] = useState(user.bio);
  const [color, setColor] = useState(user.avatar_color);
  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const changed = name !== user.display_name || bio !== user.bio || color !== user.avatar_color || !!avatarFile;
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !changed) return;
    setBusy(true); setError('');
    try {
      let updated = await api<User>('profile/', 'PATCH', { display_name: name, bio, avatar_color: color });
      if (avatarFile) { const form = new FormData(); form.append('file', avatarFile); updated = await api<User>('profile/avatar/', 'PUT', form); setAvatarFile(null); }
      onUpdate(updated); setName(updated.display_name); setBio(updated.bio);
      await client.invalidateQueries();
      toast.success('Profile updated.');
    } catch (failure) { setError(message(failure)); }
    finally { setBusy(false); }
  }
  return <form onSubmit={submit}><Card className="shadow-none"><CardHeader><CardTitle>Personal profile</CardTitle><CardDescription>Make this space feel a little more like you.</CardDescription></CardHeader><CardContent className="space-y-6">
    <div className="flex flex-wrap items-center gap-5"><UserAvatar user={{ ...user, display_name: name, avatar_color: color, avatar_url: avatarFile ? URL.createObjectURL(avatarFile) : user.avatar_url }} className="size-18 text-xl" /><fieldset disabled={busy}><legend className="mb-3 text-sm font-medium">Avatar color</legend><div className="flex gap-2">{(['sage', 'blue', 'violet', 'amber'] as const).map(value => <label key={value} className={cn(`avatar-${value} relative grid size-8 cursor-pointer place-items-center rounded-full ring-offset-2 has-focus-visible:ring-2`, color === value && 'ring-2 ring-primary')}><input className="absolute inset-0 z-10 m-0 size-full cursor-pointer opacity-0" type="radio" name="avatar_color" value={value} checked={color === value} onChange={() => setColor(value)} aria-label={value} />{color === value && <Check className="pointer-events-none size-4" />}</label>)}</div></fieldset><div className="flex gap-2"><label className="inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-xs"><ImagePlus className="size-4" />Upload image<input className="sr-only" type="file" accept="image/png,image/jpeg,image/webp" disabled={busy} onChange={event => setAvatarFile(event.target.files?.[0] || null)} /></label>{user.avatar_url && <Button type="button" variant="ghost" size="icon-sm" aria-label="Remove avatar" disabled={busy} onClick={async () => { const updated = await api<User>('profile/avatar/', 'DELETE'); onUpdate(updated); }}><Trash2 /></Button>}</div></div>
    <p className="text-xs text-muted-foreground">PNG, JPEG, or WebP up to 2 MB.</p>
    <div className="form-field"><Label htmlFor="profile-username">Username</Label><Input id="profile-username" value={user.username} readOnly className="bg-muted" /><p className="text-xs text-muted-foreground">Your unique sign-in identifier. It cannot be changed.</p></div>
    <div className="form-field"><Label htmlFor="profile-name">Display name</Label><Input id="profile-name" value={name} onChange={event => setName(event.target.value)} maxLength={60} placeholder={user.username} autoComplete="nickname" disabled={busy} /><p className="text-xs text-muted-foreground">Shown with your resources and comments. Your username remains visible as your identifier.</p></div>
    <div className="form-field"><Label htmlFor="profile-bio">Bio</Label><Textarea id="profile-bio" value={bio} onChange={event => setBio(event.target.value)} maxLength={500} rows={4} placeholder="What are you learning or interested in?" disabled={busy} /><div className="flex justify-between gap-3 text-xs text-muted-foreground"><span>Only visible to you in this version.</span><span className="tabular-nums">{bio.length}/500</span></div></div>
    {error && <div className="error" role="alert">{error}</div>}
  </CardContent><CardFooter className="justify-between gap-4 border-t pt-5"><p className="text-xs text-muted-foreground">Joined {dateLabel(user.date_joined)}</p><Button disabled={busy || !changed}>{busy && <LoaderCircle className="animate-spin" />}Save profile</Button></CardFooter></Card></form>;
}

function SecurityForm({ onUpdate }: { onUpdate: (user: User) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    if (values.new_password !== values.confirm_password) { setError('The new passwords do not match.'); return; }
    setBusy(true); setError('');
    try {
      const session = await api<Session>('password/', 'POST', values);
      if (session.user) onUpdate(session.user);
      form.reset(); toast.success('Password changed. Your other sessions have been signed out.');
    } catch (failure) { setError(message(failure)); }
    finally { setBusy(false); }
  }
  return <form onSubmit={submit}><Card className="shadow-none"><CardHeader><CardTitle>Password & security</CardTitle><CardDescription>Use a strong password you don’t use anywhere else.</CardDescription></CardHeader><CardContent className="space-y-5">
    <div className="rounded-lg bg-muted p-4 text-sm leading-6 text-muted-foreground">You will stay signed in here. Other sessions will need to sign in again after your password changes.</div>
    <div className="form-field"><Label htmlFor="current-password">Current password</Label><PasswordInput id="current-password" name="current_password" aria-label="Current password" autoComplete="current-password" required maxLength={256} disabled={busy} /></div>
    <div className="form-field"><Label htmlFor="new-password">New password</Label><PasswordInput id="new-password" name="new_password" aria-label="New password" autoComplete="new-password" required minLength={10} maxLength={256} disabled={busy} /><p className="text-xs text-muted-foreground">At least 10 characters. Avoid common passwords and your username.</p></div>
    <div className="form-field"><Label htmlFor="confirm-new-password">Confirm new password</Label><PasswordInput id="confirm-new-password" name="confirm_password" aria-label="Confirm new password" autoComplete="new-password" required maxLength={256} disabled={busy} /></div>
    {error && <div className="error" role="alert">{error}</div>}
  </CardContent><CardFooter className="justify-end border-t pt-5"><Button disabled={busy}>{busy && <LoaderCircle className="animate-spin" />}Update password</Button></CardFooter></Card></form>;
}

export default function AccountPage({ user, tab, onTab, onUpdate }: { user: User; tab: AccountTab; onTab: (tab: AccountTab) => void; onUpdate: (user: User) => void }) {
  return <><div className="mb-8"><p className="eyebrow">Your workspace, your identity</p><h1 id="workspace-heading" tabIndex={-1} className="mt-3 text-3xl font-semibold tracking-tight outline-none">Account settings</h1><p className="mt-3 text-sm text-muted-foreground">Manage your profile and keep your account secure.</p></div><div className="account-grid max-w-5xl"><nav aria-label="Account settings" className="flex gap-1 lg:flex-col lg:items-stretch"><Button variant={tab === 'profile' ? 'secondary' : 'ghost'} className="justify-start" onClick={() => onTab('profile')}><UserRound />Profile</Button><Button variant={tab === 'security' ? 'secondary' : 'ghost'} className="justify-start" onClick={() => onTab('security')}><LockKeyhole />Security</Button></nav>{tab === 'profile' ? <ProfileForm user={user} onUpdate={onUpdate} /> : <SecurityForm onUpdate={onUpdate} />}</div></>;
}
