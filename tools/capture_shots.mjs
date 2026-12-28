// Capture réelle des écrans Homey via Edge headless + CDP (script temporaire)
import { spawn } from 'node:child_process'
import { writeFileSync, mkdirSync } from 'node:fs'
import { setTimeout as sleep } from 'node:timers/promises'

const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const PORT = 9333
const BASE = 'http://127.0.0.1:5173'
const OUT = 'rapport/screenshots'
const PASS = 'homey2026'

mkdirSync(OUT, { recursive: true })

const edge = spawn(EDGE, [
  `--remote-debugging-port=${PORT}`,
  '--headless=new',
  '--disable-gpu',
  '--no-first-run',
  '--no-default-browser-check',
  `--user-data-dir=${process.env.TEMP || '/tmp'}/edge-homey-shots`,
  '--window-size=1440,900',
  'about:blank',
], { stdio: 'ignore' })

async function getWs() {
  for (let i = 0; i < 40; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`)
      const list = await res.json()
      const page = list.find((t) => t.type === 'page')
      if (page) return page.webSocketDebuggerUrl
    } catch { /* pas prêt */ }
    await sleep(250)
  }
  throw new Error('Edge CDP indisponible')
}

const ws = new WebSocket(await getWs())
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject })
let seq = 0
const pending = new Map()
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data)
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id)
    pending.delete(msg.id)
    msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result)
  }
}
function send(method, params = {}) {
  const id = ++seq
  ws.send(JSON.stringify({ id, method, params }))
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }))
}

await send('Page.enable')
await send('Runtime.enable')
await send('Emulation.setDeviceMetricsOverride', {
  width: 1440, height: 900, deviceScaleFactor: 1.5, mobile: false,
})

async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails))
  return r.result.value
}

async function go(path, wait = 2600) {
  await send('Page.navigate', { url: BASE + path })
  await sleep(wait)
}

async function shot(name, full = false) {
  let params = { format: 'png' }
  if (full) {
    const metrics = await send('Page.getLayoutMetrics')
    const h = Math.min(Math.ceil(metrics.cssContentSize.height), 1700)
    params = {
      format: 'png',
      captureBeyondViewport: true,
      clip: { x: 0, y: 0, width: 1440, height: h, scale: 1 },
    }
  }
  const { data } = await send('Page.captureScreenshot', params)
  writeFileSync(`${OUT}/${name}.png`, Buffer.from(data, 'base64'))
  console.log('saved', name)
}

async function login(email) {
  const res = await fetch('http://127.0.0.1:8000/api/v1/auth/login/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password: PASS }),
  })
  if (!res.ok) throw new Error(`login ${email}: ${res.status} ${await res.text()}`)
  return res.json()
}

async function as(email, routes, extra = {}) {
  await go('/login', 1200)
  const data = await login(email)
  const session = JSON.stringify({ user: data.user, tokens: { access: data.access, refresh: data.refresh } })
  await evaluate(`localStorage.setItem('homey_auth', ${JSON.stringify(session)}); true`)
  for (const [name, path, full] of routes) {
    await go(path, extra.wait || 3000)
    await evaluate('window.scrollTo(0,0); true')
    await sleep(400)
    await shot(name, Boolean(full))
  }
}

try {
  // Visiteur (non connecté)
  await go('/login', 800)
  await evaluate(`localStorage.removeItem('homey_auth'); true`)
  await go('/', 2500)
  await shot('01-home', true)
  await go('/login', 1500)
  await shot('02-login')
  await go('/signup', 1500)
  await shot('03-signup')
  await go('/properties', 3000)
  await shot('04-explore')
  await go('/ai-features', 2000)
  await shot('05-ai-features', true)
  await go('/how-it-works', 2000)
  await shot('06-how-it-works', true)

  // Locataire : Yasmine
  await as('demo_locataire2@homey.tn', [
    ['07-property-detail', '/properties/309', false],
    ['08-ai-search', '/search/ai?q=appartement%20meubl%C3%A9%20%C3%A0%20Ariana%20moins%20de%20900%20DT', false],
    ['09-roommates', '/roommates', false],
    ['10-messages-group', '/messages/12', false],
    ['11-profile', '/profile', false],
  ])

  // Propriétaire : Youssef
  await as('youssef.benali@example.com', [
    ['12-owner-dashboard', '/owner', false],
    ['13-owner-listings', '/owner/listings', false],
    ['14-owner-add-property', '/owner/listings/new', false],
    ['15-owner-requests', '/owner/requests', false],
    ['16-owner-pro', '/owner/pro', false],
    ['17-owner-messages-group', '/owner/messages/12', false],
  ])

  // Administrateur : Sofia
  await as('sofia.naceur@example.com', [
    ['18-admin-dashboard', '/admin', false],
    ['19-admin-pending', '/admin/pending', false],
    ['20-admin-alerts', '/admin/alerts', false],
    ['21-admin-users', '/admin/users', false],
    ['22-admin-boosts', '/admin/boosts', false],
    ['23-admin-pro', '/admin/pro', false],
    ['24-admin-statistics', '/admin/statistics', false],
  ])
} finally {
  ws.close()
  edge.kill()
}
