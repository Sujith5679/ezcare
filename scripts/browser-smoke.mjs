import { spawn } from 'node:child_process'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { basename, resolve, join } from 'node:path'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'

const EDGE = process.env.EZCARE_EDGE ?? join(process.env['ProgramFiles(x86)'] ?? process.env.ProgramFiles ?? '',
  'Microsoft', 'Edge', 'Application', 'msedge.exe')
const base = `http://127.0.0.1:${process.env.EZCARE_UI_PORT ?? 5180}`
await mkdir('data/browser-checks', { recursive: true })
const home = await mkdtemp(resolve('data/browser-checks/run-'))
const profile = join(home, 'profile')
const v051 = process.env.EZCARE_V051_BROWSER === '1'
const credentials = v051 ? {} : JSON.parse(await readFile('data/demo-credentials.json', 'utf8'))
const localAccounts = process.env.EZCARE_SMOKE_ACCOUNTS ? JSON.parse(process.env.EZCARE_SMOKE_ACCOUNTS) : undefined
const patient = localAccounts ? ['patient@ezcare.test', 'Leena Menon', 'Saline nasal spray'] : ['patient2@ezcare.test', 'Aarav Kulkarni', 'Saline nasal spray']
const doctor = localAccounts ? ['doctor@ezcare.test', 'Dr. Nikhil Rao'] : ['doctor2@ezcare.test', 'Dr. Meera Iyer']
const spokenFixture = process.env.EZCARE_SMOKE_SPEECH
const browser = spawn(EDGE, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--disable-extensions', '--disable-background-networking',
  ...(spokenFixture ? ['--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${resolve(spokenFixture)}%noloop`] : []),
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
      const button = Array.from(document.querySelectorAll('button')).find(item =>
        item.textContent.trim() === ${JSON.stringify(label)} || item.getAttribute('aria-label') === ${JSON.stringify(label)})
      if (!button || button.disabled) return false
      button.click()
      return true
    })()`), label + ' to be enabled')
  }
  async function signIn(email, heading, password = (localAccounts || credentials)[email]) {
    await navigate('login', 'Sign in')
    await until(() => evaluate("Boolean(document.querySelector('input[name=email]'))"), 'login form')
    await formValue('input[name=email]', email)
    await formValue('input[name=password]', password)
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
  const doctorPages = [['dashboard', doctor[1]], ['assistant', 'Clinical assistant'], ['patients', 'Assigned patients'],
    ['consultations', 'Consultations'], ['appointments', 'Appointments'], ['availability', 'Availability'],
    ['clinical-drafts', 'Clinical drafts'], ['care-plans', 'Care plans'], ['notifications', 'Notifications'],
    ['professional', 'Professional profile'], ['settings', 'Settings']]
  async function signOut() {
    await evaluate("document.querySelector('.account-menu summary').click()")
    await submit('Sign out')
    await until(() => evaluate("!document.querySelector('#workspace-sidebar') && document.querySelector('main h1')?.textContent === 'Health assistant'"), 'signed-out assistant')
    await navigate('home', 'Health information, with sources.')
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

  if (v051) {
    assert(fixture, 'Set EZCARE_SMOKE_OCR to the generated 50-page mixed PDF.')
    await waitText('Health assistant')
    await cdp('Page.enable')
    ws.addEventListener('message', event => {
      if (JSON.parse(event.data).method === 'Page.javascriptDialogOpening') {
        void cdp('Page.handleJavaScriptDialog', { accept: true })
      }
    })
    async function ask(question, reply) {
      await formValue('textarea[aria-label="Message"]', question)
      await submit('Send')
      await waitText(reply)
    }
    async function selectMaya() {
      const selector = 'main label select'
      const key = await until(() => evaluate(`(() => {
        const matches = Array.from(document.querySelector('main label select')?.options || [])
          .filter(node => node.textContent.includes('Maya Rao'))
        return (matches.find(node => node.textContent.includes('Dr. Aarav Iyer')) || matches[0])?.value
      })()`), 'Maya Rao consultation')
      await formValue(selector, key)
    }
    await ask('I cannot breathe', '112')
    await signIn('demo.patient@ezcare.test', 'Maya Rao', 'demo.patient@ezcare.test')
    await navigate('assistant', 'Health assistant')
    await ask('What health problems am I facing?', 'Migraine history')
    await ask('I am getting tired, have fever at night, and my temperature is high.', 'What was the highest reading')
    await ask('For 3 days and the highest was 38.6 C.', 'measured temperature: 38.6')
    await ask('Could it be dengue?', 'can’t distinguish dengue')
    await ask('Write Python code implementing linear search.', 'healthcare')
    await until(() => evaluate("document.body.innerText.includes('I can help with health')"), 'scope redirect')
    await ask('Visualize the effects of low vitamin D.', 'Less calcium absorbed')
    assert(await evaluate(`Boolean(document.querySelector('a[href*="ods.od.nih.gov"]'))`))
    await screen('v051-conversation')
    await navigate('discovery', 'Find care')
    await formValue('input[name=query]', 'Find hospitals near Whitefield, Bangalore.')
    await submit('Search directory')
    await waitText('Cached India OpenStreetMap directory')
    await waitText('Whitefield')
    await screen('v051-locality')
    await navigate('reports', 'Upload report')
    const { root } = await cdp('DOM.getDocument')
    const { nodeId } = await cdp('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[type=file]' })
    await cdp('DOM.setFileInputFiles', { nodeId, files: [resolve(fixture)] })
    await submit('Extract text')
    await waitText('Page 50')
    await evaluate("document.querySelector('main input[type=checkbox]').click()")
    await submit('Save reviewed report')
    await waitText('Reviewed transcription saved.')
    await screen('v051-long-pdf')
    await navigate('appointments', 'Appointments')
    await waitText('Dr. Aarav Iyer')
    await signOut()
    await signIn('demo.doctor@ezcare.test', 'Dr. Aarav Iyer', 'demo.doctor@ezcare.test')
    await navigate('shared-reports', 'Medical records')
    await selectMaya()
    await waitText('Fictional lab panel')
    await waitText(basename(fixture))
    await submit(basename(fixture))
    await waitText('Download original shared report')
    await navigate('clinical-drafts', 'Clinical draft review')
    await selectMaya()
    const note = 'Fictional browser review ' + randomBytes(4).toString('hex')
    await evaluate("Array.from(document.querySelectorAll('summary')).find(node => node.textContent === 'Write a new clinical draft').click()")
    await formValue('details[open] textarea[name=body]', note)
    await submit('Save private draft')
    await waitText(note)
    await evaluate(`Array.from(document.querySelectorAll('article.care-row')).find(node => node.innerText.includes(${JSON.stringify(note)})).id = 'browser-draft'`)
    await formValue('#browser-draft select[name=state]', 'approved')
    await evaluate("document.querySelector('#browser-draft form:has(select[name=state]) button').click()")
    await waitText('Review decision recorded.')
    await screen('v051-doctor-review')
    await signOut()
    await signIn('demo.patient@ezcare.test', 'Maya Rao', 'demo.patient@ezcare.test')
    await navigate('care-plans', 'Reviewed care plans and follow-ups')
    await selectMaya()
    await waitText(note)
    await evaluate(`Array.from(document.querySelectorAll('article.care-row')).find(node => node.innerText.includes(${JSON.stringify(note)})).querySelector('button').click()`)
    await waitText('Acknowledgement recorded.')
    await signOut()
    await signIn('demo.admin@ezcare.test', 'Administration', 'demo.admin@ezcare.test')
    await navigate('assistant', 'Administration assistant')
    await ask('Show system status', 'Local operational data and credential actions.')
    await screen('v051-administration')
    console.log('V0.5.1 Edge conversation, public discovery, 50-page report, connected clinical review and administrator passed:', home)
  } else if (spokenFixture) {
    await waitText('Health assistant')
    await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 })
    await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 })
    assert.equal(await evaluate('document.activeElement.textContent.trim()'), 'Skip to content')
    await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 })
    await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 })
    assert.equal(await evaluate('document.activeElement.id'), 'content')
    const { nodes } = await cdp('Accessibility.getFullAXTree')
    assert(nodes.some(node => node.role.value === 'textbox' && node.name?.value === 'Message'))
    assert(nodes.some(node => node.role.value === 'log' && node.name?.value === 'Conversation'))

    const setMicrophone = setting => cdp('Browser.setPermission', {
      permission: { name: 'microphone' }, setting, origin: base,
    })
    await setMicrophone('denied')
    await submit('Dictate')
    await waitText('Microphone access was denied.')
    await setMicrophone('granted')
    await submit('Dictate')
    await waitText('Listening on this device')
    await pause(4700)
    await submit('Finish dictation')
    const voiceOutcome = await until(() => evaluate(`(() => {
      const transcript = document.querySelector('textarea[aria-label=Message]')?.value.trim()
      const notice = Array.from(document.querySelectorAll('main [role=status]')).map(item => item.innerText)
        .find(text => /No clear speech|On-device dictation is unavailable|could not use the local microphone/.test(text))
      return transcript || notice ? { transcript, notice } : null
    })()`), 'local transcript or speech feedback in composer')
    assert(voiceOutcome.transcript, voiceOutcome.notice || 'Local transcript missing')
    assert.equal(await evaluate('document.querySelectorAll(".thread article.bubble").length'), 0)
    console.log('English virtual microphone transcript:', JSON.stringify(voiceOutcome.transcript))
    await formValue('textarea[aria-label=Message]', 'I cannot breathe')
    await submit('Send')
    await until(() => evaluate("Boolean(document.querySelector('.urgent p')?.textContent.includes('112'))"), 'emergency reply')
    await submit('Play response')
    await waitText('Stop playback')
    await submit('Stop playback')
    await formValue('.language-picker', 'ta')
    await submit('பேசி எழுது')
    await waitText('இந்த மொழிக்கான பேச்சுப் பதிவு இந்தச் சாதனத்தில் கிடைக்கவில்லை.')
    await screen('v05-voice-and-accessibility')
    console.log('Edge keyboard, accessibility tree, microphone denial, local capture, playback and missing Tamil dictation passed:', home)
  } else if (process.env.EZCARE_TRACK_B_BROWSER === '1') {
    const accounts = JSON.parse(await readFile('data/track-b-credentials.json', 'utf8'))
    async function ask(text, translated = false) {
      await formValue(translated ? 'textarea[aria-label="செய்தி"]' : 'textarea[aria-label=Message]', text)
      await submit(translated ? 'அனுப்பு' : 'Send')
    }
    await waitText('Health assistant')
    await formValue('.language-picker', 'ta')
    await waitText('சுகாதார உதவியாளர்')
    await ask('மார்பு வலி மற்றும் மூச்சு திணறல்', true)
    await waitText('112 எண்ணை')
    await formValue('.language-picker', 'en')
    await waitText('Health assistant')
    if (process.env.EZCARE_V042_BROWSER === '1') {
      const guestSettings = async () => await evaluate("fetch('/api/conversations/online-assistance').then(response => response.json())")
      assert.equal((await guestSettings()).enabled, true)
      await submit('Rename conversation')
      await formValue('.chat-history form input', 'Fictional privacy check')
      await submit('Save title')
      await waitText('Fictional privacy check')
      await formValue('.chat-history input[type=search]', 'no matching title')
      await waitText('No matching conversations.')
      await formValue('.chat-history input[type=search]', '')
      await navigate('chat-privacy', 'Automatic routing is on.')
      await submit('Keep chat local')
      await waitText('Chat stays on this device.')
      await cdp('Page.reload')
      await waitText('Chat stays on this device.')
      assert.equal((await guestSettings()).enabled, false)
      await submit('Use automatic routing')
      await waitText('Automatic routing is on.')
      assert.equal((await guestSettings()).enabled, true)
      const voice = await evaluate(`(async () => {
        const recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition
        const packs = {}
        if (recognition?.available) {
          for (const lang of ['en-IN', 'hi-IN', 'ta-IN']) {
            try { packs[lang] = await recognition.available({langs:[lang], processLocally:true}) }
            catch { packs[lang] = 'unavailable' }
          }
        }
        return { localVoices: speechSynthesis.getVoices().filter(voice => voice.localService).map(voice => voice.lang), packs }
      })()`)
      console.log('On-device Edge speech capabilities:', JSON.stringify(voice))
    }
    await signIn('patient1@ezcare.test', 'Ananya Subramanian', accounts['patient1@ezcare.test'])
    await navigate('dashboard', 'Upcoming appointments')
    await waitText('Dr. Priya Raman')
    await screen('track-b-patient')
    await navigate('reports', 'Medical records')
    await waitText('Fictional routine lab panel.pdf')
    await navigate('assistant', 'Health assistant')
    await ask('Book an appointment')
    await submit('Review booking')
    await waitText('Review this change before confirming.')
    await submit('Confirm')
    await waitText('Appointment booked in EzCare.')
    await navigate('appointments', 'Appointments')
    await waitText('booked · phone')
    await signOut()
    await signIn('doctor1@ezcare.test', 'Dr. Priya Raman', accounts['doctor1@ezcare.test'])
    await navigate('dashboard', 'Upcoming schedule')
    await waitText('Ananya Subramanian')
    await screen('track-b-doctor')
    await navigate('shared-reports', 'Medical records')
    await submit('Fictional routine lab panel.pdf')
    await waitText('Download original shared report')
    await navigate('assistant', 'Clinical assistant')
    await ask('Show shared reports')
    await submit('Open transcription')
    await waitText('Extracted fields')
    const original = await evaluate("Array.from(document.querySelectorAll('a')).find(link => link.textContent === 'Download original')?.getAttribute('href')")
    assert.match(original, /^\/api\/care\/[a-f0-9]{32}\/reports\/[a-f0-9]{32}\/original$/)
    assert.equal(await evaluate(`fetch(${JSON.stringify(original)}).then(response => response.status)`), 200)
    await navigate('clinical-drafts', 'Clinical drafts')
    await waitText('Draft note: the patient shared')
    await cdp('Emulation.setDeviceMetricsOverride', mobile)
    await screen('track-b-doctor-mobile')
    if (process.env.EZCARE_V042_BROWSER === '1') {
      const operator = JSON.parse(process.env.EZCARE_V03_ADMIN)
      await cdp('Emulation.setDeviceMetricsOverride', desktop)
      await signOut()
      await signIn(operator.email, operator.name, operator.password)
      await navigate('assistant', 'Administration assistant')
      await ask('Show system status')
      await waitText('Local operational data and credential actions.')
      await cdp('Emulation.setDeviceMetricsOverride', mobile)
      await screen('v042-administrator-mobile')
    }
    console.log('Track B browser: Tamil emergency, connected patient booking, doctor schedule, shared report and draft passed. Screenshots:', home)
  } else if (process.env.EZCARE_CHAT_PRIVACY_BROWSER === '1') {
    const composer = 'textarea[aria-label=Message]'
    const general = 'Write one short welcome line for a fictional healthcare waiting room.'
    async function ask(question) {
      await formValue(composer, question)
      await submit('Send')
    }
    async function reply() {
      await until(() => evaluate("Boolean(document.querySelector('.bubble.assistant p'))"), 'assistant reply')
      assert.equal(await evaluate("document.querySelectorAll('.online-permission').length"), 0)
    }
    await waitText('What would you like to know?')
    await ask(general)
    await reply()
    await submit('New conversation')
    await ask(general)
    await reply()
    await cdp('Page.reload')
    await waitText('What would you like to know?')
    await ask(general)
    await reply()
    await ask('My bp is 105/57, is this normal?')
    await waitText('Home blood pressure monitoring')
    assert.equal(await evaluate("document.querySelectorAll('.online-permission').length"), 0)
    await navigate('chat-privacy', 'Automatic routing is on.')
    await submit('Keep chat local')
    await waitText('Chat stays on this device.')
    await navigate('assistant', 'What would you like to know?')
    await ask(general)
    await reply()
    assert.equal(await evaluate("fetch('/api/conversations/online-assistance').then(response => response.json()).then(pref => pref.enabled)"), false)
    console.log('Chat privacy persists across new conversations and reloads; private questions stay local.')
  } else if (process.env.EZCARE_V04_BROWSER === '1') {
    const operator = JSON.parse(process.env.EZCARE_V03_ADMIN)
    const confirmation = 'Review this change before confirming.'
    const stamp = (hours = 0) => {
      const time = new Date(Date.now() + hours * 3600_000)
      return new Date(time.getTime() - time.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
    }
    async function ask(text) {
      await formValue('textarea[aria-label=Message]', text)
      await submit('Send')
    }
    async function control(label, values = {}) {
      await submit(label)
      for (const [key, value] of Object.entries(values)) await formValue(`.chat-cards form [name=${key}]`, value)
      if (Object.keys(values).length) await submit('Continue')
      await waitText(confirmation)
    }
    await waitText('Health assistant')
    assert.equal(await evaluate("document.querySelector('main h1').textContent"), 'Health assistant')
    assert.equal(await evaluate("document.querySelectorAll('.composer select,.composer input[type=checkbox]').length"), 0)
    await formValue('textarea[aria-label=Message]', 'Record my weight')
    await evaluate("document.querySelector('textarea[aria-label=Message]').focus()")
    await cdp('Input.dispatchKeyEvent', {
      type:'keyDown', key:'Enter', code:'Enter', modifiers:8, text:'\r', unmodifiedText:'\r',
      windowsVirtualKeyCode:13, nativeVirtualKeyCode:13,
    })
    await cdp('Input.dispatchKeyEvent', { type:'keyUp', key:'Enter', code:'Enter', modifiers:8 })
    await until(() => evaluate("document.querySelector('textarea[aria-label=Message]').value === 'Record my weight\\n'"),
      'Shift+Enter to insert a newline')
    await cdp('Input.dispatchKeyEvent', { type:'keyDown', key:'Enter', code:'Enter', windowsVirtualKeyCode:13 })
    await cdp('Input.dispatchKeyEvent', { type:'keyUp', key:'Enter', code:'Enter', windowsVirtualKeyCode:13 })
    await control('Review measurement', { value: '72.42', unit: 'kg', observed: stamp(-1) })
    await submit('Confirm')
    await waitText('72.42 kg')
    await navigate('tracking','Log a measurement')
    await waitText('72.42 kg')
    await navigate('assistant','What would you like to know?')
    const { root } = await cdp('DOM.getDocument')
    const { nodeId } = await cdp('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[type=file]' })
    const secondReport = join(home, 'second-fictional-report.png')
    const removedReport = join(home, 'removed-fictional-report.png')
    const reportBytes = await readFile(fixture)
    await writeFile(secondReport, reportBytes)
    await writeFile(removedReport, reportBytes)
    await cdp('DOM.setFileInputFiles', { nodeId, files: [resolve(fixture), secondReport, removedReport] })
    await until(() => evaluate("document.querySelectorAll('.composer-files li').length === 3"), 'attachment previews')
    await submit('Remove removed-fictional-report.png')
    assert.equal(await evaluate("document.querySelectorAll('.composer-files li').length"), 2)
    await ask('Compare these two reports')
    await submit('Stop generation')
    await waitText('Response stopped.')
    await pause(500)
    await submit('Retry')
    await waitText('Printed values across documents')
    await waitText('Extracted fields')
    await cdp('Emulation.setDeviceMetricsOverride',mobile)
    await screen('v04-guest-report-mobile')
    await cdp('Emulation.setDeviceMetricsOverride',desktop)
    await ask("I can't breathe")
    await until(() => evaluate("Boolean(document.querySelector('.urgent p')?.textContent.includes('112'))"), 'deterministic emergency')

    await signIn(doctor[0], doctor[1])
    await navigate('dashboard','Clinical review queue')
    await screen('v04-doctor-dashboard')
    await navigate('patient-timelines','Patient timelines')
    await waitText('Authorized patient timeline')
    await navigate('shared-reports','Medical records')
    await waitText('Shared reports')
    await navigate('assistant','Clinical assistant')
    await ask('Publish my availability')
    await control('Review new slot', { starts: stamp(48), ends: stamp(48.5), mode: 'phone' })
    await submit('Confirm')
    await waitText('Availability published.')
    await navigate('availability','Published slots')
    await waitText('phone')
    await signOut()

    await signIn(patient[0], 'Health assistant')
    await ask('I have been having a headache for three days')
    await waitText('When did it start, and how much is it bothering you?')
    await waitText('Review symptom details')
    await ask('Book an appointment')
    await control('Review booking')
    await submit('Confirm')
    await waitText('Appointment booked in EzCare.')
    await screen('v04-patient-booking')
    await navigate('appointments','Appointments')
    await waitText('booked · phone')
    await navigate('dashboard','Upcoming appointments')
    await waitText(doctor[1])
    await cdp('Emulation.setDeviceMetricsOverride',mobile)
    await screen('v04-patient-dashboard-mobile')
    await cdp('Emulation.setDeviceMetricsOverride',desktop)
    await navigate('assistant','Health assistant')
    await ask('Remind me about my upcoming appointment')
    await control('Review reminder', { due:stamp(47) })
    await submit('Confirm')
    await waitText('Reminder scheduled.')
    await ask('Show my upcoming appointments and show my notifications')
    await waitText('Booked in EzCare')
    await cdp('Emulation.setDeviceMetricsOverride',mobile)
    await screen('v04-patient-synced-mobile')
    await cdp('Emulation.setDeviceMetricsOverride',desktop)
    await signOut()

    await signIn(doctor[0], doctor[1])
    await navigate('assistant','Clinical assistant')
    await ask('Prepare a follow-up draft')
    await control('Review private draft',{kind:'followup',body:'Fictional browser follow-up',due:stamp(72)})
    await submit('Confirm')
    await waitText('Private draft saved.')
    await ask('Show my clinical drafts')
    await waitText('Fictional browser follow-up')
    await control('Approve and release',{note:'Reviewed during the fictional browser test.'})
    await submit('Confirm')
    await waitText('Draft decision recorded.')
    await screen('v04-doctor-approval')
    await signOut()

    await signIn(patient[0], 'Health assistant')
    await navigate('care-plans','Reviewed care plans and follow-ups')
    await waitText('Fictional browser follow-up')
    await signOut()
    await signIn(operator.email,'Administration',operator.password)
    await navigate('assistant','Administration assistant')
    await ask('Show system status')
    await waitText('Local operational data')
    await screen('v04-admin-operations')
    await signOut()
    console.log('V0.4 chat and dashboard synchronization passed in Edge. Local screenshots:', home)
  } else if (process.env.EZCARE_V03_BROWSER === '1') {
    assert(fixture, 'Set EZCARE_SMOKE_OCR to a fictional PNG fixture.')
    const operator = JSON.parse(process.env.EZCARE_V03_ADMIN)
    const run = randomBytes(4).toString('hex')
    const password = randomBytes(18).toString('base64url')
    const patientName = 'Fictional patient ' + run
    const doctorName = 'Fictional doctor ' + run
    const patientEmail = 'patient-' + run + '@example.test'
    const doctorEmail = 'doctor-' + run + '@example.test'
    const revise = 'Fictional reviewed follow-up ' + run
    async function click(selector) {
      await until(() => evaluate(`(() => {
        const element = document.querySelector(${JSON.stringify(selector)});
        if (!element || element.disabled) return false;
        element.click();
        return true;
      })()`), selector)
    }
    async function fill(values) {
      for (const [selector, value] of Object.entries(values)) await formValue(selector, value)
    }
    async function register(name, email, role) {
      await navigate('register', 'Create an account')
      await fill({'input[name=name]': name, 'input[name=email]': email, 'input[name=password]': password, 'select[name=role]': role})
      if (role === 'patient') await click('input[name=transfer_guest]')
      await submit('Create account')
      await until(() => evaluate(`location.hash === ${JSON.stringify(role === 'doctor' ? '#professional' : '#settings')}`), 'registration destination')
    }
    async function credentialReview(decision, note) {
      await navigate('admin-credentials', 'Professional verification')
      await until(() => evaluate(`(() => {
        const button = Array.from(document.querySelectorAll('.list-button')).find(item => item.textContent.includes(${JSON.stringify(doctorName)}));
        if (!button) return false;
        button.click();
        return true;
      })()`), 'new doctor submission')
      await until(() => evaluate("Boolean(document.querySelector('select[name=decision]'))"), 'credential review')
      await fill({'select[name=decision]': decision, 'textarea[name=note]': note})
      await submit('Record decision')
      await waitText('Credential decision recorded.')
    }
    async function submitCredential() {
      await navigate('professional', 'Medical registration number')
      await fill({
        'input[name=qualification]': 'Fictional MBBS', 'input[name=specialty]': 'General medicine',
        'input[name=registration]': 'NOT-A-REGISTRATION-' + run, 'input[name=authority]': 'Fictional',
        'input[name=affiliation]': 'Fictional practice', 'input[name=location]': 'Pune',
        'input[name=languages]': 'Hindi, English', 'input[name=preferences]': 'Phone',
      })
      if (!await evaluate("document.querySelector('input[name=listed]').checked")) await click('input[name=listed]')
      await submit('Save professional profile')
      await until(() => evaluate("Boolean(document.querySelector('input[name=file]'))"), 'credential attachment form')
      const { root } = await cdp('DOM.getDocument')
      const { nodeId } = await cdp('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[name=file]' })
      await cdp('DOM.setFileInputFiles', { nodeId, files: [resolve(fixture)] })
      await submit('Attach evidence')
      await waitText('Credential file attached.')
    }
    function future(hours) {
      const time = new Date(Date.now() + hours * 3600_000)
      return new Date(time.getTime() - time.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
    }
    await waitText('Health assistant')
    await navigate('home','Health information, with sources.')
    await evaluate('window.confirm = () => true')
    await screen('v03-guest-desktop')
    await navigate('assistant', 'What would you like to know?')
    await submit('Ask about a condition')
    await submit('Send')
    await until(() => evaluate("Boolean(document.querySelector('.cited details'))"), 'cited answer')
    await cdp('Emulation.setDeviceMetricsOverride', mobile)
    await formValue('.language-picker select, select.language-picker', 'hi')
    await waitText('स्वास्थ्य सहायक')
    await formValue('textarea[aria-label="संदेश"]', 'सांस नहीं आ रही')
    await submit('भेजें')
    await until(() => evaluate("Boolean(document.querySelector('.urgent p')?.textContent.includes('112'))"), 'Hindi emergency reply')
    await screen('v03-guest-hindi-mobile')
    await formValue('.language-picker select, select.language-picker', 'en')
    await cdp('Emulation.setDeviceMetricsOverride', desktop)
    await reviewReport(true)
    await logMeasurement('73.21')
    await register(patientName, patientEmail, 'patient')
    await navigate('tracking', 'Health tracking')
    await waitText('73.21 kg')
    await navigate('reports', 'Medical records')
    await waitText(basename(fixture))
    await navigate('health-profile', 'Health profile')
    await until(() => evaluate("Boolean(document.querySelector('textarea[name=family_history]'))"), 'patient profile')
    await formValue('textarea[name=family_history]', 'Fictional family history for this browser check.')
    await submit('Save health profile')
    await screen('v03-patient-transferred')
    await signOut()
    await register(doctorName, doctorEmail, 'doctor')
    await submitCredential()
    await signOut()
    await signIn(operator.email, 'Administration', operator.password)
    await credentialReview('clarification', 'Please attach evidence to the next revision.')
    await signOut()
    await signIn(doctorEmail, doctorName, password)
    await submitCredential()
    await signOut()
    await signIn(operator.email, 'Administration', operator.password)
    await credentialReview('verified', 'Fictional evidence reviewed in this local test.')
    await cdp('Emulation.setDeviceMetricsOverride', mobile)
    await screen('v03-admin-mobile')
    await cdp('Emulation.setDeviceMetricsOverride', desktop)
    await navigate('admin-users', 'Account management')
    await waitText(patientEmail)
    await formValue('main input', patientEmail)
    await until(() => evaluate("document.querySelectorAll('main article').length === 1"), 'matching account')
    await submit('Suspend')
    await waitText('Suspended')
    await submit('Activate')
    await waitText('patient · Active')
    await navigate('admin-activity', 'Activity and oversight')
    await waitText('Application activity')
    await waitText('account suspended')
    await screen('v03-admin-audit')
    await signOut()
    await signIn(doctorEmail, doctorName, password)
    await navigate('availability', 'Publish availability')
    await fill({'input[name=starts]': future(48), 'input[name=ends]': future(48.5), 'select[name=mode]': 'phone'})
    await submit('Add availability')
    await waitText('Availability published.')
    await signOut()
    await signIn(patientEmail, patientName, password)
    await navigate('discovery?view=registered', 'Registered EzCare doctors')
    await fill({'input[name=location]': 'Pune', 'input[name=language]': 'Hindi', 'select[name=mode]': 'phone'})
    await submit('Search doctors')
    await waitText(doctorName)
    const link = await evaluate(`Array.from(document.querySelectorAll('article')).find(row => row.querySelector('h2')?.textContent === ${JSON.stringify(doctorName)})?.querySelector('a.button')?.hash`)
    assert(link)
    await navigate(link.substring(1), 'Request a consultation')
    await formValue('textarea[name=reason]', 'Fictional review of a recorded observation.')
    await click('input[name=scopes][value=tracking]')
    await click('input[name=scopes][value=reports]')
    await submit('Send consultation request')
    await waitText('Consultation request sent.')
    await signOut()
    await signIn(doctorEmail, doctorName, password)
    await navigate('consultations', 'Consultation requests')
    await waitText(patientName)
    await submit('Accept')
    await waitText('Close consultation')
    await navigate('patients', 'Assigned patients')
    await waitText(patientName)
    await waitText('73.21 kg')
    await navigate('clinical-drafts', 'Clinical draft review')
    await submit('Draft a chart summary')
    await waitText('A private chart summary draft is ready for review.')
    await click('article details:has(textarea[name=body]) > summary')
    await fill({'article select[name=kind]': 'followup', 'article textarea[name=body]': revise,
      'article input[name=due]': future(72)})
    await submit('Save new version')
    await waitText('Version 2')
    await formValue('select[name=state]', 'approved')
    await submit('Confirm decision')
    await waitText('Review decision recorded.')
    await screen('v03-doctor-approved')
    await signOut()
    await signIn(patientEmail, patientName, password)
    await navigate('appointments', 'Book an EzCare appointment')
    await submit('Book appointment')
    await waitText('Appointment booked in EzCare.')
    await navigate('care-plans', 'Reviewed care plans and follow-ups')
    await waitText(revise)
    await submit('Acknowledge reviewed item')
    await waitText('Acknowledgement recorded.')
    await waitText('Clinician-reviewed follow-up')
    await submit('Mark done')
    await waitText('Outcome recorded.')
    await cdp('Emulation.setDeviceMetricsOverride', mobile)
    await screen('v03-patient-care-mobile')
    await signOut()
    console.log('V0.3 Edge workflow passed for guest, patient, doctor and admin. Local screenshots:', home)
  } else {
  await waitText('Health assistant')
  await navigate('home','Health information, with sources.')
  await screen('landing')
  await logMeasurement('71.15')
  await navigate('assistant?topic=medication', 'Health assistant')
  assert(await evaluate("document.querySelector('.composer textarea').value === 'Look up the medicine '"))
  await formValue('textarea[aria-label=Message]', 'Look up the medicine acetaminophen')
  await submit('Send')
  await waitText('Medicine reference')
  if (fixture) await reviewReport(true)
  await walk('guest-desktop', guestPages)
  await cdp('Emulation.setDeviceMetricsOverride', mobile)
  await walk('guest-mobile', guestPages)
  await cdp('Emulation.setDeviceMetricsOverride', desktop)
  await signIn(patient[0], patient[1])
  await navigate('dashboard',patient[1])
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
  await submit('Ask about a condition')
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
  }
} finally {
  ws?.close()
  browser.kill()
  if (resolve(profile) === join(resolve(home), 'profile')) {
    await rm(profile, { recursive: true, force: true, maxRetries: 6, retryDelay: 300 })
  }
}
