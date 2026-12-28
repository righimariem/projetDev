import {
  Check,
  Crown,
  Home,
  LogOut,
  MessageSquare,
  Plus,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { backend } from '../api'
import type {
  ApiGroup,
  ApiGroupInvitation,
  ApiGroupReco,
  ApiSuggestion,
} from '../api'
import { money } from '../lib'
import { useCurrentUser, useDemo } from '../store'
import { Avatar, Badge, EmptyState, Modal, showToast } from '../ui'

const fullName = (u?: { first_name?: string; last_name?: string; username?: string } | null) =>
  `${u?.first_name ?? ''} ${u?.last_name ?? ''}`.trim() || u?.username || 'Homey member'

export default function GroupsPage() {
  const user = useCurrentUser()
  const navigate = useNavigate()
  const refreshConversations = useDemo((s) => s.refreshConversations)
  const [groups, setGroups] = useState<ApiGroup[]>([])
  const [invitations, setInvitations] = useState<ApiGroupInvitation[]>([])
  const [candidates, setCandidates] = useState<ApiSuggestion[]>([])
  const [loading, setLoading] = useState(true)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [inviteFor, setInviteFor] = useState<ApiGroup | null>(null)
  const [recoFor, setRecoFor] = useState<ApiGroup | null>(null)
  const [recos, setRecos] = useState<ApiGroupReco[]>([])
  const [recoInfo, setRecoInfo] = useState<{
    budget_total: number | null
    nb_membres: number
    ville: string | null
  } | null>(null)
  const [recoLoading, setRecoLoading] = useState(false)
  const [contactBusy, setContactBusy] = useState<string | null>(null)

  const isTenant = user?.role === 'tenant'

  const load = useCallback(async () => {
    if (!isTenant) {
      setLoading(false)
      return
    }
    try {
      const [groupsRes, invRes, suggRes] = await Promise.all([
        backend.groups().catch(() => null),
        backend.groupInvitations().catch(() => null),
        backend.suggestions().catch(() => null),
      ])
      if (groupsRes) setGroups(groupsRes.data)
      if (invRes) setInvitations(invRes.data.invitations)
      if (suggRes) setCandidates(suggRes.data.suggestions)
    } finally {
      setLoading(false)
    }
  }, [isTenant])

  useEffect(() => {
    void load()
  }, [load, user?.id])

  const createGroup = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!user) {
      navigate('/login?next=/groups')
      return
    }
    const nom = name.trim() || 'Our shared home'
    setBusy('create')
    try {
      await backend.createGroup(nom)
      setName('')
      showToast(`Group "${nom}" created. Invite a roommate now.`)
      await load()
    } catch {
      showToast('The group could not be created. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  const answerInvitation = async (inv: ApiGroupInvitation, action: 'accepter' | 'refuser') => {
    setBusy(`inv-${inv.membre_id}`)
    try {
      await backend.respondGroupInvitation(inv.membre_id, action)
      setInvitations((prev) => prev.filter((i) => i.membre_id !== inv.membre_id))
      showToast(
        action === 'accepter'
          ? `You joined "${inv.groupe.nom}".`
          : `Invitation to "${inv.groupe.nom}" declined.`,
      )
      if (action === 'accepter') await load()
    } catch {
      showToast('The invitation could not be updated. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  const invite = async (group: ApiGroup, candidate: ApiSuggestion) => {
    setBusy(`invite-${group.id}-${candidate.profil.id}`)
    try {
      await backend.inviteMember(group.id, candidate.profil.id)
      showToast(`Invitation sent to ${fullName(candidate.profil).split(' ')[0]}.`)
      await load()
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
      showToast(typeof detail === 'string' ? detail : 'The invitation could not be sent.')
    } finally {
      setBusy(null)
    }
  }

  const openChat = async (group: ApiGroup) => {
    setBusy(`chat-${group.id}`)
    try {
      const { data } = await backend.openGroupConversation(group.id)
      await refreshConversations().catch(() => undefined)
      navigate(`/messages/${data.id}`)
    } catch {
      showToast('The group chat could not be opened. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  const openRecos = async (group: ApiGroup) => {
    setRecoFor(group)
    setRecos([])
    setRecoInfo(null)
    setRecoLoading(true)
    try {
      const { data } = await backend.groupRecommendations(group.id)
      setRecos(data.resultats)
      setRecoInfo({
        budget_total: data.profil_groupe.budget_total,
        nb_membres: data.profil_groupe.nb_membres,
        ville: data.profil_groupe.ville,
      })
    } catch {
      showToast('Group recommendations are not available right now.')
    } finally {
      setRecoLoading(false)
    }
  }

  const contactOwner = async (group: ApiGroup, logement: ApiGroupReco['logement']) => {
    setContactBusy(String(logement.id))
    try {
      const details: string[] = []
      if (recoInfo?.nb_membres) {
        details.push(`${recoInfo.nb_membres} member${recoInfo.nb_membres > 1 ? 's' : ''}`)
      }
      if (recoInfo?.budget_total) details.push(`combined budget ${money(recoInfo.budget_total)}`)
      const message =
        `Hello, the group "${group.nom}"${details.length ? ` (${details.join(', ')})` : ''} ` +
        `is interested in "${logement.titre}". Could we discuss it?`
      const { data } = await backend.contactGroupOwner(group.id, String(logement.id), message)
      await refreshConversations().catch(() => undefined)
      setRecoFor(null)
      showToast(`Message sent to the owner as "${group.nom}".`)
      navigate(`/messages/${data.id}`)
    } catch {
      showToast('The owner could not be contacted. Please try again.')
    } finally {
      setContactBusy(null)
    }
  }

  const leaveGroup = async (group: ApiGroup) => {
    setBusy(`leave-${group.id}`)
    try {
      await backend.leaveGroup(group.id)
      showToast(`You left "${group.nom}".`)
      await load()
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
      showToast(typeof detail === 'string' ? detail : 'You could not leave the group.')
    } finally {
      setBusy(null)
    }
  }

  const dissolveGroup = async (group: ApiGroup) => {
    if (!window.confirm(`Dissolve "${group.nom}"? This removes the group for all members.`)) return
    setBusy(`dissolve-${group.id}`)
    try {
      await backend.deleteGroup(group.id)
      showToast(`"${group.nom}" was dissolved.`)
      await load()
    } catch {
      showToast('The group could not be dissolved. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  const availableCandidates = useMemo(() => {
    if (!inviteFor) return []
    const memberIds = new Set(inviteFor.membres.map((m) => m.user.id))
    return candidates.filter((c) => !memberIds.has(c.profil.id))
  }, [inviteFor, candidates])

  if (!user) {
    return (
      <div className="container-page py-16">
        <EmptyState
          title="Sign in to manage your colocation groups"
          text="Create a group, invite roommates and find a shared home together."
          action={
            <Link to="/login?next=/groups" className="btn btn-primary btn-sm">
              Log in
            </Link>
          }
        />
      </div>
    )
  }

  if (!isTenant) {
    return (
      <div className="container-page py-16">
        <EmptyState
          title="Colocation groups are for tenant accounts"
          text="Sign in with a tenant account to create a group with roommates."
          action={
            <Link to="/roommates" className="btn btn-outline btn-sm">
              Go to Roommates
            </Link>
          }
        />
      </div>
    )
  }

  return (
    <div>
      <section className="border-b border-line bg-sand/50">
        <div className="container-page py-10">
          <p className="eyebrow">Colocation groups</p>
          <h1 className="display mt-3 max-w-[620px] text-[46px] leading-[1.02] sm:text-[54px]">
            Build your shared home, together.
          </h1>
          <p className="mt-3 max-w-[520px] text-[12.5px] leading-relaxed text-muted">
            Create a group, invite compatible roommates, chat together and see the homes that fit
            the whole group and its combined budget.
          </p>
        </div>
      </section>

      <section className="container-page py-8">
        {invitations.length > 0 && (
          <div className="mb-5 rounded-2xl border border-[#bcd0bf] bg-[#fbfcf8] p-4 sm:p-5">
            <p className="eyebrow">Group invitations</p>
            <h2 className="display mt-1 text-[26px]">Invitations waiting for your answer</h2>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              {invitations.map((inv) => (
                <article
                  key={inv.membre_id}
                  className="flex items-center gap-3 rounded-xl border border-line bg-white p-3"
                >
                  <Avatar
                    src={inv.groupe.cree_par.avatar}
                    name={fullName(inv.groupe.cree_par)}
                    size={42}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[12px] font-medium">{inv.groupe.nom}</p>
                    <p className="truncate text-[10px] text-muted">
                      Invited by {fullName(inv.invite_par)}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-1.5">
                    <button
                      onClick={() => void answerInvitation(inv, 'refuser')}
                      disabled={busy === `inv-${inv.membre_id}`}
                      className="btn btn-outline btn-sm"
                    >
                      Decline
                    </button>
                    <button
                      onClick={() => void answerInvitation(inv, 'accepter')}
                      disabled={busy === `inv-${inv.membre_id}`}
                      className="btn btn-primary btn-sm"
                    >
                      <Check size={11} /> Accept
                    </button>
                  </div>
                </article>
              ))}
            </div>
          </div>
        )}

        <form onSubmit={createGroup} className="card flex flex-wrap items-end gap-3 p-5">
          <label className="min-w-[220px] flex-1">
            <span className="field-label">New group name</span>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="For example: Colocation Ariana"
              className="input"
            />
          </label>
          <button type="submit" disabled={busy === 'create'} className="btn btn-primary">
            <Plus size={13} /> {busy === 'create' ? 'Creating…' : 'Create group'}
          </button>
        </form>

        <div className="mt-8 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="eyebrow">My groups</p>
            <h2 className="display mt-2 text-[34px]">
              {groups.length} {groups.length === 1 ? 'group' : 'groups'}
            </h2>
          </div>
          <Link to="/roommates" className="btn btn-outline btn-sm">
            <Users size={12} /> Find roommates
          </Link>
        </div>

        {loading ? (
          <p className="mt-5 text-[11px] text-muted">Loading groups…</p>
        ) : groups.length === 0 ? (
          <div className="mt-5">
            <EmptyState
              title="No group yet"
              text="Create a group above. You can also accept a match proposal on the Roommates page: it creates a group automatically."
              action={
                <Link to="/roommates" className="btn btn-outline btn-sm">
                  Open Roommates
                </Link>
              }
            />
          </div>
        ) : (
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            {groups.map((group) => {
              const isCreator = String(group.cree_par.id) === user.id
              const members = group.membres.filter((m) => m.statut === 'membre')
              const invited = group.membres.filter((m) => m.statut === 'invite')
              return (
                <article key={group.id} className="card p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate font-display text-[24px] leading-tight">{group.nom}</p>
                      <p className="mt-0.5 flex items-center gap-1 text-[10px] text-muted">
                        {isCreator && <Crown size={10} className="text-clay" />}
                        Created by {fullName(group.cree_par)}
                        {isCreator && ' (you)'}
                      </p>
                    </div>
                    <Badge tone={members.length >= 2 ? 'green' : 'sand'}>
                      <Users size={9} /> {members.length} member{members.length > 1 ? 's' : ''}
                    </Badge>
                  </div>

                  <div className="mt-4 space-y-2">
                    {members.map((m) => (
                      <div key={m.id} className="flex items-center gap-2.5">
                        <Avatar src={m.user.avatar} name={fullName(m.user)} size={30} />
                        <span className="min-w-0 flex-1 truncate text-[11.5px]">
                          {fullName(m.user)}
                          {String(m.user.id) === user.id && <span className="text-muted"> (you)</span>}
                        </span>
                        <Badge tone="green">Member</Badge>
                      </div>
                    ))}
                    {invited.map((m) => (
                      <div key={m.id} className="flex items-center gap-2.5 opacity-70">
                        <Avatar src={m.user.avatar} name={fullName(m.user)} size={30} />
                        <span className="min-w-0 flex-1 truncate text-[11.5px]">
                          {fullName(m.user)}
                        </span>
                        <Badge tone="amber">Invited</Badge>
                      </div>
                    ))}
                  </div>

                  <div className="mt-4 flex flex-wrap gap-2">
                    <button
                      onClick={() => void openChat(group)}
                      disabled={busy === `chat-${group.id}`}
                      className="btn btn-primary btn-sm"
                    >
                      <MessageSquare size={11} /> Group chat
                    </button>
                    <button
                      onClick={() => void openRecos(group)}
                      className="btn btn-outline btn-sm"
                    >
                      <Home size={11} /> Group homes
                    </button>
                    {isCreator && (
                      <button
                        onClick={() => setInviteFor(group)}
                        className="btn btn-outline btn-sm"
                      >
                        <UserPlus size={11} /> Invite roommate
                      </button>
                    )}
                    {isCreator ? (
                      <button
                        onClick={() => void dissolveGroup(group)}
                        disabled={busy === `dissolve-${group.id}`}
                        className="btn btn-ghost btn-sm text-rose-ink"
                      >
                        <Trash2 size={11} /> Dissolve
                      </button>
                    ) : (
                      <button
                        onClick={() => void leaveGroup(group)}
                        disabled={busy === `leave-${group.id}`}
                        className="btn btn-ghost btn-sm text-rose-ink"
                      >
                        <LogOut size={11} /> Leave group
                      </button>
                    )}
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </section>

      <Modal
        open={Boolean(inviteFor)}
        onClose={() => setInviteFor(null)}
        title={inviteFor ? `Invite to ${inviteFor.nom}` : 'Invite'}
      >
        <p className="text-[11px] text-muted">
          Compatible tenants, sorted by matching score. Each invited tenant receives a notification
          and can accept or decline.
        </p>
        <div className="mt-3 space-y-2">
          {availableCandidates.length === 0 && (
            <p className="text-[11px] text-muted">No other tenant is available to invite.</p>
          )}
          {availableCandidates.map((c) => (
            <div
              key={c.profil.id}
              className="flex items-center gap-3 rounded-xl border border-line bg-white p-3"
            >
              <Avatar src={c.profil.avatar} name={fullName(c.profil)} size={36} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-[12px] font-medium">{fullName(c.profil)}</p>
                <p className="truncate text-[10px] text-muted">
                  {c.coloc.ville || c.profil.ville}
                  {c.coloc.budget_max ? ` · ${money(c.coloc.budget_max)}` : ''}
                </p>
              </div>
              <span className="shrink-0 rounded-full bg-forest px-2.5 py-1 text-[10px] font-medium text-white">
                {c.score}%
              </span>
              <button
                type="button"
                onClick={() => inviteFor && void invite(inviteFor, c)}
                disabled={busy === `invite-${inviteFor?.id}-${c.profil.id}`}
                className="btn btn-primary btn-sm shrink-0"
              >
                <UserPlus size={11} /> Invite
              </button>
            </div>
          ))}
        </div>
      </Modal>

      <Modal
        open={Boolean(recoFor)}
        onClose={() => {
          setRecoFor(null)
          setRecos([])
        }}
        title={recoFor ? `Homes for ${recoFor.nom}` : 'Group homes'}
        wide
      >
        {recoInfo && (
          <p className="text-[11px] text-muted">
            {recoInfo.nb_membres} member{recoInfo.nb_membres > 1 ? 's' : ''}
            {recoInfo.budget_total ? ` · combined budget ${money(recoInfo.budget_total)}` : ''}
            {recoInfo.ville ? ` · ${recoInfo.ville}` : ''}
          </p>
        )}
        {recoLoading ? (
          <p className="mt-3 text-[11px] text-muted">Loading recommendations…</p>
        ) : recos.length === 0 ? (
          <p className="mt-3 text-[11px] text-muted">No matching home found for this group yet.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {recos.map((r) => (
              <div
                key={r.logement.id}
                className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white p-3"
              >
                <Link
                  to={`/properties/${r.logement.id}`}
                  onClick={() => setRecoFor(null)}
                  className="flex min-w-0 flex-1 items-center gap-3 hover:opacity-80"
                >
                  <img
                    src={r.logement.photos?.[0]?.image}
                    alt=""
                    className="h-12 w-16 shrink-0 rounded-lg object-cover"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[12px] font-medium">{r.logement.titre}</p>
                    <p className="truncate text-[10px] text-muted">
                      {r.logement.quartier ? `${r.logement.quartier}, ` : ''}
                      {r.logement.ville} · {money(r.logement.prix)} / month
                    </p>
                  </div>
                </Link>
                <Badge tone="green">
                  <Sparkles size={9} /> {r.score}% match
                </Badge>
                {recoFor && (
                  <button
                    type="button"
                    onClick={() => void contactOwner(recoFor, r.logement)}
                    disabled={contactBusy === String(r.logement.id)}
                    className="btn btn-primary btn-sm shrink-0"
                  >
                    <MessageSquare size={11} />{' '}
                    {contactBusy === String(r.logement.id) ? 'Sending…' : 'Contact owner'}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </Modal>
    </div>
  )
}
