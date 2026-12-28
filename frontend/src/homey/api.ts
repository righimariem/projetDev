import { api } from '../api/client'

export interface ApiUser {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  role: 'locataire' | 'proprietaire' | 'admin'
  telephone: string
  ville: string
  bio: string
  avatar: string
  is_suspended: boolean
  date_joined: string
  profil_locataire?: ApiPrefs | null
  profil_proprietaire?: {
    agence: string
    verifie: boolean
    plan: 'gratuit' | 'pro'
    pro_actif: boolean
    pro_depuis: string | null
    pro_jusqu_a: string | null
  } | null
}

export interface ApiPrefs {
  budget_min: number | null
  budget_max: number | null
  ville: string
  quartier: string
  chambres_souhaitees: number | null
  surface_min: number | null
  equipements_desires: string
  mode_recherche: string
  veut_colocation: boolean
  fumeur: boolean
  animaux: boolean
  niveau_proprete: number
  niveau_bruit: number
  horaires: string
  visiteurs: string
  habitudes: string
  meuble: boolean
  pres_metro: boolean
  calme: boolean
  age: number | null
  profession: string
  bio: string
  lifestyle: string[]
}

export interface ApiPhoto {
  id: number
  image: string
  ordre: number
}

export interface ApiListing {
  id: number
  type: string
  titre: string
  description: string
  ville: string
  quartier: string
  surface: number
  chambres: number
  sdb: number
  prix: number
  prix_par_m2: number | null
  meuble: boolean
  near_metro: boolean
  quiet: boolean
  deposit: number | null
  deposit_mois: number
  reference: string
  vues: number
  note: number
  nb_avis: number
  etat: string
  disponible_de: string | null
  statut: string
  equipements: string[]
  photos: ApiPhoto[]
  proprietaire: number
  proprietaire_nom: string
  proprietaire_detail?: {
    id: number
    username: string
    first_name: string
    last_name: string
    name: string
    telephone: string
    ville: string
    bio: string
    avatar: string
    since: number
    verified: boolean
    pro?: boolean
  }
  saves_count?: number
  interested_count?: number
  quality_score?: number
  boost_actif?: boolean
  boost_expire_le?: string | null
  created_at: string
}

export interface ApiBoost {
  id: number
  logement: number
  logement_titre: string
  logement_ville: string
  proprietaire: number
  proprietaire_nom: string
  montant: number
  duree_jours: number
  methode: 'd17' | 'flouci' | 'virement'
  reference_paiement: string
  statut: 'en_attente' | 'paye' | 'refuse'
  actif: boolean
  created_at: string
  paye_le: string | null
  expire_le: string | null
}

export interface ApiBoostStatus {
  prix: number
  duree_jours: number
  devise: string
  numero_paiement: string
  methodes: Array<[string, string]>
  boost_actif: boolean
  expire_le: string | null
  demande_en_attente: ApiBoost | null
  dernier_boost: ApiBoost | null
}

export interface ApiAbonnementPro {
  id: number
  proprietaire: number
  proprietaire_nom: string
  proprietaire_email: string
  montant: number
  duree_jours: number
  methode: 'd17' | 'flouci' | 'virement'
  reference_paiement: string
  statut: 'en_attente' | 'paye' | 'refuse'
  actif: boolean
  created_at: string
  paye_le: string | null
  expire_le: string | null
}

export interface ApiProStatus {
  prix: number
  duree_jours: number
  devise: string
  numero_paiement: string
  methodes: Array<[string, string]>
  plan: 'gratuit' | 'pro'
  pro_actif: boolean
  pro_depuis: string | null
  pro_jusqu_a: string | null
  limite_gratuite: number
  annonces_utilisees: number
  demande_en_attente: ApiAbonnementPro | null
  dernier_abonnement: ApiAbonnementPro | null
}

export interface ApiOwnerStats {
  total: {
    annonces: number
    vues: number
    favoris: number
    interesses: number
    demandes: number
  }
  par_annonce: Array<{
    id: number
    titre: string
    ville: string
    statut: string
    prix: number
    vues: number
    favoris: number
    interesses: number
    demandes: number
  }>
  pro_jusqu_a: string | null
}

export interface ApiPaginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface ApiMessage {
  id: number
  conversation: number
  expediteur: {
    id: number
    username: string
    first_name: string
    last_name: string
    role: string
    ville: string
    avatar: string
  }
  contenu: string
  created_at: string
}

export interface ApiConversation {
  id: number
  type: string
  participants: Array<{
    id: number
    username: string
    first_name: string
    last_name: string
    role: string
    ville: string
    avatar: string
  }>
  groupe: number | null
  titre_groupe: string | null
  logement: number | null
  messages: ApiMessage[]
  non_lus: number
  updated_at: string
}

export interface ApiProposition {
  id: number
  expediteur: {
    id: number
    username: string
    first_name: string
    last_name: string
    ville: string
    bio: string
    avatar: string
  }
  destinataire: {
    id: number
    username: string
    first_name: string
    last_name: string
    ville: string
    bio: string
    avatar: string
  }
  score: number
  explications: Array<{
    critere: string
    points: number
    points_max: number
    satisfait: boolean
    raison: string
  }>
  statut: 'en_attente' | 'acceptee' | 'refusee'
  groupe_id: number | null
  conversation_id: number | null
  created_at: string
  repondu_at: string | null
}

export interface ApiRequest {
  id: number
  logement: number
  logement_titre: string
  logement_prix: number
  locataire: number
  locataire_nom: string
  locataire_ville: string
  locataire_avatar: string
  proprietaire: number
  proprietaire_nom: string
  message: string
  date_souhaitee: string | null
  statut: 'en_attente' | 'acceptee' | 'refusee'
  created_at: string
}

export interface ApiNotification {
  id: number
  type: string
  titre: string
  corps: string
  lien: string
  lue: boolean
  created_at: string
}

export interface ApiAnomaly {
  id: number
  logement: number
  logement_titre: string
  logement_ville: string
  logement_prix: number
  prix_predit: number
  ecart_pct: number
  message: string
  statut: 'a_verifier' | 'en_revue' | 'valide'
  created_at: string
}

export interface ApiIncoherence {
  logement: { id: number; titre: string; ville: string; statut: string; proprietaire: string }
  score_qualite: number
  incoherences: Array<{ code: string; message: string; gravite: string }>
  analyse_le: string
}

export interface ApiSuggestion {
  profil: {
    id: number
    username: string
    first_name: string
    last_name: string
    ville: string
    bio: string
    avatar: string
    date_joined: string
  }
  coloc: ApiPrefs
  score: number
  explications: Array<{ critere: string; raison: string; satisfait: boolean }>
  critères_communs: string[]
  critères_divergents: string[]
}

export interface ApiGroupMember {
  id: number
  user: {
    id: number
    username: string
    first_name: string
    last_name: string
    ville: string
    bio: string
    avatar: string
    date_joined: string
  }
  statut: 'invite' | 'membre'
  invite_par: number | null
  created_at: string
}

export interface ApiGroup {
  id: number
  nom: string
  cree_par: ApiSuggestion['profil']
  membres: ApiGroupMember[]
  groupe_origine?: number | null
  proprietaire?: number | null
  created_at: string
}

export interface ApiGroupInvitation {
  membre_id: number
  groupe: ApiGroup
  invite_par: ApiSuggestion['profil']
}

export interface ApiGroupReco {
  logement: ApiListing
  score: number
  score_regles?: number
  modele?: string
  explications: Array<{ critere: string; points: number; points_max: number; satisfait: boolean; raison: string }>
}

export interface ApiPublicProfile {
  profil: ApiSuggestion['profil']
  coloc: ApiPrefs
}

const media = (url: string) => {
  if (!url) return ''
  try {
    const parsed = new URL(url)
    if (parsed.pathname.startsWith('/media/')) return parsed.pathname
  } catch {
    // URL relative
  }
  return url
}

export const cover = (photos: ApiPhoto[] | undefined) =>
  photos && photos.length ? media(photos[0].image) : ''

export const allPhotos = (photos: ApiPhoto[] | undefined) =>
  (photos ?? []).map((p) => media(p.image)).filter(Boolean)

export const backend = {
  login: (email: string, password: string) =>
    api.post<{ access: string; refresh: string; user: ApiUser }>('/auth/login/', { email, password }),

  register: (payload: {
    username: string
    email: string
    password: string
    first_name: string
    last_name: string
    role: 'locataire' | 'proprietaire'
    ville?: string
    preferences?: Partial<ApiPrefs>
  }) => api.post<{ access: string; refresh: string; user: ApiUser }>('/auth/register/', payload),

  forgotPassword: (email: string) =>
    api.post<{ detail: string }>('/auth/forgot-password/', { email }),

  me: () => api.get<ApiUser>('/me/'),
  updateMe: (patch: Partial<ApiUser>) => api.patch<ApiUser>('/me/', patch),
  prefs: () => api.get<ApiPrefs>('/me/preferences/'),
  updatePrefs: (patch: Partial<ApiPrefs>) => api.patch<ApiPrefs>('/me/preferences/', patch),

  listings: (params: Record<string, unknown> = {}) =>
    api.get<ApiPaginated<ApiListing>>('/logements/', {
      params: { page_size: 100, ...params },
    }),
  listing: (id: string) => api.get<ApiListing>(`/logements/${id}/`),
  createListing: (payload: Record<string, unknown>, draft = false) =>
    api.post<ApiListing>('/logements/', { ...payload, statut: draft ? 'brouillon' : 'en_attente' }),
  // Monétisation — boost payant d'une annonce (20 DT, 7 jours)
  boostStatus: (id: string) => api.get<ApiBoostStatus>(`/logements/${id}/boost/`),
  requestBoost: (id: string, payload: { methode: string; reference_paiement: string }) =>
    api.post<ApiBoost>(`/logements/${id}/boost/`, payload),
  adminBoosts: () =>
    api.get<{ boosts: ApiBoost[]; stats: { revenus: number; actifs: number; en_attente: number } }>(
      '/admin/boosts/',
    ),
  decideBoost: (id: number, action: 'valider' | 'refuser') =>
    api.post<ApiBoost>(`/admin/boosts/${id}/decision/`, { action }),
  // Monétisation — abonnement Pro propriétaire (49 DT / mois)
  proStatus: () => api.get<ApiProStatus>('/me/abonnement-pro/'),
  requestPro: (payload: { methode: string; reference_paiement: string }) =>
    api.post<ApiAbonnementPro>('/me/abonnement-pro/', payload),
  ownerStats: () => api.get<ApiOwnerStats>('/me/statistiques/'),
  adminPro: () =>
    api.get<{
      abonnements: ApiAbonnementPro[]
      stats: { revenus: number; actifs: number; en_attente: number }
    }>('/admin/abonnements-pro/'),
  decidePro: (id: number, action: 'valider' | 'refuser') =>
    api.post<ApiAbonnementPro>(`/admin/abonnements-pro/${id}/decision/`, { action }),
  updateListing: (id: string, payload: Record<string, unknown>) =>
    api.patch<ApiListing>(`/logements/${id}/`, payload),
  deleteListing: (id: string) => api.delete(`/logements/${id}/`),
  submitListing: (id: string) => api.post(`/logements/${id}/submit/`),
  uploadPhoto: (logement: string, image: Blob, ordre: number) => {
    const form = new FormData()
    form.append('logement', logement)
    form.append('ordre', String(ordre))
    form.append('image', image, `photo-${ordre}.jpg`)
    return api.post('/photos/', form)
  },

  favorites: () => api.get<ApiPaginated<ApiListing>>('/me/favoris/'),
  toggleFavorite: (id: string) => api.post<{ favori: boolean }>(`/logements/${id}/favori/`),

  conversations: () => api.get<ApiConversation[]>('/conversations/'),
  conversation: (id: string) =>
    api.get<{ conversation: ApiConversation; messages: ApiMessage[] }>(`/conversations/${id}/`),
  openConversation: (destinataire_id: number, logement_id?: string) =>
    api.post<ApiConversation>('/conversations/', { destinataire_id, logement_id }),
  sendMessage: (id: string, contenu: string) =>
    api.post<ApiMessage>(`/conversations/${id}/messages/`, { contenu }),
  markConversationRead: (id: string) => api.post(`/conversations/${id}/luer/`),

  notifications: (all = false) =>
    api.get<{ non_lues: number; notifications: ApiNotification[] }>('/notifications/', {
      params: all ? { toutes: 1 } : undefined,
    }),
  markNotificationsRead: () => api.post('/notifications/lues/'),

  requests: () => api.get<ApiRequest[]>('/demandes-visite/'),
  createRequest: (payload: { logement: string; message: string; date_souhaitee?: string }) =>
    api.post<ApiRequest>('/demandes-visite/', payload),
  respondRequest: (id: string, action: 'accepter' | 'refuser') =>
    api.post<ApiRequest>(`/demandes-visite/${id}/repondre/`, { action }),

  suggestions: () => api.get<{ count: number; suggestions: ApiSuggestion[] }>('/colocation/suggestions/'),

  // Groupes de colocation (EPIC 8)
  groups: () => api.get<ApiGroup[]>('/groupes/'),
  createGroup: (nom: string) => api.post<ApiGroup>('/groupes/', { nom }),
  deleteGroup: (id: number) => api.delete(`/groupes/${id}/`),
  leaveGroup: (id: number) => api.post(`/groupes/${id}/quitter/`),
  inviteMember: (groupId: number, userId: number) =>
    api.post(`/groupes/${groupId}/inviter/`, { user_id: userId }),
  groupInvitations: () =>
    api.get<{ count: number; invitations: ApiGroupInvitation[] }>('/colocation/invitations/'),
  respondGroupInvitation: (membreId: number, action: 'accepter' | 'refuser') =>
    api.post(`/groupes/invitations/${membreId}/repondre/`, { action }),
  openGroupConversation: (groupeId: number) =>
    api.post<ApiConversation>('/conversations/', { groupe_id: groupeId }),
  contactGroupOwner: (groupeId: number, logementId: string, message?: string) =>
    api.post<ApiConversation>(`/groupes/${groupeId}/contacter/`, {
      logement_id: logementId,
      message,
    }),
  groupRecommendations: (groupId: number) =>
    api.get<{
      groupe: ApiGroup
      profil_groupe: {
        budget_total: number | null
        nb_membres: number
        ville: string | null
        chambres: number | null
        budgets_individuels: number[]
      }
      count: number
      resultats: ApiGroupReco[]
    }>(`/groupes/${groupId}/recommandations/`),
  publicProfiles: () => api.get<{ count: number; profils: ApiPublicProfile[] }>('/colocation/profils/'),
  proposeMatch: (destinataire_id: number, message?: string) =>
    api.post('/colocation/propositions/', { destinataire_id, message }),
  propositions: () => api.get<ApiProposition[]>('/colocation/propositions/'),
  respondProposal: (id: number, action: 'accepter' | 'refuser') =>
    api.post<ApiProposition>(`/colocation/propositions/${id}/repondre/`, { action }),

  searchNatural: (q: string, budgetBinomes?: number[], inclureCaution = false) => {
    const budgets = (budgetBinomes ?? []).filter((b) => b > 0)
    return api.get<{
      requete: string
      criteres: Array<{ critere?: string; explication?: string; raison?: string } | string>
      filtres: Record<string, unknown>
      budget_total: number | null
      budget_binome: number | null
      budget_binomes: number[] | null
      caution_incluse: boolean
      count: number
      resultats: ApiListing[]
    }>('/search-natural/', {
      params: {
        q,
        ...(budgets.length ? { budget_binome: budgets.join(',') } : {}),
        ...(inclureCaution ? { inclure_caution: 1 } : {}),
      },
    })
  },

  estimate: (payload: Record<string, unknown>) =>
    api.post<{
      prix_estime: number
      intervalle_bas: number
      intervalle_haut: number
      metriques?: Record<string, unknown>
    }>('/estimate-price/', payload),
  describe: (payload: Record<string, unknown>) =>
    api.post<{ description: string }>('/describe-listing/', payload),
  analyze: (id: string) => api.post(`/logements/${id}/analyze/`),
  recommendations: () =>
    api.get<{ resultats: Array<{ logement: ApiListing; score: number }> }>('/recommendations/', {
      params: { limit: 12 },
    }),

  adminUsers: (role?: string) =>
    api.get<ApiPaginated<ApiUser>>('/admin/utilisateurs/', {
      params: { page_size: 100, ...(role ? { role } : {}) },
    }),
  suspendUser: (id: string, suspend: boolean) =>
    api.post(`/admin/utilisateurs/${id}/suspension/`, {
      action: suspend ? 'suspendre' : 'reactiver',
    }),
  adminDashboard: () => api.get<Record<string, never>>('/admin/dashboard/'),
  pending: () => api.get<ApiListing[]>('/admin/annonces/en-attente/'),
  moderate: (id: string, decision: 'accepte' | 'refuse', justification: string) =>
    api.post(`/admin/annonces/${id}/decision/`, { decision, justification }),
  anomalies: () => api.get<ApiAnomaly[]>('/admin/anomalies/'),
  resolveAnomaly: (id: string, statut: 'valide' | 'en_revue' | 'a_verifier') =>
    api.post(`/admin/anomalies/${id}/traiter/`, { statut }),
  incoherences: () => api.get<ApiIncoherence[]>('/admin/annonces/incoherences/'),
  resolveIncoherence: (logement: string) =>
    api.post(`/admin/annonces/${logement}/incoherences/traiter/`),
}

export { media }
