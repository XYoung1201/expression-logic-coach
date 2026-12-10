// A visitor's own model keys stay in this browser. They travel with each coaching
// request over HTTPS; the server uses them in memory for that one call and keeps nothing.
const STORE = 'yanjing.v1.keys'
const KEY_SHAPE = /^[\x21-\x7e]{8,256}$/

function all() {
  try {
    const value = JSON.parse(localStorage.getItem(STORE))
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  } catch { return {} }
}

export function readKey(provider) {
  const key = all()[provider]
  return typeof key === 'string' && KEY_SHAPE.test(key) ? key : ''
}

export function validKey(key) {
  return KEY_SHAPE.test(String(key ?? '').trim())
}

export function saveKey(provider, key) {
  const value = String(key ?? '').trim()
  if (!validKey(value)) return false
  try { localStorage.setItem(STORE, JSON.stringify({...all(), [provider]: value})); return true }
  catch { return false }
}

export function clearKey(provider) {
  const keys = all()
  delete keys[provider]
  try {
    if (Object.keys(keys).length) localStorage.setItem(STORE, JSON.stringify(keys))
    else localStorage.removeItem(STORE)
  } catch { /* storage unavailable: nothing was kept */ }
}

export function maskKey(key) {
  return key.length > 8 ? key.slice(0, 3) + '…' + key.slice(-4) : '已保存'
}

// Adds the visitor's key for the chosen provider to an /api/coach payload, if there is one.
export function withKey(payload) {
  const key = payload.provider && payload.provider !== 'local' ? readKey(payload.provider) : ''
  return key ? {...payload, apiKey: key} : payload
}
