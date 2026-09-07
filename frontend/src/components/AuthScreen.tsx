import { useEffect, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { ArrowRight, BookOpen, LoaderCircle, ShieldCheck } from 'lucide-react';
import { api, message, type Session, type User } from '@/api';
import { Brand, PasswordInput } from './Common';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

export default function AuthScreen({ onLogin }: { onLogin: (user: User) => void }) {
  const location = useLocation();
  const navigate = useNavigate();
  const register = location.pathname === '/register';
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [ready, setReady] = useState(false);
  useEffect(() => { api<Session>('session/').then(() => setReady(true)).catch(failure => setError(message(failure))); }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const values = Object.fromEntries(new FormData(event.currentTarget));
    if (register && values.password !== values.confirm_password) { setError('The passwords do not match.'); return; }
    setBusy(true); setError('');
    try {
      const session = await api<Session>(register ? 'register/' : 'login/', 'POST', values);
      if (session.user) onLogin(session.user);
    } catch (failure) { setError(message(failure)); }
    finally { setBusy(false); }
  }
  return <main className="auth-layout">
    <section className="auth-story"><Brand /><div><span className="eyebrow">A shared space for learning</span><h1>Good notes.<br />Better together.</h1><p className="max-w-sm leading-7 text-muted-foreground">Your PDFs, organized your way.<br />Keep them close. Share when you’re ready.</p><div className="auth-art" aria-hidden="true"><BookOpen className="size-8 text-primary" /><p className="mt-4 font-medium">Ideas worth keeping.</p><div className="mt-3 h-1.5 w-24 rounded bg-primary/15" /></div></div><p className="text-xs text-muted-foreground">Independent student project · Invitation-only pilot</p></section>
    <section className="auth-form-area"><div className="w-full max-w-sm"><div className="mb-10 sm:hidden"><Brand /></div><span className="eyebrow">Your learning library</span><h2 className="mt-3 text-3xl font-semibold tracking-tight">{register ? 'Join CourseShelf' : 'Welcome back'}</h2><p className="mb-8 mt-3 text-sm text-muted-foreground">{register ? 'A small community. A growing collection of knowledge.' : 'Sign in to pick up where you left off.'}</p>
      <form key={String(register)} onSubmit={submit} className="space-y-5">
        <div className="form-field"><Label htmlFor="username">Username</Label><Input id="username" name="username" autoComplete="username" required minLength={3} maxLength={register ? 30 : 150} pattern={register ? '[a-zA-Z0-9_]{3,30}' : undefined} placeholder="Your username" disabled={busy} /></div>
        {register && <div className="form-field"><Label htmlFor="display-name">Display name <span className="text-muted-foreground font-normal">(optional)</span></Label><Input id="display-name" name="display_name" maxLength={60} autoComplete="nickname" placeholder="What should we call you?" disabled={busy} /></div>}
        <div className="form-field"><Label htmlFor="password">Password</Label><PasswordInput id="password" name="password" autoComplete={register ? 'new-password' : 'current-password'} required minLength={register ? 10 : undefined} maxLength={256} placeholder={register ? 'At least 10 characters' : 'Your password'} disabled={busy} /></div>
        {register && <><div className="form-field"><Label htmlFor="confirm-password">Confirm password</Label><PasswordInput id="confirm-password" name="confirm_password" aria-label="Confirm password" autoComplete="new-password" required maxLength={256} disabled={busy} /></div><div className="form-field"><Label htmlFor="invitation">Invitation code</Label><Input id="invitation" name="invitation" autoComplete="off" required maxLength={100} placeholder="From your administrator" disabled={busy} /></div><p className="text-xs leading-5 text-muted-foreground">Username: 3–30 letters, numbers or underscores; it cannot be changed later. Use a strong, unique password, not only numbers.</p></>}
        {error && <div className="error" role="alert">{error}{!ready && <Button type="button" variant="link" onClick={() => window.location.reload()}>Retry connection</Button>}</div>}
        <Button className="w-full h-11" disabled={busy || !ready}>{busy ? <LoaderCircle className="animate-spin" /> : <ArrowRight />}{register ? 'Create account' : 'Sign in'}</Button>
      </form>
      <p className="mt-6 text-center text-sm text-muted-foreground">{register ? 'Already have an account?' : 'Have an invitation?'} <Button variant="link" className="px-1" disabled={busy} onClick={() => { navigate(register ? '/login' : '/register', { state: location.state }); setError(''); }}>{register ? 'Sign in' : 'Join CourseShelf'}</Button></p>
      {!register && <p className="mt-2 text-center text-xs text-muted-foreground">Forgot your password? Contact your administrator.</p>}
      <div className="mt-8 flex gap-3 rounded-xl bg-muted p-4 text-xs leading-5 text-muted-foreground"><ShieldCheck className="mt-0.5 size-4 shrink-0 text-primary" /><span>Private by default. Only invited students can access shared materials.</span></div>
    </div></section>
  </main>;
}
