import { ArrowLeft, ArrowRight, Eye, EyeOff } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { backend } from '../api'
import { cn, TUNISIA_CITIES } from '../lib'
import { useDemo } from '../store'
import type { Role } from '../types'
import { Logo, Switch } from '../ui'

const demoCredentials: Record<Role, { email: string; password: string; label: string }> = {
  tenant: { email: 'amira.khelifi@example.com', password: 'homey2026', label: 'Tenant' },
  owner: { email: 'youssef.benali@example.com', password: 'homey2026', label: 'Property owner' },
  admin: { email: 'sofia.naceur@example.com', password: 'homey2026', label: 'Administrator' },
}

function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-[calc(100vh-76px)] lg:grid-cols-2">
      <div className="relative hidden overflow-hidden bg-forest lg:block">
        <img
          src="/photos/house-3.jpg"
          alt=""
          className="absolute inset-0 h-full w-full object-cover opacity-45"
        />
        <div className="absolute inset-0 bg-gradient-to-br from-[#15372a]/90 via-[#1c4534]/80 to-[#15372a]/95" />
        <div className="relative flex h-full flex-col justify-between px-12 py-10 text-white">
          <Logo light />
          <div>
            <span className="font-display text-[54px] leading-none opacity-60">”</span>
            <h2 className="display mt-2 max-w-[420px] text-[42px] leading-[1.05]">
              A home should feel like the easiest decision you make this year.
            </h2>
            <p className="mt-4 max-w-[380px] text-[12.5px] leading-relaxed text-white/75">
              Verified listings, honest descriptions and a matching engine that explains its
              reasoning. That is the whole idea behind Homey.
            </p>
            <div className="mt-7 flex items-center gap-2.5">
              {/* <div className="flex -space-x-2">
                {['amira', 'sarah', 'nour'].map((id) => (
                  <Avatar key={id} src={`/photos/avatar-${id}.jpg`} size={30} className="ring-2 ring-[#1c4534]" />
                ))}
              </div>
              <p className="text-[10.5px] leading-tight text-white/75">
                <span className="font-medium text-white">1 200+ tenants</span>
                <br />
                found a home through Homey this year.
              </p> */}
            </div>
          </div>
          <div className="flex items-center justify-between text-[10px] text-white/50">
            <span>© 2026 Homey</span>
          </div>
        </div>
      </div>
      <div className="flex items-start justify-center px-5 py-10 sm:px-10">
        <div className="w-full max-w-[420px]">{children}</div>
      </div>
    </div>
  )
}

export function LoginPage() {
  const login = useDemo((s) => s.login)
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [role, setRole] = useState<Role>('tenant')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [forgot, setForgot] = useState(false)
  const [forgotEmail, setForgotEmail] = useState('')
  const [forgotBusy, setForgotBusy] = useState(false)
  const [forgotMsg, setForgotMsg] = useState('')
  const [forgotError, setForgotError] = useState('')

  const next = params.get('next')

  const sendForgot = async (e: React.FormEvent) => {
    e.preventDefault()
    setForgotError('')
    setForgotMsg('')
    if (!forgotEmail.trim()) {
      setForgotError('Enter your email address first.')
      return
    }
    setForgotBusy(true)
    try {
      const { data } = await backend.forgotPassword(forgotEmail.trim())
      setForgotMsg(data.detail || 'Check your inbox for a new password.')
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
      setForgotError(detail || 'Could not send the email. Check the address and try again.')
    } finally {
      setForgotBusy(false)
    }
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    const result = await login(email, password)
    setBusy(false)
    if (!result.ok) {
      setError(result.error ?? 'Unable to sign in.')
      return
    }
    // On route selon le rôle réel renvoyé par l'API, pas selon l'onglet sélectionné.
    const state = useDemo.getState()
    const me = state.users.find((u) => u.id === state.currentUserId)
    const actualRole = me?.role ?? role
    // Une page réservée à un autre rôle (ex. /owner pour un locataire) n'est
    // jamais utilisée comme redirection après connexion.
    const nextAllowed =
      next &&
      (next.startsWith('/owner')
        ? actualRole === 'owner'
        : next.startsWith('/admin')
          ? actualRole === 'admin'
          : true)
    const target = actualRole === 'admin' ? '/admin' : (nextAllowed ? next : '') || (actualRole === 'owner' ? '/owner' : '/')
    navigate(target, { replace: true })
  }

  return (
    <AuthShell>
      <div className="mb-5 flex items-center justify-between">
        <Link to="/" className="inline-flex items-center gap-1.5 text-[10.5px] text-muted hover:text-forest">
          <ArrowLeft size={11} /> Back to Homey
        </Link>
      </div>
      <p className="eyebrow">Welcome back</p>
      <h1 className="display mt-2 text-[44px] leading-none">Sign in to Homey</h1>
      <p className="mt-2 text-[12px] text-muted">
        Your saved homes, conversations and preferences are waiting.
      </p>

      <div className="mt-20 p-3.5">
        {/* <div className="flex items-center justify-between">
          <p className="flex items-center gap-1.5 text-[9.5px] font-semibold tracking-[0.12em] text-forest uppercase">
            <Sparkles size={10} /> Seeded accounts
          </p>
          <span className="rounded-full bg-sand px-2 py-0.5 text-[9px] text-muted">JWT API</span>
        </div>
        <p className="mt-1.5 text-[10.5px] leading-relaxed text-muted">
          Sign in with <span className="text-ink">amira.khelifi@example.com</span> /{' '}
          <span className="text-ink">homey2026</span>, or use an account you created on the
          sign-up page. Everything is authenticated by the Django API.
        </p>
        <button onClick={fill} type="button" className="mt-1.5 text-[10.5px] font-medium text-forest hover:underline">
          Fill this account →
        </button> */}
      </div>

      <p className="mt-5 text-[11px] font-medium text-muted">Continue as</p>
      <div className="mt-1.5 grid grid-cols-3 gap-1 rounded-full border border-line bg-white p-1">
        {(['tenant', 'owner', 'admin'] as Role[]).map((r) => (
          <button
            key={r}
            type="button"
            onClick={() => {
              setRole(r)
              setEmail(demoCredentials[r].email)
              setPassword(demoCredentials[r].password)
              setError('')
            }}
            className={cn(
              'rounded-full px-2 py-1.5 text-[10.5px] transition',
              role === r ? 'bg-sand font-medium text-ink' : 'text-muted hover:text-ink',
            )}
          >
            {demoCredentials[r].label}
          </button>
        ))}
      </div>
      <p className="mt-1.5 text-[9.5px] text-muted-soft">
        Each seeded account has its own role and permissions enforced by the backend.
      </p>

      <form onSubmit={submit} className="mt-4 space-y-3">
        <label className="block">
          <span className="field-label">Email address</span>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="input"
          />
        </label>
        <label className="block">
          <span className="flex items-center justify-between">
            <span className="field-label">Password</span>
            <button
              type="button"
              onClick={() => {
                setForgot((v) => !v)
                setForgotEmail((v) => v || email)
                setForgotMsg('')
                setForgotError('')
              }}
              className="mb-1.5 text-[9.5px] text-muted hover:text-forest"
            >
              Forgot password?
            </button>
          </span>
          <span className="relative block">
            <input
              type={show ? 'text' : 'password'}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 6 characters"
              className="input pr-10"
            />
            <button
              type="button"
              onClick={() => setShow((v) => !v)}
              className="absolute top-1/2 right-3 -translate-y-1/2 text-muted-soft hover:text-ink"
              aria-label={show ? 'Hide password' : 'Show password'}
            >
              {show ? <EyeOff size={14} /> : <Eye size={14} />}
            </button>
          </span>
        </label>
        {forgot && (
          <div className="rounded-xl border border-line bg-white p-3">
            <p className="text-[10px] font-medium text-ink">Reset your password</p>
            <p className="mt-0.5 text-[9.5px] leading-relaxed text-muted">
              Enter your email address. Homey sends a new temporary password to this address.
            </p>
            <input
              type="email"
              value={forgotEmail}
              onChange={(e) => setForgotEmail(e.target.value)}
              placeholder="you@example.com"
              className="input mt-2"
            />
            {forgotMsg && (
              <p className="mt-2 rounded-lg bg-mint px-3 py-2 text-[10px] text-forest">{forgotMsg}</p>
            )}
            {forgotError && (
              <p className="mt-2 rounded-lg bg-rose-soft px-3 py-2 text-[10px] text-rose-ink">
                {forgotError}
              </p>
            )}
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                onClick={sendForgot}
                disabled={forgotBusy}
                className="btn btn-outline btn-sm"
              >
                {forgotBusy ? 'Sending…' : 'Send new password'}
              </button>
              <button
                type="button"
                onClick={() => setForgot(false)}
                className="btn btn-ghost btn-sm"
              >
                Cancel
              </button>
            </div>
          </div>
        )}
        {error && (
          <p className="rounded-lg bg-rose-soft px-3 py-2 text-[10.5px] text-rose-ink">{error}</p>
        )}
        <button type="submit" disabled={busy} className="btn btn-primary w-full">
          {busy ? 'Signing in…' : 'Log in'}
        </button>
      </form>

      <div className="mt-4 flex items-start gap-2 rounded-xl bg-[#faf8f1] px-3 py-2.5">
        {/* <ShieldCheck size={13} className="mt-0.5 shrink-0 text-forest" />
        <p className="text-[9.5px] leading-relaxed text-muted">
          JWT authentication against Django: refresh tokens, expiry handling, suspended accounts
          and role permissions are enforced server-side.
        </p> */}
      </div>

      <p className="mt-5 text-center text-[11px] text-muted">
        New to Homey?{' '}
        <Link to="/signup" className="font-medium text-forest hover:underline">
          Create an account
        </Link>
      </p>
      {/* <p className="mt-3 text-center text-[9px] leading-relaxed text-muted-soft">
        Your account is stored in the Homey database and your session is protected by a JWT.
      </p> */}
    </AuthShell>
  )
}

export function RegisterPage() {
  const register = useDemo((s) => s.register)
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [city, setCity] = useState('Ariana')
  const [role, setRole] = useState<Role>('tenant')
  const [prefs, setPrefs] = useState({
    budgetMax: 0,
    layout: 'S+1',
    furnished: false,
    nearMetro: false,
    quiet: false,
  })
  const [show, setShow] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    const result = await register({ name, email, password, role, city, prefs })
    setBusy(false)
    if (!result.ok) {
      setError(result.error ?? 'Unable to create the account.')
      return
    }
    navigate(role === 'owner' ? '/owner' : '/')
  }

  return (
    <AuthShell>
      <Link to="/" className="inline-flex items-center gap-1.5 text-[10.5px] text-muted hover:text-forest">
        <ArrowLeft size={11} /> Back to Homey
      </Link>
      <p className="eyebrow mt-5">Start here</p>
      <h1 className="display mt-2 text-[42px] leading-none">Create your Homey account</h1>
      <p className="mt-2 text-[12px] text-muted">
        One account for saving homes, matching with roommates and talking to owners.
      </p>

      <p className="mt-5 text-[11px] font-medium text-muted">I am joining as</p>
      <div className="mt-1.5 grid grid-cols-2 gap-1 rounded-full border border-line bg-white p-1">
        {(
          [
            ['tenant', 'A tenant'],
            ['owner', 'A property owner'],
          ] as Array<[Role, string]>
        ).map(([r, label]) => (
          <button
            key={r}
            type="button"
            onClick={() => setRole(r)}
            className={cn(
              'rounded-full px-2 py-1.5 text-[10.5px] transition',
              role === r ? 'bg-sand font-medium text-ink' : 'text-muted hover:text-ink',
            )}
          >
            {label}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="mt-4 space-y-3">
        <label className="block">
          <span className="field-label">Full name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} required className="input" placeholder="Amira Khelifi" />
        </label>
        <label className="block">
          <span className="field-label">Email address</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            className="input"
            placeholder="you@example.com"
          />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="field-label">Password</span>
            <span className="relative block">
              <input
                type={show ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={6}
                className="input pr-9"
                placeholder="6+ characters"
              />
              <button
                type="button"
                onClick={() => setShow((v) => !v)}
                className="absolute top-1/2 right-3 -translate-y-1/2 text-muted-soft"
                aria-label="Toggle password"
              >
                {show ? <EyeOff size={13} /> : <Eye size={13} />}
              </button>
            </span>
          </label>
          <label className="block">
            <span className="field-label">City</span>
            <select value={city} onChange={(e) => setCity(e.target.value)} className="select">
              {TUNISIA_CITIES.map(
                (c) => (
                  <option key={c}>{c}</option>
                ),
              )}
            </select>
          </label>
        </div>

        {role === 'tenant' && (
          <div className="rounded-xl border border-line bg-white p-3.5">
            <p className="text-[9.5px] font-semibold tracking-[0.12em] text-forest uppercase">
              Your housing preferences
            </p>
            <p className="mt-1 text-[9.5px] leading-relaxed text-muted-soft">
              Tick what matters to you. Nothing is pre-selected, and you can change it later from
              your profile.
            </p>
            <div className="mt-2.5 grid gap-2.5 sm:grid-cols-2">
              <label className="block">
                <span className="field-label">Monthly budget (DT)</span>
                <input
                  value={prefs.budgetMax || ''}
                  onChange={(e) =>
                    setPrefs((p) => ({ ...p, budgetMax: Number(e.target.value.replace(/\D/g, '')) || 0 }))
                  }
                  inputMode="numeric"
                  className="input"
                  placeholder="700"
                />
              </label>
              <label className="block">
                <span className="field-label">Layout</span>
                <select
                  value={prefs.layout}
                  onChange={(e) => setPrefs((p) => ({ ...p, layout: e.target.value }))}
                  className="select"
                >
                  {['S+0', 'S+1', 'S+2', 'S+3', 'S+4'].map((l) => (
                    <option key={l}>{l}</option>
                  ))}
                </select>
              </label>
            </div>
            <div className="mt-2.5 space-y-1.5">
              {[
                ['Furnished', 'furnished'],
                ['Near public transport', 'nearMetro'],
                ['Quiet area', 'quiet'],
              ].map(([label, key]) => (
                <div
                  key={key}
                  className="flex items-center justify-between rounded-lg border border-line-soft px-3 py-2"
                >
                  <span className="text-[11px]">{label}</span>
                  <Switch
                    checked={Boolean(prefs[key as 'furnished' | 'nearMetro' | 'quiet'])}
                    onChange={(v) => setPrefs((p) => ({ ...p, [key]: v }))}
                    label={label}
                  />
                </div>
              ))}
            </div>
          </div>
        )}
        {error && <p className="rounded-lg bg-rose-soft px-3 py-2 text-[10.5px] text-rose-ink">{error}</p>}
        <p className="text-[9.5px] leading-relaxed text-muted-soft">
          By creating an account you accept the Homey terms. Your profile is stored securely in
          the Homey database and can be edited at any time.
        </p>
        <button type="submit" disabled={busy} className="btn btn-primary w-full">
          {busy ? 'Creating account…' : 'Create account'} <ArrowRight size={13} />
        </button>
      </form>

      <p className="mt-5 text-center text-[11px] text-muted">
        Already have an account?{' '}
        <Link to="/login" className="font-medium text-forest hover:underline">
          Sign in
        </Link>
      </p>
      <p className="mt-3 text-center text-[9px] text-muted-soft">
        Accounts and sessions are managed by the Django backend.
      </p>
    </AuthShell>
  )
}
