import { Megaphone, ShieldCheck, Wallet } from 'lucide-react'
import { useEffect, useState } from 'react'
import { backend } from '../../api'
import type { ApiBoostStatus } from '../../api'
import { cn, money } from '../../lib'
import { useDemo } from '../../store'
import type { Listing } from '../../types'
import { Badge, Modal, showToast } from '../../ui'

const dayLabel = (iso: string | null | undefined) =>
  iso
    ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
    : ''

// Achat d'un boost : le propriétaire paie 20 DT (D17, Flouci ou virement),
// déclare la référence de sa transaction, puis un admin vérifie et active.
export default function BoostModal({
  listing,
  onClose,
}: {
  listing: Listing | null
  onClose: () => void
}) {
  const refreshListings = useDemo((s) => s.refreshListings)
  const [info, setInfo] = useState<ApiBoostStatus | null>(null)
  const [method, setMethod] = useState('d17')
  const [reference, setReference] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = (id: string) =>
    backend
      .boostStatus(id)
      .then(({ data }) => setInfo(data))
      .catch(() => setError('Unable to load the boost options.'))

  useEffect(() => {
    if (!listing) return
    setInfo(null)
    setReference('')
    setError('')
    setBusy(false)
    setMethod('d17')
    void load(listing.id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listing])

  const submit = async () => {
    if (!listing) return
    if (reference.trim().length < 4) {
      setError('Enter the transaction reference from your payment (4 characters minimum).')
      return
    }
    setBusy(true)
    setError('')
    try {
      await backend.requestBoost(listing.id, {
        methode: method,
        reference_paiement: reference.trim(),
      })
      await load(listing.id)
      await refreshListings().catch(() => undefined)
      showToast('Payment sent. Your listing is featured now — Homey checks the payment.')
    } catch (err) {
      const data = (err as { response?: { data?: Record<string, unknown> } }).response?.data
      const detail = data?.detail ?? data?.reference_paiement
      setError(typeof detail === 'string' ? detail : 'Unable to send the payment.')
    } finally {
      setBusy(false)
    }
  }

  const pending = info?.demande_en_attente ?? null
  const methodLabel =
    info?.methodes.find(([value]) => value === pending?.methode)?.[1] ??
    pending?.methode.toUpperCase() ??
    ''

  return (
    <Modal open={Boolean(listing)} onClose={onClose} title="Boost this listing">
      {listing && (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-2xl border border-line bg-white p-4">
            <img
              src={listing.photos[0]}
              alt=""
              className="h-16 w-20 shrink-0 rounded-lg object-cover"
            />
            <div className="min-w-0">
              <p className="truncate text-[12px] font-medium">{listing.title}</p>
              <p className="truncate text-[10px] text-muted">
                {listing.neighbourhood}, {listing.city} · {money(listing.rent)} / month
              </p>
              <Badge tone="amber" className="mt-1.5">
                <Megaphone size={10} /> {info?.duree_jours ?? 7} days at the top
              </Badge>
            </div>
          </div>

          <ul className="space-y-1.5 text-[11px] leading-relaxed text-muted">
            <li>· Your listing goes first in Explore and AI tenant search right after you send the payment reference.</li>
            <li>· A “Featured” badge shows it is a sponsored placement.</li>
            <li>
              · {money(info?.prix ?? 20)} for {info?.duree_jours ?? 7} days, paid once. No
              subscription.
            </li>
          </ul>

          {!info && !error && <p className="text-[11px] text-muted">Loading…</p>}

          {info?.boost_actif && !pending && (
            <div className="rounded-xl bg-mint px-4 py-3">
              <p className="text-[11.5px] font-medium text-forest">
                Boost active until {dayLabel(info.expire_le)}
              </p>
              <p className="mt-0.5 text-[10px] text-forest/80">
                You can buy a new boost after this date.
              </p>
            </div>
          )}

          {info && pending && (
            <div className="rounded-xl bg-amber-soft px-4 py-3">
              <p className="text-[11.5px] font-medium text-amber-ink">
                {info.boost_actif
                  ? 'Payment sent — your listing is featured while Homey checks it'
                  : 'Payment sent — waiting for Homey to check it'}
              </p>
              <p className="mt-0.5 text-[10px] text-amber-ink/80">
                {methodLabel} · reference {pending.reference_paiement}.{' '}
                {info.boost_actif && info.expire_le
                  ? `Your listing shows first with the Featured badge until ${dayLabel(info.expire_le)}.`
                  : 'The boost starts when the payment is validated.'}
              </p>
            </div>
          )}

          {info && !info.boost_actif && !pending && (
            <>
              <div>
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
              <div className="rounded-xl border border-line bg-white px-4 py-3 text-[11px] leading-relaxed">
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
              <label className="block">
                <span className="field-label">Transaction reference</span>
                <input
                  value={reference}
                  onChange={(e) => setReference(e.target.value)}
                  placeholder="e.g. TX-2026-004512"
                  className="input"
                />
              </label>
              {error && (
                <p className="rounded-lg bg-rose-soft px-3 py-2 text-[10.5px] text-rose-ink">
                  {error}
                </p>
              )}
              <button
                onClick={submit}
                disabled={busy}
                className="btn btn-primary btn-sm w-full justify-center"
              >
                <Megaphone size={12} />{' '}
                {busy ? 'Sending…' : `Send payment of ${money(info.prix)} for verification`}
              </button>
              <p className="flex items-start gap-1.5 text-[9.5px] leading-relaxed text-muted-soft">
                <ShieldCheck size={11} className="mt-0.5 shrink-0 text-forest" />
                The boost is live as soon as you send the reference. A Homey admin checks the
                transaction afterwards and can stop the boost if the payment is not found.
              </p>
            </>
          )}

          {error && !info && (
            <p className="rounded-lg bg-rose-soft px-3 py-2 text-[10.5px] text-rose-ink">
              {error}
            </p>
          )}
        </div>
      )}
    </Modal>
  )
}
