import { create } from 'zustand'
import { useAuthStore } from '../store/auth'
import { backend, media } from './api'
import type {
  ApiConversation,
  ApiListing,
  ApiNotification,
  ApiPrefs,
  ApiSuggestion,
  ApiUser,
} from './api'
import type {
  AiAlert,
  AlertStatus,
  Conversation,
  DemoNotification,
  DemoUser,
  Listing,
  ListingStatus,
  RequestStatus,
  Role,
  RoommateProfile,
  SearchPrefs,
  VisitRequest,
} from './types'
import { defaultPrefs } from './lib'

const FALLBACK_PHOTOS = [
  '/photos/living-1.jpg',
  '/photos/living-2.jpg',
  '/photos/living-3.jpg',
  '/photos/living-4.jpg',
  '/photos/living-5.jpg',
  '/photos/living-6.jpg',
  '/photos/living-7.jpg',
  '/photos/house-1.jpg',
  '/photos/house-2.jpg',
  '/photos/house-3.jpg',
  '/photos/house-4.jpg',
  '/photos/house-5.jpg',
  '/photos/room-1.jpg',
  '/photos/room-2.jpg',
  '/photos/room-3.jpg',
  '/photos/room-4.jpg',
  '/photos/kitchen-1.jpg',
  '/photos/kitchen-2.jpg',
]

// Aucune photo n'est inventée pour un compte : sans avatar, l'interface
// affiche l'initiale du nom.
const avatarFor = (user: { avatar?: string }) => user.avatar ?? ''

const fullName = (u: { first_name?: string; last_name?: string; username?: string }) =>
  `${u.first_name ?? ''} ${u.last_name ?? ''}`.trim() || u.username || 'Homey member'

const roleOf = (role: string): Role =>
  role === 'proprietaire' ? 'owner' : role === 'admin' ? 'admin' : 'tenant'

const mapUser = (u: ApiUser): DemoUser => ({
  id: String(u.id),
  name: fullName(u),
  email: u.email,
  password: '',
  role: roleOf(u.role),
  avatar: avatarFor(u),
  city: u.ville || u.profil_locataire?.ville || '',
  since: u.date_joined ? new Date(u.date_joined).getFullYear() : 2026,
  bio: u.bio || u.profil_locataire?.bio || '',
  phone: u.telephone,
  verified: u.role === 'proprietaire' ? Boolean(u.profil_proprietaire?.verifie) : !u.is_suspended,
  suspended: u.is_suspended,
  pro: Boolean(u.profil_proprietaire?.pro_actif),
  proUntil: u.profil_proprietaire?.pro_jusqu_a ?? null,
})

const mapOwner = (owner: NonNullable<ApiListing['proprietaire_detail']>): DemoUser => ({
  id: String(owner.id),
  name: owner.name || fullName(owner),
  email: '',
  password: '',
  role: 'owner',
  avatar: avatarFor(owner),
  city: owner.ville,
  since: owner.since,
  bio: owner.bio,
  phone: owner.telephone,
  verified: owner.verified,
  pro: Boolean(owner.pro),
})

const layoutOf = (l: ApiListing) =>
  l.type === 'studio' ? 'S+0' : `S+${Math.max(1, l.chambres)}`

const typeOf = (type: string): Listing['type'] => {
  if (type === 'maison') return 'House'
  if (type === 'chambre') return 'Room'
  if (type === 'studio') return 'Studio'
  return 'Apartment'
}

const statusOf = (statut: string): ListingStatus => {
  if (statut === 'actif' || statut === 'loue') return 'published'
  if (statut === 'en_attente') return 'pending'
  if (statut === 'refuse') return 'rejected'
  return 'draft'
}

const amenityLabel = (name: string) => {
  const map: Record<string, string> = {
    Wifi: 'Fiber internet',
    Climatisation: 'Air conditioning',
    Ascenseur: 'Elevator',
    Gardiennage: 'Security',
    'Machine à laver': 'Washing machine',
    Jardin: 'Garden',
    Piscine: 'Pool',
    Meublé: 'Furnished',
  }
  return map[name] ?? name
}

export const mapApiListing = (l: ApiListing): Listing => {
  const photos = (l.photos ?? [])
    .map((p) => media(p.image))
    .filter(Boolean)
  const fallback = FALLBACK_PHOTOS[l.id % FALLBACK_PHOTOS.length]
  return {
    id: String(l.id),
    title: l.titre,
    type: typeOf(l.type),
    layout: layoutOf(l),
    city: l.ville,
    neighbourhood: l.quartier || l.ville,
    rent: l.prix,
    surface: l.surface,
    bedrooms: l.chambres,
    bathrooms: l.sdb,
    furnished: l.meuble,
    verified: Boolean(l.proprietaire_detail?.verified),
    nearMetro: l.near_metro,
    quiet: l.quiet,
    photos: photos.length ? photos : [fallback],
    ownerId: String(l.proprietaire),
    status: statusOf(l.statut),
    rented: l.statut === 'loue',
    createdAt: (l.created_at ?? '').slice(0, 10),
    description: l.description,
    amenities: (l.equipements ?? []).map(amenityLabel),
    availableFrom: l.disponible_de ?? '',
    // La caution affichée et filtrée suit toujours le nombre de mois choisi
    // (un ancien montant stocké ne doit pas fausser le budget).
    deposit: l.deposit_mois > 0 ? l.prix * l.deposit_mois : 0,
    depositMonths: l.deposit_mois ?? 1,
    rating: l.note || 0,
    views: l.vues ?? 0,
    saves: l.saves_count ?? 0,
    interested: l.interested_count ?? 0,
    qualityScore: l.quality_score ?? 0,
    reference: l.reference || `HOM-${l.id}`,
    featured: Boolean(l.boost_actif),
    boostExpiresAt: l.boost_expire_le ?? null,
  }
}

const toApiType = (type: string) => {
  if (type === 'House' || type === 'Villa') return 'maison'
  if (type === 'Room') return 'chambre'
  if (type === 'Studio') return 'studio'
  return 'appartement'
}

const AMENITY_MAP: Record<string, string> = {
  'Air conditioning': 'Air conditioning',
  Elevator: 'Elevator',
  Balcony: 'Balcony',
  'Fiber internet': 'Fiber internet',
  'Equipped kitchen': 'Equipped kitchen',
  Security: 'Security',
  Parking: 'Parking',
  Garden: 'Garden',
  Pool: 'Pool',
  'Washing machine': 'Washing machine',
  'Furnished room': 'Furnished room',
  'Shared kitchen': 'Shared kitchen',
  Terrace: 'Terrace',
  Metro: 'Metro',
  Quiet: 'Quiet',
}

const timeAgo = (iso: string) => {
  if (!iso) return ''
  const date = new Date(iso)
  const diff = Date.now() - date.getTime()
  const minutes = Math.round(diff / 60000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24 && date.getDate() === new Date().getDate()) {
    return date.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  }
  if (hours < 48) return 'Yesterday'
  const days = Math.round(hours / 24)
  if (days < 7) return `${days} days ago`
  return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

const formatDate = (value: string | null) =>
  value
    ? new Date(value).toLocaleDateString('en-GB', {
        day: 'numeric',
        month: 'long',
        year: 'numeric',
      })
    : ''

const mapPrefs = (p: ApiPrefs | null | undefined): SearchPrefs => ({
  city: p?.ville || defaultPrefs.city,
  budgetMax: p?.budget_max ?? 0,
  layout: `S+${Math.max(0, p?.chambres_souhaitees ?? 1)}`,
  furnished: p?.meuble ?? false,
  nearMetro: p?.pres_metro ?? false,
  quiet: p?.calme ?? false,
})

const prefsPayload = (patch: Partial<SearchPrefs>): Partial<ApiPrefs> => {
  const payload: Partial<ApiPrefs> = {}
  if (patch.city !== undefined) payload.ville = patch.city
  if (patch.budgetMax !== undefined) payload.budget_max = patch.budgetMax
  if (patch.layout !== undefined) {
    payload.chambres_souhaitees = Number(patch.layout.replace(/\D/g, '')) || 1
  }
  if (patch.furnished !== undefined) payload.meuble = patch.furnished
  if (patch.nearMetro !== undefined) payload.pres_metro = patch.nearMetro
  if (patch.quiet !== undefined) payload.calme = patch.quiet
  return payload
}

const mapConversation = (c: ApiConversation, meId: number | null): Conversation => ({
  id: String(c.id),
  type: c.type === 'groupe' ? 'groupe' : 'direct',
  title: c.titre_groupe ?? undefined,
  groupId: c.groupe ? String(c.groupe) : undefined,
  participantIds: c.participants.map((p) => String(p.id)),
  listingId: c.logement ? String(c.logement) : undefined,
  unread: c.non_lus,
  messages: (c.messages ?? []).map((m) => ({
    id: String(m.id),
    from: meId !== null && m.expediteur.id === meId ? ('me' as const) : ('them' as const),
    text: m.contenu,
    at: timeAgo(m.created_at),
    senderId: String(m.expediteur.id),
    senderName: fullName(m.expediteur),
  })),
})

const mapSuggestion = (s: ApiSuggestion): RoommateProfile => ({
  userId: String(s.profil.id),
  age: s.coloc.age ?? 25,
  job: s.coloc.profession || 'Homey member',
  city: s.coloc.ville || s.profil.ville,
  budget: s.coloc.budget_max ?? 0,
  layout: `S+${Math.max(0, s.coloc.chambres_souhaitees ?? 1)}`,
  duration: '12 months',
  lifestyle: s.coloc.lifestyle ?? [],
  smoking: s.coloc.fumeur ? 'Smoker' : 'Non-smoker',
  pets: s.coloc.animaux ? 'Pets welcome' : 'No pets',
  noise: s.coloc.niveau_bruit <= 2 ? 'Quiet' : 'Relaxed',
  bio: s.coloc.bio || s.profil.bio || '',
})

const suggestionUser = (s: ApiSuggestion): DemoUser => ({
  id: String(s.profil.id),
  name: fullName(s.profil),
  email: '',
  password: '',
  role: 'tenant',
  avatar: avatarFor(s.profil),
  city: s.profil.ville,
  since: new Date(s.profil.date_joined).getFullYear(),
  bio: s.profil.bio,
  verified: true,
})

interface AppState {
  ready: boolean
  loading: boolean
  error: string
  currentUserId: string | null
  users: DemoUser[]
  listings: Listing[]
  roommates: RoommateProfile[]
  roommateScores: Record<string, number>
  conversations: Conversation[]
  requests: VisitRequest[]
  alerts: AiAlert[]
  notifications: DemoNotification[]
  favorites: string[]
  prefs: SearchPrefs
  lastSearch: string
  hydrate: () => Promise<void>
  refreshListings: () => Promise<void>
  refreshConversations: () => Promise<void>
  refreshNotifications: () => Promise<void>
  refreshRequests: () => Promise<void>
  refreshRoommates: () => Promise<void>
  login: (email: string, password: string) => Promise<{ ok: boolean; error?: string }>
  logout: () => void
  register: (input: {
    name: string
    email: string
    password: string
    role: Role
    city: string
    prefs?: Partial<SearchPrefs>
  }) => Promise<{ ok: boolean; error?: string }>
  updateProfile: (patch: Partial<DemoUser>) => Promise<void>
  setPrefs: (patch: Partial<SearchPrefs>) => Promise<void>
  toggleFavorite: (id: string) => boolean
  addListing: (input: Partial<Listing> & { title: string; rent: number }) => Promise<string>
  updateListing: (id: string, patch: Partial<Listing>) => Promise<void>
  setListingStatus: (id: string, status: ListingStatus) => Promise<void>
  setListingRented: (id: string, rented: boolean) => Promise<void>
  startConversation: (userId: string, listingId?: string, text?: string) => Promise<string>
  sendMessage: (conversationId: string, text: string) => void
  markConversationRead: (conversationId: string) => void
  requestVisit: (input: { listingId: string; message: string; moveIn: string }) => Promise<void>
  respondRequest: (id: string, status: RequestStatus) => Promise<void>
  setAlertStatus: (id: string, status: AlertStatus) => Promise<void>
  markNotificationsRead: () => void
  setUserSuspended: (id: string, suspended: boolean) => Promise<void>
  setLastSearch: (query: string) => void
  resetDemo: () => Promise<void>
}

const emptyState = {
  ready: false,
  loading: false,
  error: '',
  currentUserId: null,
  users: [] as DemoUser[],
  listings: [] as Listing[],
  roommates: [] as RoommateProfile[],
  roommateScores: {} as Record<string, number>,
  conversations: [] as Conversation[],
  requests: [] as VisitRequest[],
  alerts: [] as AiAlert[],
  notifications: [] as DemoNotification[],
  favorites: [] as string[],
  prefs: { ...defaultPrefs },
  lastSearch: '',
}

// Jeton de chargement : une réponse d'hydratation lancée pour un ancien
// utilisateur ne doit jamais écraser l'état du nouvel utilisateur connecté.
let hydrateToken = 0

export const useDemo = create<AppState>()((set, get) => ({
  ...emptyState,

  hydrate: async () => {
    const token = ++hydrateToken
    set({ loading: true, error: '' })
    const tokens = useAuthStore.getState().tokens
    let me: ApiUser | null = null
    if (tokens?.access) {
      try {
        me = (await backend.me()).data
      } catch {
        useAuthStore.getState().logout()
      }
    }

    const role = me ? roleOf(me.role) : null
    const [listingsRes, favoritesRes, prefsRes, convRes, notifRes, reqRes, profilesRes] =
      await Promise.all([
        backend.listings().catch(() => null),
        me ? backend.favorites().catch(() => null) : Promise.resolve(null),
        me ? backend.prefs().catch(() => null) : Promise.resolve(null),
        me ? backend.conversations().catch(() => null) : Promise.resolve(null),
        me ? backend.notifications(true).catch(() => null) : Promise.resolve(null),
        me ? backend.requests().catch(() => null) : Promise.resolve(null),
        role === 'tenant'
          ? backend.suggestions().catch(() => null)
          : backend.publicProfiles().catch(() => null),
      ])

    const apiListings = listingsRes?.data.results ?? []
    const favoriteListings = favoritesRes?.data.results ?? []
    const all = [...apiListings]
    favoriteListings.forEach((l) => {
      if (!all.some((x) => x.id === l.id)) all.push(l)
    })
    const listings = all.map(mapApiListing)

    const users: DemoUser[] = []
    const addUser = (u: DemoUser) => {
      const existing = users.findIndex((x) => x.id === u.id)
      if (existing >= 0) users[existing] = { ...u, ...users[existing] }
      else users.push(u)
    }
    if (me) addUser(mapUser(me))
    all.forEach((l) => {
      if (l.proprietaire_detail) addUser(mapOwner(l.proprietaire_detail))
    })
    if (convRes) {
      convRes.data.forEach((c) =>
        c.participants.forEach((p) =>
          addUser({
            id: String(p.id),
            name: fullName(p),
            email: '',
            password: '',
            role: roleOf(p.role),
            avatar: p.avatar || '',
            city: p.ville,
            since: 2026,
            bio: '',
            verified: true,
          }),
        ),
      )
    }
    if (reqRes) {
      reqRes.data.forEach((r) =>
        addUser({
          id: String(r.locataire),
          name: r.locataire_nom,
          email: '',
          password: '',
          role: 'tenant',
          avatar: r.locataire_avatar || '',
          city: r.locataire_ville,
          since: 2026,
          bio: '',
          verified: true,
        }),
      )
    }

    let roommates: RoommateProfile[] = []
    const roommateScores: Record<string, number> = {}
    if (profilesRes) {
      if ('suggestions' in profilesRes.data) {
        profilesRes.data.suggestions.forEach((s) => {
          roommates.push(mapSuggestion(s))
          roommateScores[String(s.profil.id)] = s.score
          addUser(suggestionUser(s))
        })
      } else {
        profilesRes.data.profils.forEach((p) => {
          const pseudo: ApiSuggestion = {
            ...p,
            score: 0,
            explications: [],
            critères_communs: [],
            critères_divergents: [],
          }
          roommates.push(mapSuggestion(pseudo))
          addUser({
            id: String(p.profil.id),
            name: fullName(p.profil),
            email: '',
            password: '',
            role: 'tenant',
            avatar: avatarFor(p.profil),
            city: p.profil.ville,
            since: new Date(p.profil.date_joined).getFullYear(),
            bio: p.profil.bio,
            verified: true,
          })
        })
      }
    }

    const conversations: Conversation[] = (convRes?.data ?? []).map((c) =>
      mapConversation(c, me ? me.id : null),
    )

    const notifications: DemoNotification[] = (notifRes?.data.notifications ?? []).map(
      (n: ApiNotification) => ({
        id: String(n.id),
        text: n.corps ? `${n.titre} — ${n.corps}` : n.titre,
        at: timeAgo(n.created_at),
        read: n.lue,
        href: n.lien || '/owner/notifications',
      }),
    )

    const requests: VisitRequest[] = (reqRes?.data ?? []).map((r) => ({
      id: String(r.id),
      tenantId: String(r.locataire),
      listingId: String(r.logement),
      message: `"${r.message}"`,
      moveIn: formatDate(r.date_souhaitee),
      status:
        r.statut === 'acceptee'
          ? ('accepted' as const)
          : r.statut === 'refusee'
            ? ('declined' as const)
            : ('pending' as const),
      createdAt: r.created_at.slice(0, 10),
    }))

    if (token !== hydrateToken) return
    let alerts: AiAlert[] = []
    if (role === 'admin') {
      const [anomaliesRes, incoherencesRes, usersRes] = await Promise.all([
        backend.anomalies().catch(() => null),
        backend.incoherences().catch(() => null),
        backend.adminUsers().catch(() => null),
      ])
      alerts = (anomaliesRes?.data ?? []).map((a) => ({
        id: `anomaly-${a.id}`,
        rawId: String(a.id),
        source: 'anomaly' as const,
        listingId: String(a.logement),
        type: 'Price anomaly',
        severity:
          Math.abs(a.ecart_pct) >= 20 ? ('high' as const) : Math.abs(a.ecart_pct) >= 10 ? ('medium' as const) : ('low' as const),
        status:
          a.statut === 'valide'
            ? ('resolved' as const)
            : a.statut === 'en_revue'
              ? ('review' as const)
              : ('open' as const),
        flaggedAt: a.created_at.slice(0, 10),
        note: `${a.message} Rent is ${Math.abs(a.ecart_pct)}% ${
          a.ecart_pct < 0 ? 'below' : 'above'
        } the estimated ${a.prix_predit} DT.`,
      }))
      alerts.push(
        ...(incoherencesRes?.data ?? []).flatMap((i) =>
          i.incoherences.map((inc, index) => ({
            id: `incoherence-${i.logement.id}-${index}`,
            rawId: String(i.logement.id),
            source: 'incoherence' as const,
            listingId: String(i.logement.id),
            type:
              inc.code === 'photos_absentes'
                ? 'Missing photos'
                : inc.code === 'description_courte'
                  ? 'Weak description'
                  : inc.code === 'equipements_peu'
                    ? 'Few amenities'
                    : 'Description mismatch',
            severity:
              inc.gravite === 'moyenne' ? ('medium' as const) : ('low' as const),
            status: 'open' as const,
            flaggedAt: i.analyse_le.slice(0, 10),
            note: inc.message,
            detail: i.logement.titre,
          })),
        ),
      )
      ;(usersRes?.data.results ?? []).forEach((u) => addUser(mapUser(u)))
    }

    if (token !== hydrateToken) return
    set({
      ready: true,
      loading: false,
      currentUserId: me ? String(me.id) : null,
      users,
      listings,
      roommates,
      roommateScores,
      conversations,
      requests,
      alerts,
      notifications,
      favorites: favoriteListings.map((l) => String(l.id)),
      prefs: mapPrefs(prefsRes?.data),
      error: '',
    })
  },

  refreshListings: async () => {
    const { data } = await backend.listings()
    const listings = data.results.map(mapApiListing)
    set({ listings })
    const users = get().users.slice()
    data.results.forEach((l) => {
      if (!l.proprietaire_detail) return
      const owner = mapOwner(l.proprietaire_detail)
      const index = users.findIndex((u) => u.id === owner.id)
      if (index >= 0) users[index] = { ...users[index], ...owner }
      else users.push(owner)
    })
    set({ users })
  },

  refreshConversations: async () => {
    const currentId = get().currentUserId
    if (!currentId) return
    const { data } = await backend.conversations()
    if (get().currentUserId !== currentId) return
    // Ajoute les nouveaux participants (ex. propriétaire d'une conversation
    // de groupe) pour que leur nom et leur avatar s'affichent.
    const users = get().users.slice()
    data.forEach((c) =>
      c.participants.forEach((p) => {
        if (users.some((u) => u.id === String(p.id))) return
        users.push({
          id: String(p.id),
          name: fullName(p),
          email: '',
          password: '',
          role: roleOf(p.role),
          avatar: p.avatar || '',
          city: p.ville,
          since: 2026,
          bio: '',
          verified: true,
        })
      }),
    )
    set({
      users,
      conversations: data.map((c) => mapConversation(c, Number(currentId))),
    })
  },

  refreshNotifications: async () => {
    const currentId = get().currentUserId
    if (!currentId) return
    const { data } = await backend.notifications(true)
    if (get().currentUserId !== currentId) return
    set({
      notifications: data.notifications.map((n) => ({
        id: String(n.id),
        text: n.corps ? `${n.titre} — ${n.corps}` : n.titre,
        at: timeAgo(n.created_at),
        read: n.lue,
        href: n.lien || '/owner/notifications',
      })),
    })
  },

  refreshRequests: async () => {
    const currentId = get().currentUserId
    if (!currentId) return
    const { data } = await backend.requests()
    if (get().currentUserId !== currentId) return
    set({
      requests: data.map((r) => ({
        id: String(r.id),
        tenantId: String(r.locataire),
        listingId: String(r.logement),
        message: `"${r.message}"`,
        moveIn: formatDate(r.date_souhaitee),
        status:
          r.statut === 'acceptee'
            ? ('accepted' as const)
            : r.statut === 'refusee'
              ? ('declined' as const)
              : ('pending' as const),
        createdAt: r.created_at.slice(0, 10),
      })),
    })
  },

  refreshRoommates: async () => {
    const me = get().users.find((u) => u.id === get().currentUserId)
    const fetchProfiles = me?.role === 'tenant' ? backend.suggestions() : backend.publicProfiles()
    const { data } = await fetchProfiles.catch(() => null as never)
    if (!data) return
    const roommates: RoommateProfile[] = []
    const roommateScores: Record<string, number> = {}
    if ('suggestions' in data) {
      data.suggestions.forEach((s) => {
        roommates.push(mapSuggestion(s))
        roommateScores[String(s.profil.id)] = s.score
      })
    } else {
      data.profils.forEach((p) =>
        roommates.push(
          mapSuggestion({
            ...p,
            score: 0,
            explications: [],
            critères_communs: [],
            critères_divergents: [],
          }),
        ),
      )
    }
    set({ roommates, roommateScores })
  },

  login: async (email, password) => {
    try {
      const { data } = await backend.login(email.trim(), password)
      // Efface les données de l'utilisateur précédent avant de charger les
      // nouvelles : aucune page ne montre l'interface de l'ancien compte.
      hydrateToken += 1
      set({ ...emptyState, ready: true, users: [], listings: [] })
      useAuthStore.getState().setAuth(data.user as never, {
        access: data.access,
        refresh: data.refresh,
      })
      await get().hydrate()
      return { ok: true }
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
      return {
        ok: false,
        error: detail || 'Unable to sign in. Check your email and password.',
      }
    }
  },

  logout: () => {
    hydrateToken += 1
    useAuthStore.getState().logout()
    set({ ...emptyState, ready: true })
    document.body.style.overflow = ''
    void get().hydrate()
  },

  register: async ({ name, email, password, role, city, prefs }) => {
    if (password.length < 8) return { ok: false, error: 'Use at least 8 characters.' }
    const parts = name.trim().split(/\s+/)
    const username = email.split('@')[0].replace(/[^a-zA-Z0-9_]/g, '') + Math.floor(Math.random() * 900 + 100)
    try {
      const { data } = await backend.register({
        username,
        email: email.trim(),
        password,
        first_name: parts[0] || username,
        last_name: parts.slice(1).join(' '),
        role: role === 'owner' ? 'proprietaire' : 'locataire',
        ville: city,
        // Le locataire choisit ses préférences à l'inscription ; elles restent
        // modifiables ensuite depuis son profil.
        ...(role === 'tenant' && prefs
          ? { preferences: { ...prefsPayload(prefs), ville: city } }
          : {}),
      })
      useAuthStore.getState().setAuth(data.user as never, {
        access: data.access,
        refresh: data.refresh,
      })
      await get().hydrate()
      return { ok: true }
    } catch (err) {
      const payload = (err as { response?: { data?: Record<string, string[]> } }).response?.data
      const first = payload ? Object.values(payload)[0] : null
      return { ok: false, error: (Array.isArray(first) && first[0]) || 'Unable to create the account.' }
    }
  },

  updateProfile: async (patch) => {
    const id = get().currentUserId
    if (!id) return
    set((s) => ({
      users: s.users.map((u) => (u.id === id ? { ...u, ...patch } : u)),
    }))
    if (patch.name || patch.email || patch.city || patch.bio || patch.phone) {
      const nameParts = (patch.name ?? '').trim().split(/\s+/)
      await backend
        .updateMe({
          ...(patch.name
            ? { first_name: nameParts[0], last_name: nameParts.slice(1).join(' ') }
            : {}),
          ...(patch.email ? { email: patch.email } : {}),
          ...(patch.city ? { ville: patch.city } : {}),
          ...(patch.bio !== undefined ? { bio: patch.bio } : {}),
          ...(patch.phone ? { telephone: patch.phone } : {}),
        } as never)
        .catch(() => undefined)
    }
  },

  setPrefs: async (patch) => {
    // Le visiteur peut chercher des colocataires sans compte : ses filtres
    // restent locaux et aucun appel authentifié n'est envoyé.
    set((s) => ({ prefs: { ...s.prefs, ...patch } }))
    if (!get().currentUserId) return
    await backend.updatePrefs(prefsPayload(patch)).catch(() => undefined)
    await get().refreshListings().catch(() => undefined)
  },

  toggleFavorite: (id) => {
    const exists = get().favorites.includes(id)
    set((s) => ({
      favorites: exists ? s.favorites.filter((f) => f !== id) : [...s.favorites, id],
    }))
    if (get().currentUserId) {
      backend.toggleFavorite(id).catch(() => {
        set((s) => ({
          favorites: exists ? [...s.favorites, id] : s.favorites.filter((f) => f !== id),
        }))
      })
    }
    return !exists
  },

  addListing: async (input) => {
    const amenities = new Set<string>()
    ;(input.amenities ?? []).forEach((a) => {
      const mapped = AMENITY_MAP[a]
      if (mapped) amenities.add(mapped)
    })
    const payload = {
      type: toApiType(input.type ?? 'Apartment'),
      titre: input.title,
      description: input.description ?? '',
      ville: input.city ?? 'Ariana',
      quartier: input.neighbourhood ?? '',
      surface: input.surface ?? 60,
      chambres: input.bedrooms ?? 1,
      sdb: input.bathrooms ?? 1,
      prix: input.rent,
      meuble: input.furnished ?? false,
      near_metro: input.nearMetro ?? false,
      quiet: input.quiet ?? true,
      deposit: input.deposit ?? input.rent * (input.depositMonths ?? 1),
      deposit_mois: input.depositMonths ?? 1,
      reference: input.reference ?? '',
      etat: 'bon',
      disponible_de: input.availableFrom || null,
      equipements: Array.from(amenities),
    }
    const { data } = await backend.createListing(payload, input.status === 'draft')
    const id = String(data.id)
    const dataPhotos = (input.photos ?? []).filter((p) => p.startsWith('data:'))
    for (let i = 0; i < dataPhotos.length; i += 1) {
      const blob = await (await fetch(dataPhotos[i])).blob()
      await backend.uploadPhoto(id, blob, i).catch(() => undefined)
    }
    await get().refreshListings()
    return id
  },

  updateListing: async (id, patch) => {
    const payload: Record<string, unknown> = {}
    if (patch.title !== undefined) payload.titre = patch.title
    if (patch.description !== undefined) payload.description = patch.description
    if (patch.city !== undefined) payload.ville = patch.city
    if (patch.neighbourhood !== undefined) payload.quartier = patch.neighbourhood
    if (patch.rent !== undefined) payload.prix = patch.rent
    if (patch.surface !== undefined) payload.surface = patch.surface
    if (patch.bedrooms !== undefined) payload.chambres = patch.bedrooms
    if (patch.bathrooms !== undefined) payload.sdb = patch.bathrooms
    if (patch.furnished !== undefined) payload.meuble = patch.furnished
    if (patch.nearMetro !== undefined) payload.near_metro = patch.nearMetro
    if (patch.quiet !== undefined) payload.quiet = patch.quiet
    if (patch.deposit !== undefined) payload.deposit = patch.deposit
    if (patch.depositMonths !== undefined) payload.deposit_mois = patch.depositMonths
    if (patch.availableFrom) payload.disponible_de = patch.availableFrom
    if (patch.type !== undefined) payload.type = toApiType(patch.type)
    if (patch.amenities) {
      payload.equipements = patch.amenities
        .map((a) => AMENITY_MAP[a])
        .filter((a): a is string => Boolean(a))
    }
    await backend.updateListing(id, payload)
    const newPhotos = (patch.photos ?? []).filter((p) => p.startsWith('data:'))
    for (let i = 0; i < newPhotos.length; i += 1) {
      const blob = await (await fetch(newPhotos[i])).blob()
      await backend.uploadPhoto(id, blob, 10 + i).catch(() => undefined)
    }
    await get().refreshListings()
  },

  setListingStatus: async (id, status) => {
    const me = get().users.find((u) => u.id === get().currentUserId)
    const listing = get().listings.find((l) => l.id === id)
    try {
      if (status === 'published') {
        if (me?.role === 'admin' && listing?.status === 'pending') {
          await backend.moderate(id, 'accepte', 'Validated from the Homey admin console.')
        } else if (me?.role === 'admin') {
          await backend.updateListing(id, { statut: 'actif' })
        } else {
          await backend.submitListing(id)
        }
      } else if (status === 'rejected') {
        if (me?.role === 'admin') {
          await backend.moderate(id, 'refuse', 'Rejected from the Homey admin console.')
        } else {
          await backend.updateListing(id, { statut: 'brouillon' })
        }
      } else if (status === 'pending') {
        await backend.submitListing(id)
      } else {
        await backend.updateListing(id, { statut: 'brouillon' })
      }
    } finally {
      await get().refreshListings().catch(() => undefined)
    }
  },

  setListingRented: async (id, rented) => {
    await backend.updateListing(id, { statut: rented ? 'loue' : 'actif' })
    await get().refreshListings().catch(() => undefined)
  },

  startConversation: async (userId, listingId, text) => {
    const { data } = await backend.openConversation(Number(userId), listingId)
    if (text?.trim()) await backend.sendMessage(String(data.id), text.trim())
    await get().refreshConversations().catch(() => undefined)
    return String(data.id)
  },

  sendMessage: (conversationId, text) => {
    if (!text.trim()) return
    const tempId = `temp-${Date.now()}`
    set((s) => ({
      conversations: s.conversations.map((c) =>
        c.id === conversationId
          ? {
              ...c,
              messages: [...c.messages, { id: tempId, from: 'me', text, at: 'Just now' }],
            }
          : c,
      ),
    }))
    backend
      .sendMessage(conversationId, text)
      .then(() => get().refreshConversations())
      .catch(() => {
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id === conversationId
              ? { ...c, messages: c.messages.filter((m) => m.id !== tempId) }
              : c,
          ),
        }))
      })
  },

  markConversationRead: (conversationId) => {
    set((s) => ({
      conversations: s.conversations.map((c) =>
        c.id === conversationId ? { ...c, unread: 0 } : c,
      ),
    }))
    if (get().currentUserId) {
      backend.markConversationRead(conversationId).catch(() => undefined)
    }
  },

  requestVisit: async ({ listingId, message, moveIn }) => {
    await backend.createRequest({
      logement: listingId,
      message,
      date_souhaitee: moveIn || undefined,
    })
    await Promise.all([
      get().refreshRequests().catch(() => undefined),
      get().refreshNotifications().catch(() => undefined),
    ])
  },

  respondRequest: async (id, status) => {
    await backend.respondRequest(id, status === 'accepted' ? 'accepter' : 'refuser')
    await get().refreshRequests()
    await get().refreshNotifications().catch(() => undefined)
  },

  setAlertStatus: async (id, status) => {
    const alert = get().alerts.find((a) => a.id === id)
    if (!alert) return
    if (alert.source === 'anomaly' && alert.rawId) {
      await backend.resolveAnomaly(
        alert.rawId,
        status === 'resolved' ? 'valide' : status === 'review' ? 'en_revue' : 'a_verifier',
      )
    } else if (alert.rawId && status === 'resolved') {
      await backend.resolveIncoherence(alert.rawId)
    }
    set((s) => ({
      alerts: s.alerts.map((a) => (a.id === id ? { ...a, status } : a)),
    }))
    if (status === 'resolved' || alert.source === 'anomaly') {
      await get().hydrate().catch(() => undefined)
    }
  },

  markNotificationsRead: () => {
    set((s) => ({ notifications: s.notifications.map((n) => ({ ...n, read: true })) }))
    backend.markNotificationsRead().catch(() => undefined)
  },

  setUserSuspended: async (id, suspended) => {
    set((s) => ({
      users: s.users.map((u) => (u.id === id ? { ...u, suspended } : u)),
    }))
    await backend.suspendUser(id, suspended).catch(() => undefined)
  },

  setLastSearch: (query) => set({ lastSearch: query }),

  resetDemo: async () => {
    await get().hydrate()
  },
}))

export const useCurrentUser = () => {
  const users = useDemo((s) => s.users)
  const id = useDemo((s) => s.currentUserId)
  return users.find((u) => u.id === id) ?? null
}

export const findUser = (users: DemoUser[], id?: string) => users.find((u) => u.id === id)

export const demoAccounts = [
  {
    id: 'amira',
    name: 'Amira Khelifi',
    email: 'amira.khelifi@example.com',
    password: 'homey2026',
    role: 'tenant' as const,
    avatar: '/photos/avatar-amira.jpg',
    city: 'Ariana',
    since: 2026,
    bio: '',
    verified: true,
  },
  {
    id: 'youssef',
    name: 'Youssef Ben Ali',
    email: 'youssef.benali@example.com',
    password: 'homey2026',
    role: 'owner' as const,
    avatar: '/photos/avatar-youssef.jpg',
    city: 'Ariana',
    since: 2026,
    bio: '',
    verified: true,
  },
  {
    id: 'sofia',
    name: 'Sofia Naceur',
    email: 'sofia.naceur@example.com',
    password: 'homey2026',
    role: 'admin' as const,
    avatar: '/photos/avatar-sofia.jpg',
    city: 'Tunis',
    since: 2026,
    bio: '',
    verified: true,
  },
]
