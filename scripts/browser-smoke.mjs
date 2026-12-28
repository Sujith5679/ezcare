import { spawn } from 'node:child_process'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { resolve, join } from 'node:path'
import assert from 'node:assert/strict'

const EDGE = process.env.EZCARE_EDGE ?? join(process.env['ProgramFiles(x86)'] ?? process.env.ProgramFiles ?? '',
  'Microsoft', 'Edge', 'Application', 'msedge.exe')
const base = `http://127.0.0.1:${process.env.EZCARE_UI_PORT ?? 5180}`
await mkdir('data/browser-checks', { recursive: true })
const home = await mkdtemp(resolve('data/browser-checks/run-'))
const profile = join(home, 'profile')
const credentials = JSON.parse(await readFile('data/demo-credentials.json', 'utf8'))
const localAccounts = process.env.EZCARE_SMOKE_ACCOUNTS ? JSON.parse(process.env.EZCARE_SMOKE_ACCOUNTS) : undefined
const patient = localAccounts ? ['patient@ezcare.test', 'Leena Menon', 'Saline nasal spray'] : ['patient2@ezcare.test', 'Aarav Demo', 'Fictional medication record']
const doctor = localAccounts ? ['doctor@ezcare.test', 'Dr. Nikhil Rao'] : ['doctor2@ezcare.test', 'Dr. Meera Demo']
const browser = spawn(EDGE, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--disable-extensions', '--disable-background-networking',
  '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--window-size=1365,920', base,
], { windowsHide: true, stdio: 'ignore' })

const pause = (ms) => new Promise(resolve => setTimeout(resolve, ms))
async function until(callback, name) {
  for (let i = 0; i < 480; i++) {
    try {
      const result = await callback()
      if (result) return result
    } catch { /* Wait for CDP or DOM readiness. */ }
    await pause(125)
  }
  throw new Error(`Timed out waiting for ${name}`)
}

let ws
try {
  const port = await until(async () => (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split(/\r?\n/)[0], 'Edge DevTools')
  const target = await until(async () => {
    const pages = await fetch(`http://127.0.0.1:${port}/json/list`).then(response => response.json())
    return pages.find(page => page.type === 'page' && page.url.startsWith(base))
  }, 'EzCare tab')
  ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true })
    ws.addEventListener('error', reject, { once: true })
  })
  let id = 0
  const callbacks = new Map()
  ws.addEventListener('message', event => {
    const response = JSON.parse(event.data)
    const callback = callbacks.get(response.id)
    if (callback) { callback(response); callbacks.delete(response.id) }
  })
  function cdp(method, params = {}) {
    return new Promise((resolve, reject) => {
      id += 1
      callbacks.set(id, res => res.error ? reject(new Error(res.error.message)) : resolve(res.result))
      ws.send(JSON.stringify({ id, method, params }))
    })
  }
  async function evaluate(expression) {
    const res = await cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
    if (res.exceptionDetails) throw new Error('Browser JavaScript check failed.')
    return res.result.value
  }
  async function waitText(text) {
    try {
      await until(() => evaluate(`document.body.innerText.includes(${JSON.stringify(text)})`), text)
    } catch (error) {
      const feedback = await evaluate("Array.from(document.querySelectorAll('[role=alert]')).map(item => item.innerText).join(' ')")
      throw new Error(`${error.message}${feedback ? ' · ' + feedback : ''}`)
    }
  }
  async function navigate(route, pageText) {
    await evaluate(`location.hash = ${JSON.stringify(route)}`)
    await waitText(pageText)
  }
  async function formValue(selector, value) {
    await evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(selector)});
      const prototype = Object.getPrototypeOf(element);
      Object.getOwnPropertyDescriptor(prototype, 'value').set.call(element, ${JSON.stringify(value)});
      element.dispatchEvent(new Event('input', { bubbles: true }));
      element.dispatchEvent(new Event('change', { bubbles: true }));
    })()`)
  }
  async function submit(label) {
    await until(() => evaluate(`(() => {
      const button = Array.from(document.querySelectorAll('button')).find(item => item.textContent.trim() === ${JSON.stringify(label)})
      if (!button || button.disabled) return false
      button.click()
      return true
    })()`), label + ' to be enabled')
  }
  async function signIn(email, heading) {
    await navigate('login', 'Sign in')
    await until(() => evaluate("Boolean(document.querySelector('input[name=email]'))"), 'login form')
    await formValue('input[name=email]', email)
    await formValue('input[name=password]', (localAccounts || credentials)[email])
    await submit('Sign in')
    await waitText(heading)
  }
  async function screen(name) {
    assert(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), name + ' horizontal overflow')
    assert(await evaluate("Boolean(document.querySelector('main h1'))"), name + ' has a page heading')
    const screenshot = await cdp('Page.captureScreenshot', { format: 'png' })
    await writeFile(join(home, name + '.png'), Buffer.from(screenshot.data, 'base64'))
  }

  async function walk(role, pages) {
    for (const [route, heading] of pages) {
      await navigate(route, heading)
      await until(() => evaluate(`document.querySelector('main h1')?.textContent.includes(${JSON.stringify(heading)})`), heading)
      await until(() => evaluate("!Array.from(document.querySelectorAll('main [role=status]')).some(node => node.textContent.startsWith('Loading '))"), `${heading} content`)
      await screen(role + '-' + route)
    }
  }

  const desktop = { width: 1365, height: 920, deviceScaleFactor: 1, mobile: false }
  const mobile = { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }
  const guestPages = [['home', 'Health information'], ['assistant', 'Health assistant'], ['reports', 'Medical records'],
    ['tracking', 'Health tracking'], ['discovery', 'Find care'], ['login', 'Sign in'], ['register', 'Create an account']]
  const patientPages = [['dashboard', patient[1]], ['assistant', 'Health assistant'], ['reports', 'Medical records'],
    ['health-profile', 'Health profile'], ['tracking', 'Health tracking'], ['symptoms', 'Symptom intake'], ['medications', 'Medications'],
    ['appointments', 'Appointments'], ['my-doctors', 'My doctors'], ['care-plans', 'Care plans'], ['family', 'Family members'],
    ['notifications', 'Notifications'], ['settings', 'Settings'], ['discovery', 'Find care']]
  const doctorPages = [['dashboard', doctor[1]], ['assistant', 'Health assistant'], ['patients', 'Assigned patients'],
    ['consultations', 'Consultations'], ['appointments', 'Appointments'], ['availability', 'Availability'],
    ['clinical-drafts', 'Clinical drafts'], ['care-plans', 'Care plans'], ['notifications', 'Notifications'],
    ['professional', 'Professional profile'], ['settings', 'Settings']]
  async function signOut() {
    await evaluate("document.querySelector('.account-menu summary').click()")
    await submit('Sign out')
    await waitText('Health information, with sources.')
  }
  async function logMeasurement(value) {
    await navigate('tracking', 'Log a measurement')
    await formValue('input[name=value]', value)
    await formValue('input[name=unit]', 'kg')
    await formValue('input[name=observed]', '2026-01-12T08:30')
    await submit('Save measurement')
    await waitText(value + ' kg')
  }
  const fixture = process.env.EZCARE_SMOKE_OCR
  async function reviewReport(temporary) {
    await navigate('reports', 'Upload report')
    const { root } = await cdp('DOM.getDocument')
    const { nodeId } = await cdp('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[type=file]' })
    await cdp('DOM.setFileInputFiles', { nodeId, files: [resolve(fixture)] })
    await submit('Extract text')
    await until(() => evaluate("Array.from(document.querySelectorAll('main details')).some(item => /(?:tesseract|paddle) ocr/.test(item.innerText))"), 'OCR provenance')
    await evaluate("document.querySelector('main input[type=checkbox]').click()")
    await submit(temporary ? 'Save temporary corrections' : 'Save reviewed report')
    await waitText(temporary ? 'Corrections saved for this guest session.' : 'Reviewed transcription saved.')
    await screen(temporary ? 'temporary-report' : 'report')
  }

  await waitText('Health information, with sources.')
  await screen('landing')
  await logMeasurement('71.15')
  await navigate('assistant?topic=medication', 'Health assistant')
  assert(await evaluate("document.querySelector('.composer select').value === 'medication'"))
  await formValue('textarea[aria-label=Message]', 'acetaminophen')
  await submit('Send')
  await waitText('Review the matching terminology below.')
  if (fixture) await reviewReport(true)
  await walk('guest-desktop', guestPages)
  await cdp('Emulation.setDeviceMetricsOverride', mobile)
  await walk('guest-mobile', guestPages)
  await cdp('Emulation.setDeviceMetricsOverride', desktop)
  await signIn(patient[0], patient[1])
  await waitText('Upcoming appointments')
  await screen('patient')
  if (process.env.EZCARE_WORKSPACE_SMOKE === '1') {
    await logMeasurement('70.25')
    assert(!await evaluate("document.querySelector('main').innerText.includes('71.15 kg')"))
    await navigate('medications', 'Existing medications')
    await waitText(patient[2])
    await screen('workspace')
  }
  await navigate('assistant', 'What would you like to know?')
  await submit('Find local evidence')
  await submit('Send')
  await until(() => evaluate("Boolean(document.querySelector('.cited details'))"), 'cited response')
  await evaluate("document.querySelector('.cited details').open = true")
  await waitText('Original source')
  assert(await evaluate("document.querySelector('.cited a').href.startsWith('https://')"))
  await screen('assistant')
  if (fixture) await reviewReport(false)
  await walk('patient-desktop', patientPages)
  await cdp('Emulation.setDeviceMetricsOverride', mobile)
  await evaluate("document.querySelector('#workspace-toggle').click()")
  assert.equal(await evaluate("document.querySelector('#workspace-toggle').getAttribute('aria-expanded')"), 'true')
  await evaluate("document.querySelector('#workspace-sidebar a[href=\"#dashboard\"]').click()")
  await walk('patient-mobile', patientPages)
  await cdp('Emulation.setDeviceMetricsOverride', desktop)
  await signOut()
  await signIn(doctor[0], doctor[1])
  await waitText(patient[1])
  await screen('doctor')
  if (process.env.EZCARE_WORKSPACE_SMOKE === '1') {
    await navigate('patients', 'Assigned patients')
    await waitText(patient[2])
    await navigate('clinical-drafts', 'Clinical draft review')
    await until(() => evaluate("Array.from(document.querySelectorAll('button')).some(button => button.textContent === 'Draft a chart summary')"), 'summary action')
    await submit('Draft a chart summary')
    await waitText('A private chart summary draft is ready for review.')
    await waitText('local chart')
    await navigate('professional', 'Medical registration number')
    await waitText('Sample practitioner')
    await screen('professional')
  }
  await navigate('discovery', 'Search directory')
  await evaluate("document.querySelector('input[name=live]').click()")
  await submit('Search directory')
  await waitText('Cached India OpenStreetMap directory')
  await screen('discovery')
  if (process.env.EZCARE_WORKSPACE_SMOKE === '1') {
    await navigate('clinical-drafts', 'Clinical draft review')
    await until(() => evaluate("Boolean(document.querySelector('select[name=state]'))"), 'draft review form')
    await formValue('select[name=state]', 'approved')
    await evaluate("window.confirm = () => true")
    await submit('Confirm decision')
    await waitText('Review decision recorded.')
    await navigate('availability', 'Publish availability')
    const localTime = offsetMinutes => {
      const day = new Date(Date.now() + (48 * 60 + offsetMinutes) * 60_000)
      return new Date(day.getTime() - day.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
    }
    await formValue('input[name=starts]', localTime(0))
    await formValue('input[name=ends]', localTime(30))
    await submit('Add availability')
    await waitText('Availability published.')
    await signOut()
    await signIn(patient[0], patient[1])
    await navigate('appointments', 'Book an EzCare appointment')
    await until(() => evaluate("document.querySelector('select[name=slot]')?.options.length"), 'published slot')
    await submit('Book appointment')
    await waitText('Appointment booked in EzCare.')
    await navigate('care-plans', 'Reviewed care plans and follow-ups')
    await waitText('Acknowledge reviewed item')
    await submit('Acknowledge reviewed item')
    await waitText('Acknowledgement recorded.')
    await signOut()
    await signIn(doctor[0], doctor[1])
    await navigate('appointments', 'Appointments')
    await waitText('booked · in person')
  }
  await walk('doctor-desktop', doctorPages)
  await cdp('Emulation.setDeviceMetricsOverride', mobile)
  await walk('doctor-mobile', doctorPages)
  await signOut()
  console.log('Edge verified guest tracking and medication lookup, both local logins, source links, cached discovery and 32 primary role pages at two widths.'
    + (fixture ? ' Browser upload and OCR review passed.' : '')
    + (process.env.EZCARE_WORKSPACE_SMOKE === '1' ? ' Tracking, shared chart, draft review, acknowledgement and booking passed.' : ''))
  console.log('Local screenshots:', home)
} finally {
  ws?.close()
  browser.kill()
  if (resolve(profile) === join(resolve(home), 'profile')) {
    await rm(profile, { recursive: true, force: true, maxRetries: 6, retryDelay: 300 })
  }
}
