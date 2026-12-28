import { spawn } from 'node:child_process'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { resolve, join } from 'node:path'
import assert from 'node:assert/strict'

const EDGE = process.env.EZCARE_EDGE ?? join(process.env['ProgramFiles(x86)'] ?? process.env.ProgramFiles ?? '',
  'Microsoft', 'Edge', 'Application', 'msedge.exe')
const base = 'http://127.0.0.1:5180'
await mkdir('data/browser-checks', { recursive: true })
const home = await mkdtemp(resolve('data/browser-checks/run-'))
const profile = join(home, 'profile')
const credentials = JSON.parse(await readFile('data/demo-credentials.json', 'utf8'))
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
    await evaluate(`Array.from(document.querySelectorAll('button')).find(button => button.textContent.trim() === ${JSON.stringify(label)}).click()`)
  }
  async function signIn(email, heading) {
    await navigate('login', 'Sign in')
    await until(() => evaluate("Boolean(document.querySelector('input[name=email]'))"), 'login form')
    await formValue('input[name=email]', email)
    await formValue('input[name=password]', credentials[email])
    await submit('Sign in')
    await waitText(heading)
  }
  async function screen(name) {
    const screenshot = await cdp('Page.captureScreenshot', { format: 'png' })
    await writeFile(join(home, name + '.png'), Buffer.from(screenshot.data, 'base64'))
  }

  await waitText('Health information, with sources.')
  await screen('landing')
  await signIn('patient2@ezcare.test', 'Aarav Demo')
  await waitText('Fictional medication record')
  await screen('patient')
  if (process.env.EZCARE_WORKSPACE_SMOKE === '1') {
    await navigate('tracking', 'Log a measurement')
    await formValue('input[name=value]', '70.25')
    await formValue('input[name=unit]', 'kg')
    await formValue('input[name=observed]', '2026-01-12T08:30')
    await submit('Save measurement')
    await waitText('70.25 kg')
    await navigate('medications', 'Existing medications')
    await waitText('Fictional medication record')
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
  const fixture = process.env.EZCARE_SMOKE_OCR
  if (fixture) {
    await navigate('reports', 'Upload report')
    const { root } = await cdp('DOM.getDocument')
    const { nodeId } = await cdp('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[type=file]' })
    await cdp('DOM.setFileInputFiles', { nodeId, files: [resolve(fixture)] })
    await submit('Extract text')
    await waitText('tesseract ocr')
    await evaluate("document.querySelector('input[type=checkbox]').click()")
    await submit('Save reviewed report')
    await waitText('Reviewed transcription saved.')
    await screen('report')
  }
  await submit('Sign out')
  await waitText('Health information, with sources.')
  await signIn('doctor2@ezcare.test', 'Dr. Meera Demo')
  await waitText('Aarav Demo')
  await screen('doctor')
  if (process.env.EZCARE_WORKSPACE_SMOKE === '1') {
    await navigate('patients', 'Assigned patients')
    await waitText('Fictional medication record')
    await navigate('clinical-drafts', 'Clinical draft review')
    await until(() => evaluate("Array.from(document.querySelectorAll('button')).some(button => button.textContent === 'Draft a chart summary')"), 'summary action')
    await submit('Draft a chart summary')
    await waitText('A private chart summary draft is ready for review.')
    await waitText('local chart')
    await navigate('professional', 'Medical registration number')
    await waitText('Fictional demo account')
    await screen('professional')
  }
  await navigate('discovery', 'Search directory')
  await evaluate("document.querySelector('input[name=live]').click()")
  await submit('Search directory')
  await waitText('Cached India OpenStreetMap directory')
  await screen('discovery')
  await cdp('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true })
  await navigate('home', 'Health information, with sources.')
  assert(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
  await screen('mobile')
  console.log('Edge verified landing, both demo logins, source links, cached discovery and mobile width.'
    + (fixture ? ' Browser upload and Tesseract review passed.' : '')
    + (process.env.EZCARE_WORKSPACE_SMOKE === '1' ? ' Tracking, shared chart, drafts and professional profile passed.' : ''))
  console.log('Local screenshots:', home)
} finally {
  ws?.close()
  browser.kill()
  if (resolve(profile) === join(resolve(home), 'profile')) {
    await rm(profile, { recursive: true, force: true, maxRetries: 6, retryDelay: 300 })
  }
}
