import { BarChart3, Check, Crown, Megaphone, ShieldCheck, Wallet } from 'lucide-react'
import { useEffect, useState } from 'react'
import { backend } from '../../api'
import type { ApiProStatus } from '../../api'
import { cn, money } from '../../lib'
import { useDemo } from '../../store'
import { Badge, showToast, StatCard } from '../../ui'

const dayLabel = (iso: string | null | undefined) =>
  iso
    ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
    : ''

// Avantages de l'abonnement Pro, dans l'ordre où ils sont expliqués.
const benefits = [
  {
    icon: Megaphone,
    title: 'Unlimited listings',
    text: 'The free plan stops at 3 listings. Pro removes the limit: publish as many homes as you manage.',
  },
  {
    icon: BarChart3,
    title: 'Detailed statistics',
    text: 'For each listing: views, saves, interested tenants and visit requests — real numbers from the database.',
  },
  {
    icon: Crown,
    title: 'Pro badge',
    text: 'A “Pro” badge appears on your owner profile and next to your name on each listing, so tenants see you are a serious owner.',
  },
  {
    icon: ShieldCheck,
    title: 'Priority replies to requests',
    text: 'When you answer a visit request, the tenant receives a “Priority reply” notification.',
  },
] as const

// Abonnement Pro : 49 DT par mois. Même logique que le Boost : le
// propriétaire paie (D17, Flouci ou virement), déclare la référence de sa
// transaction, et les avantages Pro démarrent tout de suite pour 30 jours.
// Un administrateur vérifie le paiement ensuite (valider ou refuser).
export default function OwnerPro() {
  const [info, setInfo] = useState<ApiProStatus | null>(null)
  const [method, setMethod] = useState('d17')
  const [reference, setReference] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = () =>
    backend
      .proStatus()
      .then(({ data }) => {
        setInfo(data)
        setError('')
      })
      .catch(() => setError('Unable to load the Pro plan.'))

  useEffect(() => {
    void load()
  }, [])

  const submit = async () => {
    if (reference.trim().length < 4) {
      setError('Enter the transaction reference from your payment (4 characters minimum).')
      return
    }
    setBusy(true)
    setError('')
    try {
      await backend.requestPro({ methode: method, reference_paiement: reference.trim() })
      await load()
      // Recharge le profil : le badge Pro et la limite d'annonces changent.
      await useDemo.getState().hydrate().catch(() => undefined)
      setReference('')
      showToast('Payment sent. Your Pro plan is active now — Homey checks the payment.')
    } catch (err) {
      const data = (err as { response?: { data?: Record<string, unknown> } }).response?.data
      const detail = data?.detail ?? data?.reference_paiement
      setError(typeof detail === 'string' ? detail : 'Unable to send the Pro payment.')
    } finally {
      setBusy(false)
    }
  }

  const pending = info?.demande_en_attente ?? null
  const methodLabel =
    info?.methodes.find(([value]) => value === pending?.methode)?.[1] ??
    pending?.methode.toUpperCase() ??
    ''
  const used = info?.annonces_utilisees ?? 0
  const limit = info?.limite_gratuite ?? 3

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow flex items-center gap-2">
            Owner workspace
            {info?.pro_actif && (
              <Badge tone="amber">
                <Crown size={10} /> Pro
              </Badge>
            )}
          </p>
          <h1 className="display mt-2 text-[38px] leading-none">Homey Pro for owners</h1>
          <p className="mt-2 max-w-[620px] text-[12px] text-muted">
            {money(info?.prix ?? 49)} per month. More listings, real statistics, a Pro badge and
            priority replies. Free plan: {limit} listings maximum.
          </p>
        </div>
        <Badge tone={info?.pro_actif ? 'green' : 'sand'}>
          {info?.pro_actif ? `Pro until ${dayLabel(info.pro_jusqu_a)}` : 'Free plan'}
        </Badge>
      </div>

      {!info && !error && <p className="mt-6 text-[11px] text-muted">Loading…</p>}
      {error && !info && (
        <p className="mt-6 rounded-xl bg-rose-soft px-4 py-3 text-[11px] text-rose-ink">{error}</p>
      )}

      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <StatCard
          label="Current plan"
          value={info?.pro_actif ? 'Pro' : 'Free'}
          icon={<Crown size={14} />}
          hint={info?.pro_actif ? 'all advantages active' : `${limit} listings maximum`}
        />
        <StatCard
          label="Listings used"
          value={info?.pro_actif ? used : `${used} / ${limit}`}
          icon={<Megaphone size={14} />}
          hint={info?.pro_actif ? 'unlimited on Pro' : `${Math.max(0, limit - used)} left on the free plan`}
        />
        <StatCard
          label="Pro price"
          value={`${money(info?.prix ?? 49)}`}
          icon={<Wallet size={14} />}
          hint={`${info?.duree_jours ?? 30} days · paid once`}
        />
      </div>

      <div className="mt-5 grid gap-4 lg:grid-cols-[1.2fr_1fr]">
        <div className="space-y-4">
          <div className="card p-5 sm:p-6">
            <p className="text-[9.5px] font-semibold tracking-[0.13em] text-muted uppercase">
              What Pro gives you
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {benefits.map((b) => (
                <div key={b.title} className="rounded-xl border border-line bg-white p-3.5">
                  <p className="flex items-center gap-1.5 text-[11.5px] font-medium">
                    <b.icon size={12} className="text-forest" /> {b.title}
                  </p>
                  <p className="mt-1 text-[10px] leading-relaxed text-muted">{b.text}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-5 sm:p-6">
            <p className="text-[12px] font-medium">How the Pro subscription works</p>
            <ol className="mt-2 space-y-1.5 text-[10.5px] leading-relaxed text-muted">
              <li>1. You pay {money(info?.prix ?? 49)} by D17, Flouci or bank transfer.</li>
              <li>
                2. You enter the transaction reference below. As soon as it is sent, your plan
                becomes Pro for 30 days.
              </li>
              <li>
                3. A Homey administrator checks the payment. If it is not found, the plan returns
                to Free.
              </li>
              <li>
                4. At the end of the 30 days, the plan returns to Free automatically. You can
                subscribe again at any time.
              </li>
            </ol>
          </div>
        </div>

        <div className="space-y-4">
          {info?.pro_actif && !pending && (
            <div className="rounded-2xl bg-mint px-4 py-3.5">
              <p className="flex items-center gap-1.5 text-[11.5px] font-medium text-forest">
                <Check size={12} /> Pro plan active until {dayLabel(info.pro_jusqu_a)}
              </p>
              <p className="mt-1 text-[10px] leading-relaxed text-forest/80">
                Your listings are unlimited. You can subscribe again after this date.
              </p>
            </div>
          )}

          {info && pending && (
            <div className="rounded-2xl bg-amber-soft px-4 py-3.5">
              <p className="text-[11.5px] font-medium text-amber-ink">
                {info.pro_actif
                  ? 'Payment sent — your Pro plan is active while Homey checks it'
                  : 'Payment sent — waiting for Homey to check it'}
              </p>
              <p className="mt-1 text-[10px] leading-relaxed text-amber-ink/80">
                {methodLabel} · reference {pending.reference_paiement}.{' '}
                {info.pro_actif && info.pro_jusqu_a
                  ? `Your Pro advantages run until ${dayLabel(info.pro_jusqu_a)}.`
                  : 'The Pro plan starts when the payment is validated.'}
              </p>
            </div>
          )}

          {info && !info.pro_actif && !pending && (
            <div className="card p-5">
              <p className="text-[12px] font-medium">Subscribe to Pro</p>
              <p className="mt-1 text-[10px] leading-relaxed text-muted">
                {used >= limit
                  ? `You use ${used} of ${limit} free listings. Go Pro to publish more.`
                  : `You use ${used} of ${limit} free listings.`}
              </p>

              <div className="mt-3">
                <p className="field-label">Payment method</p>
                <div className="flex flex-wrap gap-1.5">
                  {info.methodes.map(([value, label]) => (
                    <button
                      key={value}
                      type="button"
                      onClick={() => setMethod(value)}
                      className={cn('chip text-[10.5px]', method === value && 'chip-active')}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="mt-3 rounded-xl border border-line bg-white px-4 py-3 text-[11px] leading-relaxed">
                <p className="flex items-center gap-1.5 font-medium">
                  <Wallet size={12} className="text-forest" /> Pay {money(info.prix)} by{' '}
                  {info.methodes.find(([value]) => value === method)?.[1] ?? method}
                </p>
                <p className="mt-1 text-muted">
                  Send {money(info.prix)} to the Homey account{' '}
                  <span className="font-medium text-ink">{info.numero_paiement || '—'}</span>, then
                  enter the transaction reference below.
                </p>
              </div>

              <label className="mt-3 block">
                <span className="field-label">Transaction reference</span>
                <input
                  value={reference}
                  onChange={(e) => setReference(e.target.value)}
                  placeholder="e.g. TX-2026-008741"
                  className="input"
                />
              </label>

              {error && (
                <p className="mt-3 rounded-lg bg-rose-soft px-3 py-2 text-[10.5px] text-rose-ink">
                  {error}
                </p>
              )}

              <button
                onClick={submit}
                disabled={busy}
                className="btn btn-primary btn-sm mt-3 w-full justify-center"
              >
                <Crown size={12} />{' '}
                {busy ? 'Sending…' : `Send payment of ${money(info.prix)} for verification`}
              </button>
              <p className="mt-2 flex items-start gap-1.5 text-[9.5px] leading-relaxed text-muted-soft">
                <ShieldCheck size={11} className="mt-0.5 shrink-0 text-forest" />
                Pro starts as soon as you send the reference. A Homey admin checks the transaction
                afterwards and can return the account to Free if the payment is not found.
              </p>
            </div>
          )}

          {info?.dernier_abonnement?.statut === 'refuse' && !pending && !info.pro_actif && (
            <div className="rounded-2xl border border-line bg-white px-4 py-3 text-[10px] leading-relaxed text-muted">
              Your last Pro payment (ref. {info.dernier_abonnement.reference_paiement}) was not
              found. You can send a new payment at any time.
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
