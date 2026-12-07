<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

const user = ref(null)
const authMode = ref('login')
const email = ref('')
const password = ref('')
const authBusy = ref(false)
const activePage = ref('match')
const wardrobe = ref([])
const savedLooks = ref([])
const loading = ref(false)
const error = ref('')
const notice = ref('')

const itemName = ref('')
const itemCategory = ref('Clothing')
const itemColor = ref('')
const itemPattern = ref('')
const itemOccasion = ref('Casual errands')
const itemFormality = ref('Casual')
const itemFile = ref(null)
const itemPreview = ref('')
const savingItem = ref(false)

const shoppingFiles = ref([])
const shoppingPreview = computed(() => shoppingFiles.value[0]?.url || '')
const shoppingCanvas = ref(null)
const shoppingImageReady = ref(false)
const selectedCrop = ref(null)
const cropHint = ref('')
const occasion = ref('Casual errands')
const targetItem = ref('Top')
const notes = ref('')
const matching = ref(false)
const result = ref(null)
const cutoutError = ref('')
const selectedWardrobeIds = ref([])
let sourceShoppingImage = null
let cropDragStart = null

const wardrobeProgress = computed(() => Math.min(wardrobe.value.length, 10))
const greetingName = computed(() => user.value?.email?.split('@')[0] || 'there')
const mannequinRegions = {
  top: { x: 68, y: 84, width: 124, height: 126, anchor: 'xMidYMax' },
  bottoms: { x: 84, y: 210, width: 92, height: 150, anchor: 'xMidYMin' },
  dress: { x: 70, y: 84, width: 120, height: 234, anchor: 'xMidYMid' },
  hijab: { x: 76, y: 6, width: 108, height: 148, anchor: 'xMidYMax' },
  hat: { x: 58, y: -14, width: 144, height: 80, anchor: 'xMidYMax' },
  bag: { x: 31, y: 131, width: 78, height: 104, anchor: 'xMidYMax' },
  bracelet: { x: 54, y: 92, width: 152, height: 80, anchor: 'xMidYMax' },
  shoes: { x: 74, y: 316, width: 120, height: 64, anchor: 'xMidYMax' },
}
function targetRegionFor(targetItem) {
  return {
    Top: 'top',
    Other: 'top',
    Bottoms: 'bottoms',
    'Dress / kurung': 'dress',
    'Hijab / shawl': 'hijab',
    Hat: 'hat',
    Bag: 'bag',
    Bracelet: 'bracelet',
    Shoes: 'shoes',
  }[targetItem] || 'top'
}
const accessoryRegions = {
  Hijab: 'hijab',
  Shoes: 'shoes',
  Bag: 'bag',
  Hat: 'hat',
  Bracelet: 'bracelet',
}
const regionDepth = { bottoms: 0, dress: 1, top: 2, shoes: 2, hijab: 3, hat: 3, bag: 4, bracelet: 5 }
const failedCutouts = ref(new Set())
const layoutAdjustments = ref({})
let draggingOverlay = null
let dragSvgPoint = null
function svgPoint(event) {
  const svg = event.currentTarget.ownerSVGElement || event.currentTarget
  if (!svg.createSVGPoint || !svg.getScreenCTM()) return null
  const point = svg.createSVGPoint()
  point.x = event.clientX
  point.y = event.clientY
  return point.matrixTransform(svg.getScreenCTM().inverse())
}
function beginOverlayDrag(event, overlay) {
  draggingOverlay = overlay.key
  event.currentTarget.setPointerCapture(event.pointerId)
  event.preventDefault()
}
function moveOverlayDrag(event, overlay) {
  if (draggingOverlay !== overlay.key) return
  const point = svgPoint(event)
  if (!point) return
  if (!dragSvgPoint) {
    dragSvgPoint = point
    return
  }
  const entry = layoutAdjustments.value[overlay.key] || { x: 0, y: 0, scale: 1 }
  layoutAdjustments.value = {
    ...layoutAdjustments.value,
    [overlay.key]: {
      x: Math.max(-150, Math.min(150, entry.x + point.x - dragSvgPoint.x)),
      y: Math.max(-200, Math.min(200, entry.y + point.y - dragSvgPoint.y)),
      scale: entry.scale,
    },
  }
  dragSvgPoint = point
}
function endOverlayDrag() {
  draggingOverlay = null
  dragSvgPoint = null
}
function resizeOverlay(event, overlay) {
  event.preventDefault()
  adjustScale(overlay, event.deltaY < 0 ? 1.08 : 0.93)
}
const selectedOverlayKey = ref(null)
function selectOverlay(overlay) {
  selectedOverlayKey.value = overlay.key
}
function adjustScale(overlay, multiplier) {
  const entry = layoutAdjustments.value[overlay.key] || { x: 0, y: 0, scale: 1 }
  layoutAdjustments.value = {
    ...layoutAdjustments.value,
    [overlay.key]: {
      x: entry.x,
      y: entry.y,
      scale: Math.max(0.3, Math.min(3, roundScale(entry.scale * multiplier))),
    },
  }
}
function setScale(overlay, scale) {
  const entry = layoutAdjustments.value[overlay.key] || { x: 0, y: 0, scale: 1 }
  layoutAdjustments.value = {
    ...layoutAdjustments.value,
    [overlay.key]: { x: entry.x, y: entry.y, scale: Math.max(0.3, Math.min(3, roundScale(scale))) },
  }
}
function roundScale(value) {
  return Math.round(value * 100) / 100
}
const selectedOverlay = computed(() => mannequinOverlays.value.find((overlay) => overlay.key === selectedOverlayKey.value))
const selectedScale = computed(() => roundScale((layoutAdjustments.value[selectedOverlayKey.value] || { scale: 1 }).scale))
const savingLayout = ref(false)
async function saveLayout() {
  if (!result.value) return
  clearMessage()
  savingLayout.value = true
  try {
    await api(`/api/matches/${result.value.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mannequin_layout: layoutAdjustments.value, is_saved: true }),
    })
    result.value.mannequin_layout = { ...layoutAdjustments.value }
    result.value.is_saved = true
    notice.value = 'Outfit layout saved with this look.'
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    savingLayout.value = false
  }
}
function resetLayout() {
  layoutAdjustments.value = {}
}
const flexibleTargets = ['Top', 'Other']
const clothingSlots = ['top', 'bottoms']
const mannequinOverlays = computed(() => {
  if (!result.value) return []
  const shoppingItems = result.value.shopping_items?.length
    ? result.value.shopping_items
    : [{
        cutout_image_url: result.value.cutout_image_url,
        image_url: result.value.shopping_image_url,
        target_item: result.value.target_item,
      }]
  const pending = []
  shoppingItems.forEach((item, index) => {
    pending.push({
      key: `shopping-${index}`,
      cutoutUrl: item.cutout_image_url,
      originalUrl: item.image_url,
      desiredRegion: flexibleTargets.includes(item.target_item) ? null : targetRegionFor(item.target_item),
    })
  })
  for (const item of result.value.wardrobe_items) {
    pending.push({
      key: `wardrobe-${item.id}`,
      cutoutUrl: item.cutout_image_url,
      originalUrl: item.image_url,
      desiredRegion: accessoryRegions[item.category] || null,
      isClothing: item.category === 'Clothing',
    })
  }

  const occupied = new Set()
  const overlays = []
  // Fixed-region pieces (hijab, hat, shoes, bag, bracelet, dress, bottoms) claim their spot first.
  for (const piece of pending) {
    if (piece.desiredRegion && piece.desiredRegion !== 'top') {
      occupied.add(piece.desiredRegion)
      overlays.push({ ...piece, region: piece.desiredRegion })
    }
  }
  // Garments fill the torso then the legs in order, so a second garment
  // always sits below the first and above the shoes.
  const freeSlots = clothingSlots.filter((slot) => !occupied.has(slot))
  for (const piece of pending) {
    if (piece.desiredRegion || occupied.has('dress')) continue
    const slot = freeSlots.shift()
    if (!slot) continue
    occupied.add(slot)
    overlays.push({ ...piece, region: slot })
  }

  return overlays
    .map((overlay) => {
      const adjustment = layoutAdjustments.value[overlay.key] || { x: 0, y: 0, scale: 1 }
      return {
        ...overlay,
        regionBox: mannequinRegions[overlay.region] || mannequinRegions.top,
        href: failedCutouts.value.has(overlay.cutoutUrl) ? overlay.originalUrl : overlay.cutoutUrl,
        transform: `translate(${adjustment.x}, ${adjustment.y}) scale(${adjustment.scale})`,
        isDragging: draggingOverlay === overlay.key,
        depth: regionDepth[overlay.region] ?? 2,
      }
    })
    .sort((first, second) => first.depth - second.depth)
})
function onCutoutError(event) {
  const url = event.target.getAttribute('href')
  if (!url || failedCutouts.value.has(url)) return
  failedCutouts.value = new Set(failedCutouts.value).add(url)
  cutoutError.value = 'Background removal was unavailable for some photos, so the original photos are shown on the mannequin.'
}
const scoreFactors = [
  { key: 'color_harmony', label: 'Colour harmony', weight: 25 },
  { key: 'occasion_formality', label: 'Occasion & formality', weight: 20 },
  { key: 'item_role_fit', label: 'Item/category fit', weight: 20 },
  { key: 'wardrobe_accessory_coordination', label: 'Wardrobe & accessory pairing', weight: 25 },
  { key: 'pattern_style_cohesion', label: 'Pattern & style', weight: 10 },
]
const legacyScoreFactors = [
  { key: 'color_harmony', label: 'Colour harmony', weight: 30 },
  { key: 'occasion_formality', label: 'Occasion & formality', weight: 25 },
  { key: 'wardrobe_compatibility', label: 'Wardrobe compatibility', weight: 25 },
  { key: 'pattern_coordination', label: 'Pattern & style', weight: 20 },
]
function scoreFactorsFor(breakdown) {
  return breakdown?.item_role_fit === undefined ? legacyScoreFactors : scoreFactors
}
function pairingItem(pairing) {
  const identifier = String(pairing).match(/\b(?:ID\s*|#)(\d+)\b/i)?.[1]
  return identifier ? wardrobe.value.find((item) => item.id === Number(identifier)) : null
}
const navItems = [
  { id: 'match', label: 'Outfit match', icon: '✳' },
  { id: 'wardrobe', label: 'My wardrobe', icon: '▦' },
  { id: 'saved', label: 'Saved looks', icon: '♡' },
]

async function api(path, options = {}) {
  const response = await fetch(path, { credentials: 'include', ...options })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error || 'Something went wrong. Please try again.')
  return data
}

function clearMessage() {
  error.value = ''
  notice.value = ''
}

async function loadWardrobe() {
  wardrobe.value = await api('/api/wardrobe')
  const wardrobeIds = new Set(wardrobe.value.map((item) => item.id))
  selectedWardrobeIds.value = selectedWardrobeIds.value.filter((id) => wardrobeIds.has(id))
}

async function loadSavedLooks() {
  savedLooks.value = await api('/api/matches')
}

async function restoreSession() {
  try {
    const data = await api('/api/auth/me')
    user.value = data.user
    if (user.value) await loadWardrobe()
  } catch (requestError) {
    error.value = requestError.message
  }
}

async function submitAuth() {
  clearMessage()
  authBusy.value = true
  try {
    const endpoint = authMode.value === 'login' ? '/api/auth/login' : '/api/auth/register'
    const data = await api(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: email.value, password: password.value }),
    })
    user.value = data.user
    password.value = ''
    await loadWardrobe()
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    authBusy.value = false
  }
}

async function useDemoAccount() {
  authMode.value = 'login'
  email.value = 'demo@mumstylist.local'
  password.value = 'MumStylistDemo2026!'
  await submitAuth()
}

async function signOut() {
  await api('/api/auth/logout', { method: 'POST' })
  user.value = null
  wardrobe.value = []
  selectedWardrobeIds.value = []
  savedLooks.value = []
  result.value = null
  activePage.value = 'match'
  clearMessage()
}

function setItemPhoto(event) {
  const file = event.target.files?.[0] || null
  if (itemPreview.value) URL.revokeObjectURL(itemPreview.value)
  itemFile.value = file
  itemPreview.value = file ? URL.createObjectURL(file) : ''
}

function loadPrimaryShoppingImage() {
  const primary = shoppingFiles.value[0]
  shoppingImageReady.value = false
  selectedCrop.value = null
  sourceShoppingImage = null
  if (!primary) return

  const image = new Image()
  image.onload = async () => {
    sourceShoppingImage = image
    await nextTick()
    const canvas = shoppingCanvas.value
    if (!canvas) return
    canvas.width = image.naturalWidth
    canvas.height = image.naturalHeight
    shoppingImageReady.value = true
    cropHint.value = 'Optional: drag a box around the first item to ignore the model and background.'
    drawShoppingCanvas()
  }
  image.onerror = () => {
    error.value = 'This photo could not be opened. Please choose another image.'
  }
  image.src = primary.url
}

function setShoppingPhoto(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  clearMessage()
  const validFiles = files.filter((file) => {
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 8 * 1024 * 1024) {
      error.value = 'Choose JPG, PNG or WEBP photos under 8 MB each.'
      return false
    }
    return true
  })
  const slots = Math.max(0, 4 - shoppingFiles.value.length)
  if (validFiles.length > slots) {
    error.value = 'You can include up to 4 shopping item photos per outfit check.'
  }
  const startingIndex = shoppingFiles.value.length
  shoppingFiles.value.push(...validFiles.slice(0, slots).map((file, index) => ({
    file,
    url: URL.createObjectURL(file),
    targetItem: startingIndex + index === 0 ? targetItem.value : 'Other',
  })))
  if (!shoppingFiles.value.length) return
  result.value = null
  loadPrimaryShoppingImage()
}

function removeShoppingPhoto(index) {
  const [removed] = shoppingFiles.value.splice(index, 1)
  if (removed) URL.revokeObjectURL(removed.url)
  selectedCrop.value = null
  cropHint.value = ''
  result.value = null
  loadPrimaryShoppingImage()
}

function toggleWardrobeSelection(itemId) {
  const index = selectedWardrobeIds.value.indexOf(itemId)
  if (index >= 0) selectedWardrobeIds.value.splice(index, 1)
  else if (selectedWardrobeIds.value.length < 10) selectedWardrobeIds.value.push(itemId)
  else error.value = 'Select up to 10 wardrobe pieces for one outfit check.'
}

function drawShoppingCanvas() {
  const canvas = shoppingCanvas.value
  if (!canvas || !sourceShoppingImage) return
  const context = canvas.getContext('2d')
  if (!context) return
  context.clearRect(0, 0, canvas.width, canvas.height)
  context.drawImage(sourceShoppingImage, 0, 0)
  const crop = selectedCrop.value
  if (!crop || crop.width <= 0 || crop.height <= 0) return
  context.fillStyle = 'rgba(35, 33, 29, 0.48)'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.clearRect(crop.x, crop.y, crop.width, crop.height)
  context.drawImage(
    sourceShoppingImage,
    crop.x, crop.y, crop.width, crop.height,
    crop.x, crop.y, crop.width, crop.height,
  )
  context.strokeStyle = '#d8b695'
  context.lineWidth = Math.max(3, canvas.width / 280)
  context.strokeRect(crop.x, crop.y, crop.width, crop.height)
}

function cropCoordinates(event) {
  const canvas = shoppingCanvas.value
  if (!canvas) return null
  const bounds = canvas.getBoundingClientRect()
  return {
    x: Math.max(0, Math.min(canvas.width, (event.clientX - bounds.left) * canvas.width / bounds.width)),
    y: Math.max(0, Math.min(canvas.height, (event.clientY - bounds.top) * canvas.height / bounds.height)),
  }
}

function beginCrop(event) {
  if (!shoppingImageReady.value) return
  event.preventDefault()
  event.currentTarget.setPointerCapture(event.pointerId)
  cropDragStart = cropCoordinates(event)
  selectedCrop.value = { x: cropDragStart.x, y: cropDragStart.y, width: 0, height: 0 }
  cropHint.value = 'Drag around just the item you want matched.'
  drawShoppingCanvas()
}

function updateCrop(event) {
  if (!cropDragStart) return
  const point = cropCoordinates(event)
  if (!point) return
  selectedCrop.value = {
    x: Math.min(cropDragStart.x, point.x),
    y: Math.min(cropDragStart.y, point.y),
    width: Math.abs(point.x - cropDragStart.x),
    height: Math.abs(point.y - cropDragStart.y),
  }
  drawShoppingCanvas()
}

function finishCrop(event) {
  if (!cropDragStart) return
  updateCrop(event)
  cropDragStart = null
  if (!selectedCrop.value || selectedCrop.value.width < 32 || selectedCrop.value.height < 32) {
    selectedCrop.value = null
    cropHint.value = 'That selection was too small. Drag a larger box around the item.'
  } else {
    cropHint.value = 'Selected area will be used for the outfit check.'
  }
  drawShoppingCanvas()
}

function clearCrop() {
  selectedCrop.value = null
  cropHint.value = 'Using the full photo. Crop around the item for a clearer match.'
  drawShoppingCanvas()
}

async function selectedShoppingImage(file) {
  const crop = selectedCrop.value
  if (!crop || !sourceShoppingImage) return file
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(crop.width)
  canvas.height = Math.round(crop.height)
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Could not prepare the selected area. Please try again.')
  context.drawImage(
    sourceShoppingImage,
    crop.x, crop.y, crop.width, crop.height,
    0, 0, canvas.width, canvas.height,
  )
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92))
  if (!blob) throw new Error('Could not prepare the selected area. Please try again.')
  return new File([blob], 'shopping-item-crop.jpg', { type: 'image/jpeg' })
}

async function addItem() {
  clearMessage()
  if (!itemFile.value) {
    error.value = 'Choose a photo of the item you already own.'
    return
  }
  savingItem.value = true
  const form = new FormData()
  form.append('name', itemName.value)
  form.append('category', itemCategory.value)
  form.append('color', itemColor.value)
  form.append('pattern', itemPattern.value)
  form.append('occasion', itemOccasion.value)
  form.append('formality', itemFormality.value)
  form.append('image', itemFile.value)
  try {
    await api('/api/wardrobe', { method: 'POST', body: form })
    await loadWardrobe()
    itemName.value = ''
    itemColor.value = ''
    itemPattern.value = ''
    itemFile.value = null
    if (itemPreview.value) URL.revokeObjectURL(itemPreview.value)
    itemPreview.value = ''
    notice.value = 'Added to your wardrobe.'
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    savingItem.value = false
  }
}

async function removeItem(item) {
  if (!window.confirm(`Remove “${item.name}” from your wardrobe?`)) return
  clearMessage()
  try {
    await api(`/api/wardrobe/${item.id}`, { method: 'DELETE' })
    await loadWardrobe()
    notice.value = 'Wardrobe item removed.'
  } catch (requestError) {
    error.value = requestError.message
  }
}

async function createMatch() {
  clearMessage()
  if (!shoppingFiles.value.length || !shoppingImageReady.value) {
    error.value = 'Add at least one shopping photo of the items you are considering.'
    return
  }
  if (!selectedWardrobeIds.value.length) {
    error.value = 'Select the wardrobe pieces you want the stylist to pair with this item.'
    return
  }
  matching.value = true
  result.value = null
  const form = new FormData()
  try {
    for (let index = 0; index < shoppingFiles.value.length; index += 1) {
      const item = shoppingFiles.value[index]
      const file = index === 0 ? await selectedShoppingImage(item.file) : item.file
      form.append('shopping_images', file, item.file.name)
    }
  } catch (requestError) {
    error.value = requestError.message
    matching.value = false
    return
  }
  form.append('occasion', occasion.value)
  form.append('shopping_categories', JSON.stringify(shoppingFiles.value.map((item) => item.targetItem)))
  form.append('wardrobe_item_ids', JSON.stringify(selectedWardrobeIds.value))
  form.append('notes', notes.value)
  try {
    result.value = await api('/api/matches/analyze', { method: 'POST', body: form })
    cutoutError.value = ''
    failedCutouts.value = new Set()
    layoutAdjustments.value = { ...(result.value.mannequin_layout || {}) }
    notice.value = 'Your outfit check is ready.'
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    matching.value = false
  }
}

async function toggleResult(key) {
  if (!result.value) return
  clearMessage()
  const nextValue = !result.value[key]
  try {
    await api(`/api/matches/${result.value.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ [key]: nextValue }),
    })
    result.value[key] = nextValue
    if (activePage.value === 'saved') await loadSavedLooks()
  } catch (requestError) {
    error.value = requestError.message
  }
}

async function toggleSavedLook(look, key) {
  clearMessage()
  const nextValue = !look[key]
  try {
    await api(`/api/matches/${look.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ [key]: nextValue }),
    })
    look[key] = nextValue
    if (!look.is_liked && !look.is_saved) {
      savedLooks.value = savedLooks.value.filter((saved) => saved.id !== look.id)
    }
  } catch (requestError) {
    error.value = requestError.message
  }
}

watch(activePage, async (page) => {
  clearMessage()
  if (!user.value) return
  loading.value = true
  try {
    if (page === 'wardrobe') await loadWardrobe()
    if (page === 'saved') await loadSavedLooks()
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    loading.value = false
  }
})

onMounted(restoreSession)
onUnmounted(() => {
  if (itemPreview.value) URL.revokeObjectURL(itemPreview.value)
  for (const item of shoppingFiles.value) URL.revokeObjectURL(item.url)
  sourceShoppingImage = null
})
</script>

<template>
  <main v-if="!user" class="auth-shell">
    <section class="auth-art">
      <a class="brand brand-light" href="#" aria-label="Mum's Stylist home">
        <span class="brand-mark">m</span>
        <span>mum's stylist</span>
      </a>
      <div class="auth-art-copy">
        <span class="eyebrow eyebrow-light">A little more thoughtful. A lot more you.</span>
        <h1>Love what you wear.<br /><em>Buy what you’ll use.</em></h1>
        <p>Your wardrobe, your style, and a friendly second opinion — all in one place.</p>
        <div class="art-collage" aria-hidden="true">
          <div class="collage-swatch swatch-clay">01 <span>keep</span></div>
          <div class="collage-swatch swatch-cream">02 <span>pair</span></div>
          <div class="collage-note">A wardrobe<br />that works<br /><i>for you.</i></div>
        </div>
      </div>
      <span class="auth-footnote">MADE FOR EVERYDAY OUTFIT DECISIONS · EST. WITH CARE</span>
    </section>

    <section class="auth-form-wrap">
      <div class="auth-form">
        <span class="eyebrow">YOUR PERSONAL WARDROBE STYLIST</span>
        <h2>{{ authMode === 'login' ? 'Welcome back' : 'Let’s get started' }}</h2>
        <p class="muted">{{ authMode === 'login' ? 'Sign in to pick up where you left off.' : 'Create an account to save your wardrobe and outfit ideas.' }}</p>
        <form class="stack-form" @submit.prevent="submitAuth">
          <label class="field-label" for="email">Email address</label>
          <input id="email" v-model="email" type="email" autocomplete="email" placeholder="you@example.com" required />
          <label class="field-label" for="password">Password</label>
          <input id="password" v-model="password" type="password" :autocomplete="authMode === 'login' ? 'current-password' : 'new-password'" placeholder="At least 8 characters" minlength="8" required />
          <p v-if="error" class="message message-error" role="alert">{{ error }}</p>
          <button class="button button-dark button-wide" type="submit" :disabled="authBusy">
            {{ authBusy ? 'One moment…' : authMode === 'login' ? 'Sign in' : 'Create my account' }}
            <span aria-hidden="true">↗</span>
          </button>
        </form>
        <div v-if="authMode === 'login'" class="demo-login">
          <div class="demo-login-heading"><span class="eyebrow">JUST LOOKING AROUND?</span><span class="demo-badge">SHARED DEMO</span></div>
          <p><strong>demo@mumstylist.local</strong><br /><span>Password: MumStylistDemo2026!</span></p>
          <button type="button" class="demo-button" :disabled="authBusy" @click="useDemoAccount">Enter the demo account <span>↗</span></button>
          <small>This account is shared. Please don’t upload personal photos or private information.</small>
        </div>
        <p class="auth-switch">
          {{ authMode === 'login' ? 'New here?' : 'Already have an account?' }}
          <button type="button" class="text-button" @click="authMode = authMode === 'login' ? 'register' : 'login'; clearMessage()">
            {{ authMode === 'login' ? 'Create an account' : 'Sign in' }}
          </button>
        </p>
        <p class="privacy-note">Your wardrobe is private to your account.</p>
      </div>
    </section>
  </main>

  <div v-else class="app-shell">
    <aside class="sidebar">
      <a class="brand" href="#" @click.prevent="activePage = 'match'">
        <span class="brand-mark">m</span>
        <span>mum's stylist<small>YOUR WARDROBE, REIMAGINED</small></span>
      </a>
      <div class="side-section-label">YOUR SPACE</div>
      <nav class="side-nav" aria-label="Main navigation">
        <button v-for="item in navItems" :key="item.id" type="button" class="nav-link" :class="{ 'nav-link-active': activePage === item.id }" @click="activePage = item.id">
          <span class="nav-icon">{{ item.icon }}</span>
          {{ item.label }}
          <span v-if="item.id === 'wardrobe' && wardrobe.length" class="nav-count">{{ wardrobe.length }}</span>
        </button>
      </nav>
      <div class="sidebar-bottom">
        <div class="wardrobe-progress">
          <div class="progress-label"><span>Wardrobe starter</span><span>{{ wardrobeProgress }}/10</span></div>
          <div class="progress-track"><span :style="{ width: `${wardrobeProgress * 10}%` }"></span></div>
          <p>Add a few favourites to get more thoughtful matches.</p>
          <button type="button" class="side-add" @click="activePage = 'wardrobe'">Add wardrobe pieces <span>↗</span></button>
        </div>
        <div class="account-row">
          <span class="avatar">{{ greetingName.slice(0, 1).toUpperCase() }}</span>
          <span class="account-email">{{ user.email }}</span>
          <button type="button" class="signout-button" aria-label="Sign out" title="Sign out" @click="signOut">↗</button>
        </div>
      </div>
    </aside>

    <section class="main-panel">
      <header class="topbar">
        <div class="breadcrumb">MY EDIT <span>/</span> {{ activePage === 'match' ? 'OUTFIT MATCH' : activePage === 'wardrobe' ? 'WARDROBE' : 'SAVED LOOKS' }}</div>
        <div class="topbar-right"><span class="online-dot"></span> Your style space</div>
      </header>

      <div class="page-content">
        <div v-if="error" class="message message-error page-message" role="alert">{{ error }}</div>
        <div v-if="notice" class="message message-success page-message" role="status">{{ notice }}</div>

        <template v-if="activePage === 'match'">
          <div class="page-heading heading-row">
            <div>
              <span class="eyebrow">A THOUGHTFUL SECOND OPINION</span>
              <h1>Will it work with <em>your wardrobe?</em></h1>
              <p>Let’s find out before it finds its way into your cart.</p>
            </div>
            <div class="date-stamp"><span>YOUR STYLE,</span><strong>YOUR WAY</strong><i>✳</i></div>
          </div>

          <section class="match-layout">
            <div class="match-main-card">
              <div class="section-topline"><span>01</span><span>THE PIECES YOU’RE CONSIDERING</span><span class="line"></span></div>
              <div class="upload-zone shopping-zone" :class="{ 'has-preview': shoppingPreview }">
                <input id="shopping-upload" class="sr-only" type="file" accept="image/png,image/jpeg,image/webp" multiple @change="setShoppingPhoto" />
                <template v-if="shoppingPreview">
                  <div class="crop-canvas-frame">
                    <canvas
                      ref="shoppingCanvas"
                      class="crop-canvas"
                      aria-label="First uploaded shopping photo. Drag to select the item to analyze."
                      @pointerdown="beginCrop"
                      @pointermove="updateCrop"
                      @pointerup="finishCrop"
                      @pointercancel="finishCrop"
                    ></canvas>
                  </div>
                  <div class="preview-tools">
                    <span>Drag a box around the first item</span>
                    <button v-if="selectedCrop" type="button" @click="clearCrop">Use full photo</button>
                    <label for="shopping-upload">Add photos</label>
                  </div>
                </template>
                <template v-else>
                  <label for="shopping-upload" class="upload-empty">
                    <span class="upload-icon">↑</span>
                    <strong>Drop a screenshot or tap to browse</strong>
                    <span>From Shopee, Lazada, TikTok Shop — wherever you found it.</span>
                    <small>Upload up to 4 item photos · JPG, PNG or WEBP · 8 MB each</small>
                  </label>
                </template>
              </div>
              <div v-if="shoppingFiles.length" class="shopping-items-list">
                <div v-for="(item, index) in shoppingFiles" :key="item.url" class="shopping-item-row">
                  <img :src="item.url" :alt="`Shopping item ${index + 1}`" />
                  <label class="input-group">
                    <span>ITEM {{ index + 1 }} CATEGORY</span>
                    <select v-model="item.targetItem">
                      <option>Top</option>
                      <option>Bottoms</option>
                      <option>Dress / kurung</option>
                      <option>Hijab / shawl</option>
                      <option>Shoes</option>
                      <option>Bag</option>
                      <option>Hat</option>
                      <option>Bracelet</option>
                      <option>Other</option>
                    </select>
                  </label>
                  <button type="button" class="remove-shopping-item" :aria-label="`Remove shopping item ${index + 1}`" @click="removeShoppingPhoto(index)">×</button>
                </div>
                <label v-if="shoppingFiles.length < 4" for="shopping-upload" class="add-shopping-item">+ Add another shopping item</label>
              </div>
              <p v-if="cropHint" class="crop-hint" role="status">{{ cropHint }}</p>

              <section class="wardrobe-selection" aria-label="Select wardrobe pieces to include">
                <div class="wardrobe-selection-heading">
                  <div><span class="eyebrow">ALREADY IN YOUR CLOSET</span><p>Select the wardrobe pieces you want the stylist to pair with this outfit check. Only the pieces you select are considered.</p></div>
                  <span>{{ selectedWardrobeIds.length }} selected</span>
                </div>
                <div class="wardrobe-selection-grid">
                  <label v-for="item in wardrobe" :key="item.id" class="wardrobe-choice" :class="{ selected: selectedWardrobeIds.includes(item.id) }">
                    <input type="checkbox" :checked="selectedWardrobeIds.includes(item.id)" @change="toggleWardrobeSelection(item.id)" />
                    <img :src="item.image_url" :alt="item.name" />
                    <span><strong>{{ item.name }}</strong><small>{{ item.category }} · {{ item.color }}</small></span>
                  </label>
                </div>
              </section>

              <div class="match-options">
                <label class="input-group">
                  <span>WHERE WILL YOU WEAR IT?</span>
                  <select v-model="occasion">
                    <option>Casual errands</option>
                    <option>Kenduri</option>
                    <option>Office</option>
                    <option>Raya</option>
                  </select>
                </label>
                <label class="input-group notes-group">
                  <span>ANYTHING ELSE? <i>OPTIONAL</i></span>
                  <input v-model="notes" type="text" maxlength="300" placeholder="e.g. Looking for something to go with my cream hijab" />
                </label>
              </div>
              <button class="button button-dark button-wide match-button" :disabled="matching || wardrobe.length === 0 || !shoppingImageReady" @click="createMatch">
                <span>{{ matching ? 'Finding your best pairings…' : 'Check my outfit match' }}</span>
                <span class="button-arrow">{{ matching ? '···' : '↗' }}</span>
              </button>
              <p v-if="wardrobe.length === 0" class="inline-hint">Add your first wardrobe piece before matching.</p>
              <p v-else-if="!selectedWardrobeIds.length" class="inline-hint">Select the wardrobe pieces you want the stylist to pair with this item.</p>
            </div>

            <aside class="match-aside">
              <div class="aside-card wardrobe-card">
                <div class="aside-heading"><span class="eyebrow">YOUR CLOSET, AT A GLANCE</span><button type="button" class="small-link" @click="activePage = 'wardrobe'">VIEW ALL ↗</button></div>
                <div v-if="wardrobe.length" class="closet-preview">
                  <img v-for="item in wardrobe.slice(0, 4)" :key="item.id" :src="item.image_url" :alt="item.name" />
                  <span v-if="wardrobe.length > 4" class="more-items">+{{ wardrobe.length - 4 }}</span>
                </div>
                <div v-else class="closet-empty"><span>▧</span><p>Your favourite pieces will feel at home here.</p></div>
                <div class="closet-count"><strong>{{ wardrobe.length }}</strong><span>{{ wardrobe.length === 1 ? 'piece in your edit' : 'pieces in your edit' }}</span><button type="button" @click="activePage = 'wardrobe'">+</button></div>
              </div>
              <div class="aside-note">
                <span class="note-spark">✳</span>
                <span class="eyebrow">A NOTE FROM YOUR STYLIST</span>
                <p>The best outfit isn’t always a new one. Sometimes it’s the pieces you already love, together in a new way.</p>
              </div>
              <div class="privacy-card"><span>⌑</span><p>Your photos stay in your private wardrobe. Never shared with other shoppers.</p></div>
            </aside>
          </section>

          <section v-if="result" class="result-card">
            <div class="result-heading">
              <div><span class="eyebrow">YOUR PERSONAL OUTFIT CHECK</span><h2>A little styling <em>inspiration.</em></h2></div>
              <div class="score-badge"><strong>{{ result.score }}</strong><span>/100<br />MATCH</span></div>
            </div>
            <div class="score-breakdown">
              <div v-for="factor in scoreFactorsFor(result.score_breakdown)" :key="factor.key" class="score-factor">
                <span>{{ factor.label }} <small>{{ factor.weight }}%</small></span>
                <strong>{{ result.score_breakdown[factor.key] }}<small>/100</small></strong>
                <div class="factor-track"><span :style="{ width: `${result.score_breakdown[factor.key]}%` }"></span></div>
              </div>
            </div>
            <div class="result-visual">
              <div v-for="(item, index) in result.shopping_items" :key="`${item.image_url}-${index}`" class="result-piece">
                <img :src="item.image_url" :alt="`Shopping ${item.target_item.toLowerCase()} item ${index + 1}`" />
                <span>NEW {{ item.target_item.toUpperCase() }}</span>
              </div>
              <span class="pairing-symbol">+</span>
              <div v-for="(pairing, index) in result.pairings" :key="`${pairing}-${index}`" class="result-pairing">
                <img v-if="pairingItem(pairing)" :src="pairingItem(pairing).image_url" :alt="pairingItem(pairing).name" />
                <span v-else class="pairing-placeholder">✳</span>
                <div class="pairing-copy"><span>WARDROBE PAIRING</span><strong>{{ pairingItem(pairing)?.name || pairing }}</strong><small>{{ pairingItem(pairing)?.color || 'A piece from your edit' }}</small></div>
              </div>
              <div v-if="!result.pairings.length" class="pairing-copy"><span>WARDROBE PAIRING</span><strong>Your stylist will show ideas here.</strong></div>
            </div>
            <section class="mannequin-preview" aria-label="Illustrative outfit preview">
              <div class="mannequin-heading">
                <div><span class="eyebrow">A LITTLE OUTFIT IMAGINATION</span><h3>Styled on a <em>mannequin.</em></h3></div>
                <span class="preview-disclaimer">VISUAL MOCKUP · NOT A TRUE TRY-ON</span>
              </div>
              <p class="mannequin-drag-hint">Drag any piece to reposition it. Scroll over a piece to resize it. Then save your arrangement with the look.</p>
              <div class="mannequin-layout">
                <div class="mannequin-stage">
                  <svg class="fashion-mannequin" viewBox="0 0 260 400" role="img" :aria-label="`Stylized mannequin preview featuring the selected ${result.target_item.toLowerCase()}`">
                    <defs>
                      <linearGradient id="skin-shade" x1="0" x2="1" y1="0" y2="1">
                        <stop offset="0" stop-color="#f0d7bd" />
                        <stop offset=".55" stop-color="#c59d7e" />
                        <stop offset="1" stop-color="#9f775e" />
                      </linearGradient>
                      <linearGradient id="cloth-shade" x1="0" x2="1" y1="0" y2="1">
                        <stop offset="0" stop-color="#a8ad94" />
                        <stop offset=".55" stop-color="#717b66" />
                        <stop offset="1" stop-color="#515b49" />
                      </linearGradient>
                      <linearGradient id="trouser-shade" x1="0" x2="1">
                        <stop offset="0" stop-color="#e4d8c6" />
                        <stop offset=".5" stop-color="#c8b99f" />
                        <stop offset="1" stop-color="#ac9e88" />
                      </linearGradient>
                      <clipPath id="clip-top"><path d="M101 105 Q112 94 130 94 Q148 94 159 105 L181 119 L169 157 L158 151 L163 205 L97 205 L102 151 L91 157 L79 119Z" /></clipPath>
                      <clipPath id="clip-bottoms"><path d="M98 199 L162 199 L158 322 L139 322 L130 248 L121 322 L102 322Z" /></clipPath>
                      <clipPath id="clip-dress"><path d="M101 105 Q113 94 130 94 Q147 94 159 105 L181 119 L169 157 L159 150 L176 305 L84 305 L101 150 L91 157 L79 119Z" /></clipPath>
                      <clipPath id="clip-hijab"><path d="M101 60 Q94 19 130 18 Q166 19 159 60 L174 125 L154 143 L145 83 Q130 99 115 83 L106 143 L86 125Z" /></clipPath>
                      <clipPath id="clip-hat"><path d="M95 46 Q98 15 130 15 Q162 15 165 46 L177 53 L83 53Z" /></clipPath>
                      <clipPath id="clip-bag"><path d="M43 160 Q43 145 59 145 L85 145 Q100 145 100 160 L96 222 L47 222Z" /></clipPath>
                      <clipPath id="clip-bracelet"><path d="M74 164 L92 164 L92 178 L74 178Z M168 164 L186 164 L186 178 L168 178Z" /></clipPath>
                      <clipPath id="clip-shoes"><path d="M101 315 L123 315 L122 337 Q112 346 91 339 Q89 333 101 315Z M137 315 L159 315 L169 339 Q155 346 139 337Z" /></clipPath>
                    </defs>
                    <ellipse cx="130" cy="370" rx="76" ry="12" fill="#d9d4c8" />
                    <path d="M111 291 L127 291 L124 329 L121 357 L101 357 L104 329Z M134 291 L150 291 L157 329 L161 357 L141 357 L136 329Z" fill="url(#skin-shade)" />
                    <path d="M99 349 Q111 350 123 347 L121 359 Q110 366 92 359Z M139 347 Q151 350 163 349 L170 359 Q153 366 141 359Z" fill="#574c45" />
                    <path d="M112 83 L148 83 L148 106 L112 106Z" fill="url(#skin-shade)" />
                    <path d="M102 102 Q84 111 79 142 L67 184 Q65 194 74 197 Q82 198 87 188 L105 151 L115 139Z M158 102 Q176 111 181 142 L193 184 Q195 194 186 197 Q178 198 173 188 L155 151 L145 139Z" fill="url(#skin-shade)" />
                    <path d="M101 105 Q112 94 130 94 Q148 94 159 105 L181 119 L169 157 L158 151 L163 205 L97 205 L102 151 L91 157 L79 119Z" fill="url(#cloth-shade)" />
                    <path d="M98 199 L162 199 L158 322 L139 322 L130 248 L121 322 L102 322Z" fill="url(#trouser-shade)" />
                    <ellipse cx="130" cy="54" rx="25" ry="31" fill="url(#skin-shade)" />
                    <path d="M105 51 Q103 20 130 18 Q159 20 155 53 Q149 39 137 35 Q124 46 106 45Z" fill="#51483f" />
                    <path d="M100 58 Q95 21 130 17 Q165 21 160 58 L173 123 L153 142 L145 82 Q130 99 115 82 L107 142 L87 123Z" fill="none" stroke="#95866f" stroke-opacity=".45" stroke-width="1" />
                    <path d="M95 46 Q98 15 130 15 Q162 15 165 46 L177 53 L83 53Z" fill="none" stroke="#95866f" stroke-opacity=".45" stroke-width="1" />
                    <path d="M43 160 Q43 145 59 145 L85 145 Q100 145 100 160 L96 222 L47 222Z" fill="none" stroke="#95866f" stroke-opacity=".45" stroke-width="1" />
                    <path d="M74 164 L92 164 L92 178 L74 178Z M168 164 L186 164 L186 178 L168 178Z" fill="none" stroke="#95866f" stroke-opacity=".45" stroke-width="1" />
                    <path d="M101 315 L123 315 L122 337 Q112 346 91 339 Q89 333 101 315Z M137 315 L159 315 L169 339 Q155 346 139 337Z" fill="none" stroke="#95866f" stroke-opacity=".45" stroke-width="1" />
                    <g
                      v-for="overlay in mannequinOverlays"
                      :key="overlay.key"
                      class="mannequin-piece"
                      :class="{ 'piece-dragging': overlay.isDragging, 'piece-selected': overlay.key === selectedOverlayKey }"
                      :transform="overlay.transform"
                      @pointerdown="beginOverlayDrag($event, overlay)"
                      @pointermove="moveOverlayDrag($event, overlay)"
                      @pointerup="endOverlayDrag"
                      @pointercancel="endOverlayDrag"
                      @click="selectOverlay(overlay)"
                      @wheel="resizeOverlay($event, overlay)"
                    >
                      <image
                        :href="overlay.href"
                        :x="overlay.regionBox.x"
                        :y="overlay.regionBox.y"
                        :width="overlay.regionBox.width"
                        :height="overlay.regionBox.height"
                        :preserveAspectRatio="`${overlay.regionBox.anchor} meet`"
                        @error="onCutoutError"
                      />
                    </g>
                  </svg>
                  <span class="mannequin-ground-label">STYLED AROUND YOUR {{ result.target_item.toUpperCase() }}</span>
                  <div v-if="selectedOverlay" class="piece-size-toolbar" role="group" :aria-label="`Adjust size of the selected piece`">
                    <button type="button" class="size-step" :aria-label="`Shrink selected piece`" @click="adjustScale(selectedOverlay, 0.9)">−</button>
                    <input
                      class="size-slider"
                      type="range"
                      min="0.3"
                      max="3"
                      step="0.01"
                      :value="selectedScale"
                      :aria-label="`Size of the selected piece`"
                      @input="setScale(selectedOverlay, Number($event.target.value))"
                    />
                    <button type="button" class="size-step" :aria-label="`Enlarge selected piece`" @click="adjustScale(selectedOverlay, 1.1)">＋</button>
                    <span class="size-readout">{{ Math.round(selectedScale * 100) }}%</span>
                  </div>
                  <p v-else class="size-toolbar-hint">Tap a piece on the mannequin to adjust its size.</p>
                </div>
                <div class="mannequin-pairings">
                  <span class="eyebrow">ALL PIECES IN THIS LOOK</span>
                  <div v-for="(item, index) in result.shopping_items" :key="`shopping-list-${index}`" class="mannequin-pairing">
                    <img :src="item.image_url" :alt="`Shopping ${item.target_item.toLowerCase()}`" />
                    <div><strong>Shopping {{ item.target_item.toLowerCase() }}</strong><span>New piece · being considered</span></div>
                    <span class="pairing-check">＋</span>
                  </div>
                  <div v-for="item in result.wardrobe_items" :key="item.id" class="mannequin-pairing">
                    <img :src="item.image_url" :alt="item.name" />
                    <div><strong>{{ item.name }}</strong><span>{{ item.category }} · {{ item.color }}</span></div>
                    <span class="pairing-check">✓</span>
                  </div>
                  <p v-if="!result.wardrobe_items.length && !result.shopping_items.length" class="mannequin-empty">The stylist didn’t find a specific wardrobe piece to add to this concept.</p>
                </div>
              </div>
              <p v-if="cutoutError" class="mannequin-cutout-error" role="status">{{ cutoutError }}</p>
              <p class="mannequin-cutout-note">Background removal runs locally. Use the shopping-photo crop tool and close-up wardrobe photos for best placement; a person wearing a garment may remain in the cutout.</p>
              <div class="mannequin-layout-actions">
                <button type="button" class="button button-outline" :disabled="savingLayout" @click="saveLayout">{{ result.mannequin_layout && Object.keys(result.mannequin_layout).length ? 'Update saved layout' : 'Save this layout' }}</button>
                <button type="button" class="button button-outline" @click="resetLayout">Reset placement</button>
              </div>
            </section>
            <p class="result-explanation">{{ result.explanation }}</p>
            <div class="result-details">
              <div v-if="result.clashes.length"><span class="eyebrow">THINGS TO CONSIDER</span><p v-for="(item, index) in result.clashes" :key="index">{{ item }}</p></div>
              <div v-if="result.missing_pieces.length"><span class="eyebrow">A PIECE THAT COULD COMPLETE IT</span><p v-for="(item, index) in result.missing_pieces" :key="index">{{ item }}</p></div>
            </div>
            <div class="result-actions">
              <button type="button" class="button button-outline" :class="{ 'action-active': result.is_liked }" @click="toggleResult('is_liked')">{{ result.is_liked ? '♥ Liked' : '♡ Like this look' }}</button>
              <button type="button" class="button button-outline" :class="{ 'action-active': result.is_saved }" @click="toggleResult('is_saved')">{{ result.is_saved ? '✓ Saved' : 'Save for later' }}</button>
            </div>
          </section>
        </template>

        <template v-else-if="activePage === 'wardrobe'">
          <div class="page-heading">
            <span class="eyebrow">THE PIECES THAT MAKE YOU, YOU</span>
            <h1>Your wardrobe, <em>your edit.</em></h1>
            <p>Keep the things you love in one place. The more you add, the more personal your pairings become.</p>
          </div>
          <section class="wardrobe-workspace">
            <form class="add-item-card" @submit.prevent="addItem">
              <span class="eyebrow">ADD A NEW FAVOURITE</span>
              <h2>Bring a piece <em>into your edit.</em></h2>
              <label class="item-upload">
                <input class="sr-only" type="file" accept="image/png,image/jpeg,image/webp" @change="setItemPhoto" />
                <img v-if="itemPreview" :src="itemPreview" alt="Wardrobe item preview" />
                <span v-else class="item-upload-empty"><span>＋</span> Add a photo</span>
              </label>
              <label class="input-group"><span>WHAT DO YOU CALL IT?</span><input v-model="itemName" maxlength="80" placeholder="e.g. My favourite blue kurung" required /></label>
              <div class="field-pair">
                <label class="input-group"><span>CATEGORY</span><select v-model="itemCategory"><option>Clothing</option><option>Hijab</option><option>Shoes</option><option>Bag</option><option>Hat</option><option>Bracelet</option></select></label>
                <label class="input-group"><span>MAIN COLOUR</span><input v-model="itemColor" maxlength="50" placeholder="e.g. Dusty rose" required /></label>
              </div>
              <div class="field-pair">
                <label class="input-group"><span>PATTERN</span><input v-model="itemPattern" maxlength="50" placeholder="e.g. Floral, plain" /></label>
                <label class="input-group"><span>FORMALITY</span><select v-model="itemFormality"><option>Casual</option><option>Smart casual</option><option>Formal</option></select></label>
              </div>
              <label class="input-group"><span>WHEN DO YOU WEAR IT?</span><select v-model="itemOccasion"><option>Casual errands</option><option>Kenduri</option><option>Office</option><option>Raya</option></select></label>
              <button class="button button-dark button-wide" type="submit" :disabled="savingItem">{{ savingItem ? 'Adding your piece…' : 'Add to my wardrobe ↗' }}</button>
            </form>

            <div class="wardrobe-gallery">
              <div class="gallery-heading"><div><span class="eyebrow">YOUR COLLECTION</span><h2>{{ wardrobe.length }} <em>{{ wardrobe.length === 1 ? 'piece' : 'pieces' }}</em></h2></div><span class="gallery-tip">A few favourites go a long way.</span></div>
              <div v-if="loading" class="empty-state">Loading your wardrobe…</div>
              <div v-else-if="wardrobe.length" class="item-grid">
                <article v-for="item in wardrobe" :key="item.id" class="item-card">
                  <div class="item-image-wrap"><img :src="item.image_url" :alt="item.name" /><button class="remove-item" type="button" :aria-label="`Remove ${item.name}`" @click="removeItem(item)">×</button></div>
                  <div class="item-meta"><div><span>{{ item.category }} · {{ item.formality }}</span><h3>{{ item.name }}</h3><p>{{ item.color }}<template v-if="item.pattern"> · {{ item.pattern }}</template></p></div><span class="item-dots">···</span></div>
                  <span class="occasion-tag">{{ item.occasion }}</span>
                </article>
              </div>
              <div v-else class="empty-state wardrobe-empty"><span>▧</span><h3>Your next favourite is waiting.</h3><p>Start with a piece you reach for all the time — a hijab, a kurung, or the shoes that go with everything.</p></div>
            </div>
          </section>
        </template>

        <template v-else>
          <div class="page-heading">
            <span class="eyebrow">THE LOOKS YOU’RE KEEPING</span>
            <h1>Your saved <em>little ideas.</em></h1>
            <p>Outfit thoughts worth coming back to.</p>
          </div>
          <div v-if="loading" class="empty-state">Gathering your saved looks…</div>
          <div v-else-if="savedLooks.length" class="saved-grid">
            <article v-for="look in savedLooks" :key="look.id" class="saved-card">
              <div class="saved-visual">
                <div v-for="(item, index) in look.shopping_items" :key="`${item.image_url}-${index}`" class="saved-photo">
                  <img :src="item.image_url" :alt="`Shopping ${item.target_item.toLowerCase()} item ${index + 1}`" />
                  <span>SHOPPING {{ item.target_item.toUpperCase() }}</span>
                </div>
                <div v-for="item in look.wardrobe_items" :key="item.id" class="saved-photo">
                  <img :src="item.image_url" :alt="item.name" />
                  <span>{{ item.name }}</span>
                </div>
                <div v-if="!look.wardrobe_items.length" class="saved-no-pairing">
                  <span>OWNED PIECE</span>
                  <p>No wardrobe pairing was saved for this look.</p>
                </div>
              </div>
              <div class="saved-card-body">
                <div class="saved-score-row"><div class="saved-score">{{ look.score }}<span> / 100 MATCH</span></div><span class="eyebrow">OUTFIT CHECK</span></div>
                <p>{{ look.explanation }}</p>
                <div v-if="look.score_breakdown && look.score_breakdown.color_harmony !== undefined" class="saved-score-breakdown">
                  <div v-for="factor in scoreFactorsFor(look.score_breakdown)" :key="factor.key"><span>{{ factor.label }}</span><strong>{{ look.score_breakdown[factor.key] }}/100</strong></div>
                </div>
                <div v-if="look.pairings.length" class="saved-pairing"><span>STYLIST’S PAIRING NOTES</span><p v-for="(pairing, index) in look.pairings" :key="index">{{ pairing }}</p></div>
                <div class="saved-actions">
                  <button type="button" @click="toggleSavedLook(look, 'is_liked')">{{ look.is_liked ? '♥ Liked' : '♡ Like' }}</button>
                  <button type="button" @click="toggleSavedLook(look, 'is_saved')">{{ look.is_saved ? '✓ Saved' : 'Save' }}</button>
                </div>
              </div>
            </article>
          </div>
          <div v-else class="empty-state wardrobe-empty"><span>♡</span><h3>Keep a look you love.</h3><p>Like or save an outfit match and it’ll be waiting here when you need a little inspiration.</p><button class="button button-dark" @click="activePage = 'match'">Check an outfit ↗</button></div>
        </template>

        <footer class="page-footer"><span>MUM’S STYLIST · A LITTLE LESS GUESSWORK, A LITTLE MORE YOU.</span><span>MADE WITH CARE <i>✳</i></span></footer>
      </div>
    </section>
  </div>
</template>
