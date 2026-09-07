import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router';
import { Bookmark, ChevronDown, ChevronRight, Files, Globe2, KeyRound, LoaderCircle, LogOut, MailPlus, Menu, Moon, PanelLeftClose, PanelLeftOpen, Settings, ShieldCheck, Sun, UserRound, Users } from 'lucide-react';
import { toast } from 'sonner';
import { api, message, type Session, type User } from './api';
import AuthScreen from './components/AuthScreen';
import FilesPage from './components/FilesPage';
import { Brand, UserAvatar } from './components/Common';
import { DropTarget, OrganizationProvider, SidebarFolders } from './components/Organization';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuLabel, DropdownMenuItem, DropdownMenuSeparator } from '@/components/ui/dropdown-menu';
import { Toaster } from '@/components/ui/sonner';

function preference(name: string) { try { return localStorage.getItem(name); } catch { return null; } }
function savePreference(name: string, value: string) { try { localStorage.setItem(name, value); } catch { return; } }
type Theme = 'light' | 'dark';
const ManagementPage = lazy(() => import('./components/ManagementPage'));
const AccountPage = lazy(() => import('./components/AccountPage'));

function AppShell({ user, onUser, theme, onTheme, children }: { user: User; onUser: (user: User | null) => void; theme: Theme; onTheme: () => void; children: ReactNode }) {
  const location = useLocation();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(() => preference('courseshelf-sidebar') === 'collapsed');
  const [mobileOpen, setMobileOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const scroll = useRef<HTMLDivElement>(null);
  const avatarButton = useRef<HTMLButtonElement>(null);
  const navigating = useRef(false);
  const capabilities = user.capabilities || {};
  const navigation = [
    { path: '/files', label: 'My files', icon: Files },
    { path: '/shared', label: 'Shared library', icon: Globe2 },
    { path: '/saved', label: 'Saved', icon: Bookmark },
  ];
  const management = [
    { path: '/manage/invitations', label: 'Invitations', icon: MailPlus, allowed: capabilities.manage_invitations },
    { path: '/manage/users', label: 'Users', icon: Users, allowed: capabilities.manage_users },
    { path: '/manage/content', label: 'Shared content', icon: ShieldCheck, allowed: capabilities.moderate_content },
  ].filter(item => item.allowed);
  const current = [...navigation, ...management].find(item => item.path === location.pathname)?.label || (location.pathname.startsWith('/account') ? 'Account settings' : 'Workspace');
  useEffect(() => {
    scroll.current?.scrollTo({ top: 0 });
    document.getElementById('workspace-heading')?.focus({ preventScroll: true });
  }, [location.pathname, location.search]);
  async function logout() {
    if (loggingOut) return;
    setLoggingOut(true);
    try { await api('logout/', 'POST'); onUser(null); navigate('/login', { replace: true }); }
    catch (failure) { toast.error(message(failure)); setLoggingOut(false); }
  }
  function accountNavigate(path: string) { navigating.current = true; navigate(path); }
  function sidebar(mobile: boolean) {
    const narrow = collapsed && !mobile;
    return <aside className={`sidebar ${narrow ? 'collapsed' : ''}`} aria-label={mobile ? 'Mobile sidebar' : 'Sidebar'}><Brand /><div className="sidebar-scroll"><nav aria-label="Library navigation" className="space-y-1">{navigation.map(item => <Button key={item.path} variant="ghost" asChild className={`nav-item ${location.pathname === item.path ? 'active' : ''}`} title={item.label}><Link to={item.path} onClick={() => setMobileOpen(false)} aria-label={item.label}><item.icon /><span className="nav-label">{item.label}</span></Link></Button>)}</nav>
      {!narrow && location.pathname === '/files' && <><DropTarget target={null}><Button variant="ghost" asChild className="nav-item mt-1 text-xs"><Link to="/files?folder_id=unfiled" onClick={() => setMobileOpen(false)}><Files className="size-3.5" /><span>Unfiled</span></Link></Button></DropTarget><SidebarFolders onNavigate={() => setMobileOpen(false)} /></>}
      {!!management.length && <section className="mt-7 border-t pt-4" aria-label="Administration">{!narrow && <p className="eyebrow mb-2 px-3">Administration</p>}<nav className="space-y-1">{management.map(item => <Button key={item.path} variant="ghost" asChild className={`nav-item ${location.pathname === item.path ? 'active' : ''}`} title={item.label}><Link to={item.path} onClick={() => setMobileOpen(false)} aria-label={item.label}><item.icon /><span className="nav-label">{item.label}</span></Link></Button>)}</nav></section>}
    </div><div className="mt-4 space-y-1 border-t pt-3"><Button variant="ghost" className="nav-item" onClick={onTheme} aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'} title={theme === 'light' ? 'Dark mode' : 'Light mode'}>{theme === 'light' ? <Moon /> : <Sun />}<span className="nav-label">{theme === 'light' ? 'Dark mode' : 'Light mode'}</span></Button>{!mobile && <Button variant="ghost" className="nav-item" aria-label={narrow ? 'Expand sidebar' : 'Collapse sidebar'} title={narrow ? 'Expand sidebar' : 'Collapse sidebar'} onClick={() => { setCollapsed(!collapsed); savePreference('courseshelf-sidebar', collapsed ? 'expanded' : 'collapsed'); }}>{narrow ? <PanelLeftOpen /> : <PanelLeftClose />}<span className="nav-label">Collapse</span></Button>}{!narrow && <p className="px-3 pt-2 text-[10px] text-muted-foreground">Independent project · Invited members only</p>}</div></aside>;
  }
  return <div className={`app-shell ${collapsed ? 'collapsed' : ''}`}><div className="desktop-sidebar grid min-h-0">{sidebar(false)}</div><div className="workspace"><header className="topbar"><div className="flex min-w-0 items-center gap-3"><Button variant="ghost" size="icon-sm" className="min-[901px]:hidden" aria-label="Open sidebar" onClick={() => setMobileOpen(true)}><Menu /></Button><span className="hidden text-xs text-muted-foreground sm:block">{location.pathname.startsWith('/manage') ? 'Administration' : 'Workspace'}</span><ChevronRight className="hidden size-3 text-muted-foreground sm:block" /><span className="truncate text-xs font-medium">{current}</span></div>
      <DropdownMenu modal={false} onOpenChange={open => { if (open) navigating.current = false; }}><DropdownMenuTrigger asChild><Button ref={avatarButton} variant="ghost" className="account-trigger" aria-label="Account menu" disabled={loggingOut}><UserAvatar user={user} className="size-8" /><span className="hidden min-w-0 flex-1 text-left sm:block"><span className="block truncate text-xs">{user.display_name || user.username}</span><span className="block text-[10px] font-normal text-muted-foreground">{user.is_staff ? 'Administrator' : 'Member'}</span></span><ChevronDown className="hidden size-3 text-muted-foreground sm:block" /></Button></DropdownMenuTrigger><DropdownMenuContent align="end" sideOffset={10} className="w-60 rounded-xl p-2" onCloseAutoFocus={event => { event.preventDefault(); if (navigating.current) document.getElementById('workspace-heading')?.focus({ preventScroll: true }); else avatarButton.current?.focus({ preventScroll: true }); }}><DropdownMenuLabel className="px-2 py-3"><p className="truncate text-sm">{user.display_name || user.username}</p><p className="mt-1 truncate text-xs font-normal text-muted-foreground">@{user.username}</p></DropdownMenuLabel><DropdownMenuSeparator /><DropdownMenuItem onSelect={() => accountNavigate('/account/profile')}><UserRound />Profile</DropdownMenuItem><DropdownMenuItem onSelect={() => accountNavigate('/account/security')}><KeyRound />Password & security</DropdownMenuItem>{capabilities.technical_admin && <><DropdownMenuSeparator /><DropdownMenuItem asChild><a href="/admin/"><Settings />Technical maintenance</a></DropdownMenuItem></>}<DropdownMenuSeparator /><DropdownMenuItem className="text-destructive" onSelect={() => void logout()}><LogOut />Sign out</DropdownMenuItem></DropdownMenuContent></DropdownMenu>
    </header><div className="workspace-scroll" ref={scroll} data-testid="workspace-scroll"><main className="workspace-content">{children}</main></div></div>
    <Dialog open={mobileOpen} onOpenChange={setMobileOpen}><DialogContent className="mobile-sidebar" variant="drawer"><DialogTitle className="sr-only">Navigation</DialogTitle><DialogDescription className="sr-only">Files, folders and management navigation.</DialogDescription>{mobileOpen && sidebar(true)}</DialogContent></Dialog>
  </div>;
}

function SignedIn({ user, onUser, theme, onTheme }: { user: User; onUser: (user: User | null) => void; theme: Theme; onTheme: () => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0, refetchOnWindowFocus: 'always', refetchIntervalInBackground: false }, mutations: { retry: false } } }));
  useEffect(() => () => { void client.cancelQueries(); client.clear(); }, [client]);
  const intended = location.state?.from;
  const afterLogin = typeof intended === 'string' && intended.startsWith('/') && !intended.startsWith('//') && !intended.startsWith('/login') && !intended.startsWith('/register') ? intended : '/files';
  return <QueryClientProvider client={client}><OrganizationProvider><AppShell user={user} onUser={onUser} theme={theme} onTheme={onTheme}><Suspense fallback={<p className="py-6 text-sm text-muted-foreground">Loading workspace…</p>}><Routes>
    <Route path="/files" element={<FilesPage key="mine" scope="mine" />} />
    <Route path="/shared" element={<FilesPage key="shared" scope="shared" />} />
    <Route path="/saved" element={<FilesPage key="bookmarks" scope="bookmarks" />} />
    <Route path="/account" element={<Navigate to="/account/profile" replace />} />
    <Route path="/account/profile" element={<AccountPage user={user} tab="profile" onTab={tab => navigate(`/account/${tab}`)} onUpdate={onUser} />} />
    <Route path="/account/security" element={<AccountPage user={user} tab="security" onTab={tab => navigate(`/account/${tab}`)} onUpdate={onUser} />} />
    <Route path="/manage/:area" element={<ManagementPage user={user} />} />
    <Route path="/login" element={<Navigate to={afterLogin} replace />} /><Route path="/register" element={<Navigate to={afterLogin} replace />} />
    <Route path="/" element={<Navigate to="/files" replace />} />
    <Route path="*" element={<div className="space-y-4 py-10"><h1 id="workspace-heading" tabIndex={-1} className="text-xl font-semibold">Page not found</h1><Button asChild><Link to="/files">Back to My files</Link></Button></div>} />
  </Routes></Suspense></AppShell></OrganizationProvider></QueryClientProvider>;
}

export default function App() {
  const location = useLocation();
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState('');
  const [theme, setTheme] = useState<Theme>(() => document.documentElement.classList.contains('dark') ? 'dark' : 'light');
  useEffect(() => { document.documentElement.classList.toggle('dark', theme === 'dark'); savePreference('courseshelf-theme', theme); document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#212121' : '#ffffff'); }, [theme]);
  useEffect(() => {
    const controller = new AbortController();
    api<Session>('session/', 'GET', undefined, controller.signal).then(session => setUser(session.user)).catch(failure => { if (!controller.signal.aborted) setError(message(failure)); });
    function expire() { setUser(null); toast.error('Your session has expired. Please sign in again.'); }
    window.addEventListener('session-expired', expire);
    return () => { controller.abort(); window.removeEventListener('session-expired', expire); };
  }, []);
  return <>{error ? <main className="mx-auto max-w-xl space-y-6 p-12"><Brand /><h1 className="text-2xl font-semibold">We couldn’t reach your files.</h1><p className="error">{error}</p><Button onClick={() => window.location.reload()}>Try again</Button></main> : user === undefined ? <div className="flex h-dvh items-center justify-center gap-3 text-sm text-muted-foreground"><LoaderCircle className="size-5 animate-spin" />Opening CourseShelf…</div> : user ? <SignedIn key={user.id} user={user} onUser={setUser} theme={theme} onTheme={() => setTheme(theme === 'light' ? 'dark' : 'light')} /> : <Routes><Route path="/login" element={<AuthScreen onLogin={setUser} />} /><Route path="/register" element={<AuthScreen onLogin={setUser} />} /><Route path="*" element={<Navigate to="/login" state={{ from: location.pathname + location.search }} replace />} /></Routes>}<Toaster theme={theme} position="bottom-right" closeButton /></>;
}
