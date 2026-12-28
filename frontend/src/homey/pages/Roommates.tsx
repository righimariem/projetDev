import {
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  Building2,
  Check,
  Heart,
  Home,
  MapPin,
  Plus,
  Search,
  Sparkles,
  UserRound,
  Users,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { lifestyleOptions } from '../data'
import { backend } from '../api'
import type { ApiProposition } from '../api'
import { cn, money, scoreRoommate, TUNISIA_CITIES } from '../lib'
import { useCurrentUser, useDemo } from '../store'
import type { RoommateProfile } from '../types'
import { Avatar, Badge, Field, Modal, showToast } from '../ui'

export default function RoommatesPage() {
  const listings = useDemo((s) => s.listings)
  const roommates = useDemo((s) => s.roommates)
  const roommateScores = useDemo((s) => s.roommateScores)
  const refreshRoommates = useDemo((s) => s.refreshRoommates)
  const users = useDemo((s) => s.users)
  const prefs = useDemo((s) => s.prefs)
  const setPrefs = useDemo((s) => s.setPrefs)
  const startConversation = useDemo((s) => s.startConversation)
  const refreshConversations = useDemo((s) => s.refreshConversations)
  const user = useCurrentUser()
  const navigate = useNavigate()
  const resultsRef = useRef<HTMLDivElement>(null)

  const [searchParams] = useSearchParams()
  const [budget, setBudget] = useState(prefs.budgetMax ? String(prefs.budgetMax) : '')
  // « Just me » : budget strict. « With a roommate » : budget du duo = les deux budgets.
  const [budgetMode, setBudgetMode] = useState<'solo' | 'duo'>(() =>
    searchParams.get('binome') ? 'duo' : 'solo',
  )
  // « With roommates » : un budget par colocataire (liste dans ?binome=300,250).
  const [mateBudgets, setMateBudgets] = useState<string[]>(() => {
    const binome = searchParams.get('binome')
    return binome ? binome.split(',').slice(0, 8) : ['']
  })
  const matesTotal =
    budgetMode === 'duo' ? mateBudgets.reduce((sum, b) => sum + (Number(b) || 0), 0) : 0
  const matesCount = budgetMode === 'duo' ? mateBudgets.filter((b) => Number(b) > 0).length : 0
  const effectiveBudget = Number(budget) + matesTotal
  // Le budget filtre d'abord le loyer. La caution est une option à cocher.
  const [includeDeposit, setIncludeDeposit] = useState(() => searchParams.get('caution') === '1')
  const [city, setCity] = useState(prefs.city)
  const [layout, setLayout] = useState(prefs.layout)
  const [duration, setDuration] = useState('12 months')
  const [lifestyle, setLifestyle] = useState<string[]>(['Early bird', 'Tidy', 'Quiet evenings'])
  const [smoking, setSmoking] = useState('Non-smoker')
  const [pets, setPets] = useState('No pets')
  const [noise, setNoise] = useState('Quiet')
  const [notes, setNotes] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [selected, setSelected] = useState<RoommateProfile | null>(null)
  const [proposed, setProposed] = useState<string[]>([])
  const [incoming, setIncoming] = useState<ApiProposition[]>([])
  const [busyProposal, setBusyProposal] = useState<number | null>(null)
  const [pickerOpen, setPickerOpen] = useState(false)
  const [pickerLoading, setPickerLoading] = useState(false)
  const [pickerError, setPickerError] = useState('')
  const [pickerNotice, setPickerNotice] = useState('')

  const openPicker = async () => {
    // Visiteur : pas de liste de profils, il faut se connecter d'abord.
    if (!user) {
      navigate('/login?next=/roommates')
      return
    }
    setPickerOpen(true)
    setPickerError('')
    setPickerNotice('')
    setPickerLoading(true)
    try {
      await refreshRoommates()
    } catch {
      setPickerError('Could not load the tenant profiles. Check the connection and try again.')
    } finally {
      setPickerLoading(false)
    }
  }

  const me = roommates.find((r) => r.userId === user?.id)

  // Propositions de binôme reçues (à confirmer) et envoyées (déjà proposées).
  useEffect(() => {
    if (!user || user.role !== 'tenant') {
      setIncoming([])
      return
    }
    let alive = true
    backend
      .propositions()
      .then(({ data }) => {
        if (!alive) return
        setIncoming(
          data.filter((p) => String(p.destinataire.id) === user.id && p.statut === 'en_attente'),
        )
        const sent = data
          .filter((p) => String(p.expediteur.id) === user.id && p.statut === 'en_attente')
          .map((p) => String(p.destinataire.id))
        setProposed((prev) => Array.from(new Set([...prev, ...sent])))
      })
      .catch(() => undefined)
    return () => {
      alive = false
    }
  }, [user])

  const answerProposal = async (proposal: ApiProposition, action: 'accepter' | 'refuser') => {
    setBusyProposal(proposal.id)
    const name =
      `${proposal.expediteur.first_name} ${proposal.expediteur.last_name}`.trim() ||
      proposal.expediteur.username
    try {
      const { data } = await backend.respondProposal(proposal.id, action)
      setIncoming((prev) => prev.filter((p) => p.id !== proposal.id))
      if (action === 'refuser') {
        showToast(`Proposal from ${name.split(' ')[0]} declined.`)
        return
      }
      await refreshConversations().catch(() => undefined)
      showToast(
        `You and ${name.split(' ')[0]} are now roommates. The group chat with the owner is open.`,
      )
      if (data.conversation_id) navigate(`/messages/${data.conversation_id}`)
    } catch {
      showToast('The proposal could not be updated. Please try again.')
    } finally {
      setBusyProposal(null)
    }
  }

  const results = useMemo(
    () =>
      roommates
        .filter((r) => r.userId !== user?.id)
        .map((profile) => {
          const account = users.find((u) => u.id === profile.userId)
          const local = scoreRoommate(profile, { budgetMax: effectiveBudget, city, layout }, me)
          const persisted = roommateScores[profile.userId]
          return {
            profile,
            account,
            ...local,
            score: user?.role === 'tenant' && persisted !== undefined ? persisted : local.score,
          }
        })
        .sort((a, b) => b.score - a.score),
    [roommates, roommateScores, users, effectiveBudget, city, layout, me, user],
  )

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    // Visiteur : pas de propositions de matching, il faut se connecter d'abord.
    if (!user) {
      navigate('/login?next=/roommates')
      return
    }
    await setPrefs({ budgetMax: Number(budget), city, layout })
    if (user?.role === 'tenant') await refreshRoommates().catch(() => undefined)
    setSubmitted(true)
    setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80)
  }

  const propose = async (profile: RoommateProfile) => {
    if (!user) {
      navigate('/login?next=/roommates')
      return
    }
    const account = users.find((u) => u.id === profile.userId)
    if (!account) return
    try {
      await backend.proposeMatch(Number(account.id)).catch(() => undefined)
      await startConversation(
        account.id,
        undefined,
        `Hi ${account.name.split(' ')[0]}, I saw we were matched on Homey. Would you be open to a quick chat about sharing a flat?`,
      )
      setProposed((prev) => [...prev, profile.userId])
      showToast(`Match proposal sent to ${account.name.split(' ')[0]}.`)
    } catch {
      showToast('The proposal could not be sent. Please try again.')
    }
  }

  return (
    <div>
      <section className="border-b border-line bg-sand/50">
        <div className="container-page py-10">
          <p className="eyebrow">Roommates</p>
          <div className="mt-3 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h1 className="display max-w-[600px] text-[46px] leading-[1.02] sm:text-[54px]">
                Share a home with someone who fits.
              </h1>
              <p className="mt-3 max-w-[500px] text-[12.5px] leading-relaxed text-muted">
                Tell Homey how you live — budget, neighbourhood, habits — and see the people who
                line up with it. Every score comes with the reasons behind it.
              </p>
            </div>
            <Badge tone="green">
              <Sparkles size={10} /> 215 matches proposed last month
            </Badge>
          </div>
        </div>
      </section>

      <section className="container-page py-8">
        {incoming.length > 0 && (
          <div className="mb-5 rounded-2xl border border-[#bcd0bf] bg-[#fbfcf8] p-4 sm:p-5">
            <p className="eyebrow">Roommate confirmation</p>
            <h2 className="display mt-1 text-[26px]">Proposals waiting for your answer</h2>
            <p className="mt-1 text-[11px] text-muted">
              Confirm your roommate to open one group chat with you, your roommate and the owner.
            </p>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              {incoming.map((p) => {
                const name =
                  `${p.expediteur.first_name} ${p.expediteur.last_name}`.trim() ||
                  p.expediteur.username
                const account = users.find((u) => u.id === String(p.expediteur.id))
                return (
                  <article
                    key={p.id}
                    className="flex items-center gap-3 rounded-xl border border-line bg-white p-3"
                  >
                    <Avatar src={account?.avatar || p.expediteur.avatar || ''} name={name} size={42} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[12px] font-medium">{name}</p>
                      <p className="text-[10px] text-muted">
                        Compatibility {p.score}% · wants to share a home with you
                      </p>
                    </div>
                    <div className="flex shrink-0 gap-1.5">
                      <button
                        onClick={() => answerProposal(p, 'refuser')}
                        disabled={busyProposal === p.id}
                        className="btn btn-outline btn-sm"
                      >
                        Decline
                      </button>
                      <button
                        onClick={() => answerProposal(p, 'accepter')}
                        disabled={busyProposal === p.id}
                        className="btn btn-primary btn-sm"
                      >
                        <Check size={11} /> Confirm
                      </button>
                    </div>
                  </article>
                )
              })}
            </div>
          </div>
        )}

        <div className="grid gap-3 md:grid-cols-3">
          <Link to="/properties" className="card card-hover flex items-start gap-3 p-4">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-mint text-forest">
              <Home size={15} />
            </span>
            <div>
              <p className="text-[12.5px] font-medium">I’m looking for a property</p>
              <p className="mt-0.5 text-[10.5px] leading-relaxed text-muted">
                Browse verified rentals and explain what matters to you.
              </p>
            </div>
            <ArrowUpRight size={13} className="ml-auto shrink-0 text-muted" />
          </Link>
          <button
            onClick={() => document.getElementById('roommate-form')?.scrollIntoView({ behavior: 'smooth' })}
            className="card card-hover flex items-start gap-3 p-4 text-left"
          >
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-mint text-forest">
              <UserRound size={15} />
            </span>
            <div>
              <p className="text-[12.5px] font-medium">I’m looking for a roommate</p>
              <p className="mt-0.5 text-[10.5px] leading-relaxed text-muted">
                Match on budget, neighbourhood and the way you live.
              </p>
            </div>
          </button>
          <button
            onClick={() => {
              document.getElementById('roommate-form')?.scrollIntoView({ behavior: 'smooth' })
              showToast('Fill in the preferences below to see compatible people.')
            }}
            className="card card-hover flex items-start gap-3 border-[#bcd0bf] bg-[#fbfcf8] p-4 text-left"
          >
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-forest text-white">
              <Building2 size={15} />
            </span>
            <div>
              <p className="text-[12.5px] font-medium">I have a property and need a roommate</p>
              <p className="mt-0.5 text-[10.5px] leading-relaxed text-muted">
                Find someone to share your place, with a fair compatibility score.
              </p>
            </div>
            <BadgeCheck size={14} className="ml-auto shrink-0 text-forest" />
          </button>
        </div>

        <div className="mt-5 grid gap-5 lg:grid-cols-[1fr_300px]">
          <form id="roommate-form" onSubmit={submit} className="card p-5 sm:p-7">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="eyebrow">Your preferences</p>
                <h2 className="display mt-2 text-[32px]">Tell us how you live</h2>
                <p className="mt-1 text-[11.5px] text-muted">
                  The more you share, the more useful the match. You can change any of it later.
                </p>
              </div>
              <Badge tone="green">
                <Sparkles size={10} /> Owner search
              </Badge>
            </div>

            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              <Field label={budgetMode === 'duo' ? 'Your monthly budget (DT)' : 'Monthly budget (DT)'}>
                <input
                  value={budget}
                  onChange={(e) => setBudget(e.target.value.replace(/\D/g, ''))}
                  className="input"
                  placeholder="700"
                />
                <div className="mt-2 flex gap-1.5">
                  {([
                    ['solo', 'Just me'],
                    ['duo', 'With roommates'],
                  ] as const).map(([value, label]) => (
                    <button
                      key={value}
                      type="button"
                      onClick={() => setBudgetMode(value)}
                      className={cn('chip text-[10px]', budgetMode === value && 'chip-active')}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {budgetMode === 'duo' && (
                  <div className="mt-2 space-y-1.5">
                    {mateBudgets.map((value, index) => (
                      <div key={index} className="flex items-center gap-1.5">
                        <input
                          value={value}
                          onChange={(e) =>
                            setMateBudgets((prev) =>
                              prev.map((v, i) =>
                                (i === index ? e.target.value.replace(/\D/g, '') : v),
                              ),
                            )
                          }
                          placeholder={index === 0 ? "Roommate's budget (DT)" : `Roommate ${index + 1} budget (DT)`}
                          className="input"
                        />
                        {mateBudgets.length > 1 && (
                          <button
                            type="button"
                            onClick={() => setMateBudgets((prev) => prev.filter((_, i) => i !== index))}
                            className="shrink-0 text-muted-soft hover:text-rose-ink"
                            aria-label="Remove roommate"
                          >
                            <X size={12} />
                          </button>
                        )}
                      </div>
                    ))}
                    {mateBudgets.length < 8 && (
                      <button
                        type="button"
                        onClick={() => setMateBudgets((prev) => [...prev, ''])}
                        className="chip text-[10px]"
                      >
                        <Plus size={9} /> Add roommate
                      </button>
                    )}
                    {budget && (
                      <p className="mt-1 text-[10px] text-muted-soft">
                        Shared rent up to {money(effectiveBudget)} (your {money(Number(budget))} +{' '}
                        {money(matesTotal)}
                        {matesCount > 1 ? ` from ${matesCount} roommates` : ''}).
                      </p>
                    )}
                  </div>
                )}
                <label className="mt-2 flex items-start gap-2 text-[10px] text-muted">
                  <input
                    type="checkbox"
                    checked={includeDeposit}
                    onChange={(e) => setIncludeDeposit(e.target.checked)}
                    className="mt-0.5 accent-[#1f4b3a]"
                  />
                  Include deposit (cautionnement) in budget
                </label>
              </Field>
              <Field label="Preferred location">
                <select value={city} onChange={(e) => setCity(e.target.value)} className="select">
                  {TUNISIA_CITIES.map(
                    (c) => (
                      <option key={c}>{c}</option>
                    ),
                  )}
                </select>
              </Field>
              <Field label="Property layout">
                <select value={layout} onChange={(e) => setLayout(e.target.value)} className="select">
                  {['S+0', 'S+1', 'S+2', 'S+3', 'S+4'].map((l) => (
                    <option key={l}>{l}</option>
                  ))}
                </select>
              </Field>
              <Field label="Rental duration">
                <select value={duration} onChange={(e) => setDuration(e.target.value)} className="select">
                  {['6 months', '12 months', '24 months', 'Flexible'].map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </select>
              </Field>
            </div>

            <div className="mt-4">
              <p className="field-label">Lifestyle</p>
              <div className="flex flex-wrap gap-1.5">
                {lifestyleOptions.map((l) => {
                  const active = lifestyle.includes(l)
                  return (
                    <button
                      key={l}
                      type="button"
                      onClick={() =>
                        setLifestyle((prev) => (active ? prev.filter((x) => x !== l) : [...prev, l]))
                      }
                      className={cn('chip', active && 'chip-active')}
                    >
                      {l}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <Field label="Smoking">
                <select value={smoking} onChange={(e) => setSmoking(e.target.value)} className="select">
                  <option>Non-smoker</option>
                  <option>Smoker</option>
                  <option>Outside only</option>
                </select>
              </Field>
              <Field label="Pets">
                <select value={pets} onChange={(e) => setPets(e.target.value)} className="select">
                  <option>No pets</option>
                  <option>Cat</option>
                  <option>Dog</option>
                  <option>Fine with pets</option>
                </select>
              </Field>
              <Field label="Noise at home">
                <select value={noise} onChange={(e) => setNoise(e.target.value)} className="select">
                  <option>Quiet</option>
                  <option>Relaxed</option>
                  <option>Lively</option>
                </select>
              </Field>
            </div>

            <Field label="Anything else? (optional)" className="mt-4">
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={3}
                placeholder="For example: I’d prefer a flatmate with two bathrooms, or someone who works during the day."
                className="textarea"
              />
            </Field>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <p className="text-[9.5px] text-muted-soft">
                Your preferences are saved to your Homey profile and used by the matching engine.
              </p>
              <button type="submit" className="btn btn-primary">
                <Search size={13} /> Find my matches
              </button>
            </div>
          </form>

          <aside className="space-y-3">
            <div className="rounded-2xl bg-[#f7f4ec] p-4">
              <p className="flex items-center gap-1.5 text-[10px] font-semibold tracking-[0.12em] text-clay uppercase">
                <Sparkles size={10} /> How matching works
              </p>
              <ol className="mt-3 space-y-2.5">
                {[
                  'We compare budget, area and property layout first.',
                  'Lifestyle, schedule, guests and habits adjust the score.',
                  'Only shared preferences are shown on a public profile.',
                  'You decide whether to propose a match. Nothing is automatic.',
                ].map((step, i) => (
                  <li key={step} className="flex gap-2 text-[10.5px] leading-relaxed text-muted">
                    <span className="font-display text-[14px] leading-none text-clay">{i + 1}</span>
                    {step}
                  </li>
                ))}
              </ol>
            </div>
            <div className="card p-4">
              <p className="text-[11px] font-medium">Good to know</p>
              <p className="mt-1 text-[10.5px] leading-relaxed text-muted">
                A high score is a conversation starter, not a guarantee. Always meet before
                signing anything together, and agree in writing how rent and bills are split.
              </p>
              <Link to="/how-it-works" className="mt-2 inline-flex items-center gap-1 text-[10.5px] font-medium text-forest">
                Read the rental guide <ArrowRight size={10} />
              </Link>
            </div>
            {/* <div className="card p-4">
              <div className="flex -space-x-2">
                {['rania', 'yosra', 'amine', 'nour'].map((id) => (
                  <Avatar key={id} src={`/photos/avatar-${id}.jpg`} size={30} className="ring-2 ring-white" />
                ))}
              </div>
              <p className="mt-2 text-[10.5px] leading-relaxed text-muted">
                215 roommate matches were proposed on Homey last month. 128 moved forward to a
                conversation.
              </p>
            </div> */}
          </aside>
        </div>

        <div ref={resultsRef}>
          {submitted ? (
            <>
              <div className="mt-10 flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className="eyebrow">Your matches</p>
                  <h2 className="display mt-2 text-[34px]">{results.length} people line up with you</h2>
                  <p className="mt-1 text-[11.5px] text-muted">
                    Sorted by compatibility. Each score comes with the reasons behind it.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void openPicker()}
                    className="btn btn-primary btn-sm"
                  >
                    <Heart size={12} /> Propose match
                  </button>
                  <Badge tone="green">
                    <MapPin size={10} /> {city} · {money(effectiveBudget)}
                    {budgetMode === 'duo' && ' (group)'}
                  </Badge>
                </div>
              </div>

              <div className="mt-5 grid gap-4 md:grid-cols-2">
                {results.map(({ profile, account, score, reasons }) => {
                  const shared = profile.lifestyle.filter((l) => lifestyle.includes(l))
                  return (
                    <article key={profile.userId} className="card p-4">
                      <div className="flex items-start gap-3">
                        <Avatar src={account?.avatar} name={account?.name} size={52} />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <p className="text-[14px] font-medium">
                              {account?.name.split(' ')[0]} · {profile.age}
                            </p>
                            {account?.verified && <BadgeCheck size={13} className="text-forest" />}
                          </div>
                          <p className="truncate text-[10.5px] text-muted">{profile.job}</p>
                          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10.5px] text-muted">
                            <span className="flex items-center gap-1">
                              <MapPin size={10} /> {profile.city}
                            </span>
                            <span className="flex items-center gap-1">
                              <Building2 size={10} /> {money(profile.budget)}
                            </span>
                          </p>
                        </div>
                        <MatchPill score={score} />
                      </div>
                      <p className="mt-3 line-clamp-2 text-[11px] leading-relaxed text-muted">{profile.bio}</p>
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {profile.lifestyle.map((l) => (
                          <span key={l} className="chip">
                            {l}
                          </span>
                        ))}
                        <span className="chip">{profile.pets === 'No pets' ? 'No pets' : profile.pets}</span>
                      </div>
                      <div className="mt-3 rounded-lg bg-[#faf8f1] p-3">
                        <p className="text-[9px] font-semibold tracking-[0.12em] text-muted uppercase">
                          You both want
                        </p>
                        <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1">
                          {(shared.length ? shared : lifestyle.slice(0, 2))
                            .concat(['Furnished room', 'Near metro'])
                            .slice(0, 4)
                            .map((tag) => (
                              <span key={tag} className="flex items-center gap-1 text-[10px] text-muted">
                                <Check size={10} className="text-forest" /> {tag}
                              </span>
                            ))}
                        </div>
                      </div>
                      <div className="mt-3 flex items-center justify-between gap-2">
                        <button
                          onClick={() => setSelected(profile)}
                          className="btn btn-outline btn-sm flex-1"
                        >
                          View profile
                        </button>
                        <button
                          onClick={() => void openPicker()}
                          className="btn btn-primary btn-sm flex-1"
                        >
                          <Heart size={12} /> Propose match
                        </button>
                      </div>
                      {reasons.length > 0 && (
                        <p className="mt-2 text-[9.5px] text-muted-soft">
                          {reasons.slice(0, 3).join(' · ')}
                        </p>
                      )}
                    </article>
                  )
                })}
              </div>

            </>
          ) : (
            <div className="mt-8 rounded-2xl border border-dashed border-line bg-white/60 p-8 text-center">
              <Search size={20} className="mx-auto text-muted-soft" />
              <p className="mt-2 font-display text-2xl">Your matches will appear here</p>
              <p className="mt-1 text-[11.5px] text-muted">
                {user
                  ? 'Set your preferences above and choose “Find my matches”.'
                  : 'Log in as a tenant to see the roommates that match your preferences.'}
              </p>
              {!user && (
                <Link to="/login?next=/roommates" className="btn btn-primary btn-sm mt-4">
                  Log in
                </Link>
              )}
            </div>
          )}
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-white p-4">
          <div>
            <p className="flex items-center gap-1.5 text-[11px] font-medium">
              <Users size={12} /> Searching together?
            </p>
            <p className="mt-1 text-[11px] text-muted">
              Homey adds every roommate's budget for a shared search.{' '}
              {(budgetMode === 'duo' && matesTotal > 0) || results[0] ? (
                <span className="font-medium text-forest">
                  {money(
                    Number(budget) +
                      (budgetMode === 'duo' && matesTotal > 0
                        ? matesTotal
                        : (results[0]?.profile.budget ?? 0)),
                  )}{' '}
                  for the group.
                </span>
              ) : null}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
          {user?.role === 'tenant' && (
            <Link to="/groups" className="btn btn-outline btn-sm">
              <Users size={12} /> Manage my groups
            </Link>
          )}
          <Link
            to={`/properties?${new URLSearchParams({
              ...(budget ? { budget } : {}),
              caution: includeDeposit ? '1' : '0',
              // Le budget d'un colocataire n'est ajouté qu'en mode « With roommates ».
              ...(budgetMode === 'duo' && matesTotal > 0
                ? { binome: mateBudgets.filter((b) => Number(b) > 0).join(',') }
                : {}),
            }).toString()}`}
            className="btn btn-primary btn-sm"
          >
            <Home size={12} /> Browse shared homes
          </Link>
          </div>
        </div>
      </section>

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected ? `${users.find((u) => u.id === selected.userId)?.name}` : 'Profile'}
      >
        {selected && (
          <div>
            <div className="flex items-center gap-4">
              <Avatar
                src={users.find((u) => u.id === selected.userId)?.avatar}
                name={users.find((u) => u.id === selected.userId)?.name}
                size={64}
              />
              <div>
                <p className="font-display text-2xl">{selected.age} years old</p>
                <p className="text-[11px] text-muted">{selected.job}</p>
                <p className="mt-1 flex items-center gap-1 text-[11px] text-muted">
                  <MapPin size={11} /> {selected.city} · {money(selected.budget)}
                </p>
              </div>
            </div>
            <p className="mt-4 text-[12px] leading-relaxed text-muted">{selected.bio}</p>
            <div className="mt-4 grid grid-cols-2 gap-2 text-[11px]">
              {[
                ['Layout', selected.layout],
                ['Duration', selected.duration],
                ['Smoking', selected.smoking],
                ['Pets', selected.pets],
                ['At home', selected.noise],
                ['Lifestyle', selected.lifestyle.join(', ')],
              ].map(([k, v]) => (
                <div key={k} className="rounded-lg bg-sand/60 px-3 py-2">
                  <p className="text-[9px] tracking-[0.1em] text-muted uppercase">{k}</p>
                  <p className="mt-0.5">{v}</p>
                </div>
              ))}
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button onClick={() => setSelected(null)} className="btn btn-outline">
                Close
              </button>
              <button
                onClick={() => {
                  void openPicker()
                  setSelected(null)
                }}
                className="btn btn-primary"
              >
                <Heart size={13} /> Propose match
              </button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        title="Propose a match"
        wide
      >
        <p className="text-[11px] text-muted">
          All tenants with their compatibility score. Choose one to send a match proposal.
        </p>
        {pickerNotice && (
          <p className="mt-2 rounded-lg bg-amber-soft px-3 py-2 text-[10.5px] text-amber-ink">
            {pickerNotice}{' '}
            <Link to="/login?next=/roommates" className="font-medium underline">
              Log in
            </Link>
          </p>
        )}
        {pickerLoading && (
          <p className="mt-3 text-[11px] text-muted">Loading tenant profiles…</p>
        )}
        {pickerError && (
          <div className="mt-3 rounded-lg bg-rose-soft px-3 py-2 text-[10.5px] text-rose-ink">
            {pickerError}{' '}
            <button type="button" onClick={() => void openPicker()} className="font-medium underline">
              Retry
            </button>
          </div>
        )}
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {!pickerLoading && !pickerError && results.length === 0 && (
            <div className="sm:col-span-2 rounded-lg bg-sand/60 px-3 py-2 text-[11px] text-muted">
              No tenant profiles are available yet.{' '}
              <button type="button" onClick={() => void openPicker()} className="font-medium text-forest underline">
                Reload
              </button>
            </div>
          )}
          {!pickerLoading && results.map(({ profile, account, score }) => (
            <article
              key={profile.userId}
              className="flex items-center gap-3 rounded-xl border border-line bg-white p-3"
            >
              <Avatar src={account?.avatar} name={account?.name} size={38} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-[12px] font-medium">
                  {account?.name ?? 'Homey member'}
                </p>
                <p className="truncate text-[10px] text-muted">
                  {profile.city} · {money(profile.budget)}
                </p>
              </div>
              <MatchPill score={score} />
              <button
                type="button"
                onClick={() => {
                  if (!user) {
                    navigate('/login?next=/roommates')
                    return
                  }
                  if (proposed.includes(profile.userId)) return
                  void propose(profile)
                }}
                disabled={proposed.includes(profile.userId)}
                className="btn btn-primary btn-sm shrink-0"
              >
                <Heart size={11} />
                {proposed.includes(profile.userId) ? 'Proposed' : 'Propose'}
              </button>
            </article>
          ))}
        </div>
      </Modal>

      <section className="container-page pb-4">
        <div className="rounded-2xl border border-line bg-white p-4 text-[10.5px] text-muted">
          {listings.filter((l) => l.status === 'published').length} published homes ·{' '}
          {roommates.length} roommate profiles with saved preferences · scores are advisory, not a
          promise of suitability.
        </div>
      </section>
    </div>
  )
}

function MatchPill({ score }: { score: number }) {
  return (
    <span className="shrink-0 rounded-full bg-forest px-2.5 py-1 text-[10px] font-medium text-white">
      {score}%
    </span>
  )
}
