import { useRef, type ReactNode } from 'react';
import { ChevronLeft, ChevronRight, Eye, EyeOff, Library } from 'lucide-react';
import { useState, type ComponentProps } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { cn } from '@/lib/utils';
import type { User } from '@/api';

export function Brand() {
  return <div className="brand"><span className="brand-icon"><Library className="size-5" /></span><span>CourseShelf<span className="text-primary">.</span></span></div>;
}

export function UserAvatar({ user, className }: { user: Pick<User, 'display_name' | 'username' | 'avatar_color'> & { avatar_url?: string | null }; className?: string }) {
  const name = user.display_name || user.username;
  const initials = Array.from(name.trim()).slice(0, 2).join('').toUpperCase();
  return <Avatar className={cn('size-9 shrink-0', className)}>{user.avatar_url && <AvatarImage src={user.avatar_url} alt="" />}<AvatarFallback className={`avatar-${user.avatar_color}`} aria-hidden="true">{initials}</AvatarFallback></Avatar>;
}

export function PasswordInput(props: ComponentProps<typeof Input>) {
  const [visible, setVisible] = useState(false);
  return <div className="relative"><Input {...props} type={visible ? 'text' : 'password'} className={cn('pr-11', props.className)} /><Button type="button" variant="ghost" size="icon" className="absolute right-0 top-0" aria-label={`${visible ? 'Hide' : 'Show'} ${props['aria-label'] || 'password'}`} aria-pressed={visible} onClick={() => setVisible(!visible)}>{visible ? <EyeOff /> : <Eye />}</Button></div>;
}

export function Modal({ title, onClose, children, wide = false, busy = false }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean; busy?: boolean }) {
  const returnFocus = useRef(document.activeElement as HTMLElement | null);
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose(); }}>
    <DialogContent aria-label={title} className={cn('app-dialog p-0 gap-0', wide && 'detail-dialog sm:max-w-3xl')} onCloseAutoFocus={event => { event.preventDefault(); if (returnFocus.current?.isConnected) returnFocus.current.focus({ preventScroll: true }); else document.getElementById('workspace-heading')?.focus({ preventScroll: true }); }} onInteractOutside={event => event.preventDefault()} onEscapeKeyDown={event => { if (busy) event.preventDefault(); }}>
      <DialogHeader className="border-b px-6 py-5 text-left"><DialogTitle>{title}</DialogTitle><DialogDescription className="sr-only">{title === 'Resource details' ? 'View the PDF, sharing settings and student discussion.' : 'Complete the form below.'}</DialogDescription></DialogHeader>
      <div className="dialog-scroll">{children}</div>
    </DialogContent>
  </Dialog>;
}

export function Pager({ page, previous, next, onChange }: { page: number; previous: boolean; next: boolean; onChange: (page: number) => void }) {
  return <nav className="flex items-center justify-center gap-4 py-8" aria-label="Pagination"><Button variant="outline" disabled={!previous} onClick={() => onChange(page - 1)}><ChevronLeft />Previous</Button><span className="text-sm text-muted-foreground tabular-nums">Page {page}</span><Button variant="outline" disabled={!next} onClick={() => onChange(page + 1)}>Next<ChevronRight /></Button></nav>;
}
