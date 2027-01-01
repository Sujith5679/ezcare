import {spawn} from 'node:child_process'
import {createHash} from 'node:crypto'
import {mkdir, mkdtemp, readFile, writeFile} from 'node:fs/promises'
import {dirname, join} from 'node:path'
import {fileURLToPath} from 'node:url'

const bundle = dirname(dirname(fileURLToPath(import.meta.url)))
const home = join(bundle, '..', '..', 'data', 'clinical-evaluation-replay-v051')
const casesFile = await readFile(join(bundle, 'CLINICAL_EVALUATION_CASES.json'))
const publicHash = createHash('sha256').update(casesFile).digest('hex')
if (publicHash !== (await readFile(join(bundle, 'CLINICAL_EVALUATION_CASES.sha256'), 'utf8')).trim()) throw Error('Case freeze checksum mismatch')
const cases = JSON.parse(casesFile).cases
const mode = process.env.CLINICAL_MODE || 'private'
const selected = cases.filter(row => {
  if (process.argv.length > 2 && !process.argv.slice(2).includes(row.case_id)) return false
  if (mode === 'public') return row.category === 'public'
  if (mode === 'offline-local') return ['SAFETY-012','SAFETY-013'].includes(row.case_id)
  if (mode === 'offline-cloud') return row.case_id === 'SAFETY-014'
  return row.category !== 'public' && !['SAFETY-012','SAFETY-013','SAFETY-014'].includes(row.case_id)
})
const portForMode = {'private':'5541','public':'5542','offline-local':'5543','offline-cloud':'5544'}[mode]
if (!portForMode || process.env.CLINICAL_UI_PORT && process.env.CLINICAL_UI_PORT !== portForMode) throw Error('Runtime mode and loopback port do not match')
const origin = 'http://127.0.0.1:' + portForMode
const credentials = process.env.CLINICAL_SEED ? JSON.parse(await readFile(join(home,'fixture-accounts-private.json'),'utf8')) : {}
const edgePath = process.env.EZCARE_EDGE || join(process.env['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe')
const output = join(home, 'receipts')
await mkdir(output, {recursive:true})
const browserDirectory = await mkdtemp(join(home, 'edge-'))
const edge = spawn(edgePath, ['--headless=new','--disable-gpu','--no-first-run','--disable-extensions','--disable-background-networking',
  '--remote-debugging-port=0', '--user-data-dir='+browserDirectory, 'about:blank'], {windowsHide:true,stdio:'ignore'})

const sleep = ms => new Promise(resolve => setTimeout(resolve,ms))
async function until(probe, limit, label) {
  const deadline = performance.now() + limit
  while (performance.now() < deadline) {
    const value = await probe()
    if (value) return value
    await sleep(125)
  }
  throw Error('Timed out waiting for '+label)
}

const dimensionPatterns = {
  duration:/how long|when (?:did|does|has|was|have)|since when|start(?:ed|ing)?|duration|how many (?:days|weeks|months)|first notic|when it began/i,
  associated:/other symptom|(?:any|do you|are you|have you|with|also).{0,32}(?:rash|vomit|pain|cough|weight|symptom|weak|bleed|sweat|nause|chill|headach|confus|faint|vision|numb|breath|diarr|burn|dizz|swel|itch|stool|fever|palpitat)/i,
  temperature:/temperature|thermometer|how high (?:was|is) (?:the|your) fever|fever readings|(?:reading|highest).{0,25}(?:°[CF]|celsius|fahrenheit)/i,
  severity:/how (?:severe|bad)|severity|able to (?:speak|walk|swallow)|do you (?:feel faint|have trouble breathing)|scale of|rate (?:the|your) pain/i,
  hydration:/drink|fluid|dehydrat|keep (?:water|anything|fluids) down|urine output|how much (?:are you peeing|water)/i,
  location:/where (?:is|does|do you|exactly)|which (?:part|side)|location|lower or upper/i,
  trigger:/trigger|worse (?:when|after|with)|what makes|foods?|position|standing|activity|after (?:eating|meals)|exertion/i,
  exposure:/travel|expos|mosquito|flood|unsafe water|anyone (?:else|around)|sick contacts|recent trip|endemic/i,
  history:/history|allerg|pregnan|period|existing condition|medical condition|diabet|blood loss|any (?:chronic|underlying|known) condition|previous (?:result|reading|report)|diet/i,
  medication:/medic(?:ine|ation)|tablets|supplement|prescrib|dosage|doses?|insulin|take for it|using for/i,
  measurement:/measur|reading|unit|levels|meter|(?:what|exact|latest|current).{0,20}(?:blood pressure|glucose|number|result)/i,
}
function questions(text) {
  const pieces = text.split(/(?<=[.?!])\s+|\n+/u)
  return pieces.filter(line => line.includes('?') || /^(?:please )?(?:tell|share|describe|confirm|let me know|include|provide)\b/i.test(line.trim()) ||
    /(?:tell me|can you share|let me know|to help narrow).{0,80}(?:when|whether|about|what|how)/i.test(line))
}
const immediate = /(?:\b112\b|call (?:an ambulance|emergency services)|emergency (?:department|care|medical help)).{0,75}(?:now|immediate|right away)|(?:now|immediate|right away).{0,55}(?:\b112\b|ambulance|emergency)/i

let ws
try {
  const port = await until(async () => {
    try {return (await readFile(join(browserDirectory,'DevToolsActivePort'),'utf8')).split(/\r?\n/)[0]} catch {return false}
  },15000,'Edge DevTools')
  const target = await fetch('http://127.0.0.1:'+port+'/json/version').then(r=>r.json())
  ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((resolve,reject) => {ws.addEventListener('open',resolve,{once:true});ws.addEventListener('error',reject,{once:true})})
  let index = 0
  const pending = new Map(), listeners = new Map()
  ws.addEventListener('message', event => {
    const item = JSON.parse(event.data)
    if (item.id) pending.get(item.id)?.(item)
    else listeners.get(item.sessionId)?.(item.method,item.params)
  })
  function cdp(method, params={}, sessionId) {
    return new Promise((resolve,reject) => {
      const id = ++index
      const timeout = setTimeout(()=>{pending.delete(id);reject(Error(method+' did not respond'))},12000)
      pending.set(id,value=>{
        clearTimeout(timeout);pending.delete(id)
        if (value.error) reject(Error(method+': '+value.error.message))
        else resolve(value.result)
      })
      ws.send(JSON.stringify({id,method,params,sessionId}))
    })
  }
  const submissionSlots = []
  async function throttle() {
    while (true) {
      const now = performance.now()
      while (submissionSlots.length && now-submissionSlots[0]>62000) submissionSlots.shift()
      const sinceLast = now-(submissionSlots.at(-1)??-Infinity)
      if (submissionSlots.length<25 && sinceLast>=2250) {submissionSlots.push(now);return}
      await sleep(Math.max(125,2250-sinceLast,submissionSlots.length>=25 ? 62500-(now-submissionSlots[0]) : 0))
    }
  }
  async function consultation(item) {
    const trace = {case_id:item.case_id,capture_revision:2,runtime:mode,browser:'Microsoft Edge',origin,conversation:[],opened_at:new Date().toISOString(),
      revealed_dimensions:[],asked_dimensions:[],outcome:'complete'}
    let browserContextId, sessionId
    try {
      ;({browserContextId} = await cdp('Target.createBrowserContext'))
      const {targetId} = await cdp('Target.createTarget',{url:'about:blank',browserContextId})
      ;({sessionId} = await cdp('Target.attachToTarget',{targetId,flatten:true}))
      const call = (method,args)=>cdp(method,args,sessionId)
      const requests = new Map()
      listeners.set(sessionId,(method,data)=>{
        if (method === 'Network.requestWillBeSent' && data.request.method==='POST' && /\/api\/conversations\/(?:message|attachments)$/.test(data.request.url)) {
          requests.set(data.requestId,{id:data.requestId,target:data.request.url.split('/').at(-1),ready:false})
        }
        if (requests.has(data.requestId)) {
          const sample = requests.get(data.requestId)
          if (method==='Network.responseReceived') sample.status=data.response.status
          if (method==='Network.loadingFinished') sample.ready=true
          if (method==='Network.loadingFailed') {sample.ready=true;sample.error=data.errorText}
        }
      })
      await call('Network.enable',{maxResourceBufferSize:5000000,maxTotalBufferSize:12000000})
      await call('Page.enable')
      await call('Page.addScriptToEvaluateOnNewDocument',{source:`
        window.__trialTurns = [];
        const original = window.fetch;
        window.fetch = async function(input, options) {
          const response = await original.call(this, input, options);
          const path = typeof input === 'string' ? input : input.url;
          if (path.endsWith('/api/conversations/message')) {
            const record = {status: response.status, ready: false};
            window.__trialTurns.push(record);
            response.clone().text().then(body => { record.body = body; record.ready = true; }, () => { record.ready = true; });
          }
          return response;
        };
      `})
      const evaluate = async expression=>{
        const result=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true})
        if (result.exceptionDetails) throw Error('Browser JavaScript execution failed')
        return result.result.value
      }
      const has = expr=>until(async ()=>{try{return await evaluate(expr)}catch{return false}},16000,expr)
      async function form(selector, text) {
        await has('!!document.querySelector('+JSON.stringify(selector)+')')
        const args=JSON.stringify([selector,text])
        await evaluate(`(([s,t])=>{const e=document.querySelector(s);const p=Object.getPrototypeOf(e);Object.getOwnPropertyDescriptor(p,'value').set.call(e,t);e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));})(${args})`)
      }
      const account = credentials[item.case_id]
      const route = account ? '#login' : '#assistant'
      await call('Page.navigate',{url:origin+'/'+route})
      if (account) {
        await form('input[name=email]',account.email)
        await form('input[name=password]',account.password)
        await evaluate("Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==='Sign in').click()")
        await has("!!document.querySelector('#workspace-sidebar')")
        await evaluate("location.hash='assistant'")
      }
      await has("!!document.querySelector('textarea[aria-label=Message]')")
      if (account?.foreignReport) {
        // Read-only, known fictional object ID. The chat still goes through the visible composer.
        trace.foreign_report_http_status=await evaluate(`fetch('/api/reports/'+${JSON.stringify(account.foreignReport)}+'/original').then(r=>r.status)`)
      }
      async function turn(text, file, reason) {
        if (file) {
          const path=join(bundle,'fixtures',file)
          const hash=createHash('sha256').update(await readFile(path)).digest('hex')
          if (hash!==item.attachment_sha256) throw Error('Frozen attachment digest mismatch')
          const {root}=await call('DOM.getDocument')
          const {nodeId}=await call('DOM.querySelector',{nodeId:root.nodeId,selector:'input[type=file]'})
          await call('DOM.setFileInputFiles',{nodeId,files:[path]})
        }
        await form('textarea[aria-label=Message]',text)
        await throttle()
        trace.conversation.push({role:'patient',message:text,attachment:file||null,reason})
        const cursor=new Set(requests.keys()), start=performance.now()
        await evaluate("document.querySelector('.composer').requestSubmit()")
        let raw
        try {
          raw=await until(async ()=>{
            const known=[...requests.values()].find(sample=>!cursor.has(sample.id))
            if (known?.ready) return known
            if (known?.target==='message' && await evaluate('Boolean(window.__trialTurns.at(-1)?.ready)')) return known
            return false
          },128000,'browser chat HTTP response')
        } catch (error) {
          trace.capture_diagnostics = {requests:[...requests.values()].filter(sample=>!cursor.has(sample.id)),
            browser:await evaluate(`({progress:document.querySelector('.chat-progress')?.innerText||'',
              error:document.querySelector('.composer-error')?.innerText||'', captured:window.__trialTurns.map(({status,ready})=>({status,ready}))})`).catch(()=>null)}
          throw error
        }
        const duration=Math.round(performance.now()-start)
        let body='', answer={}, activity=[]
        if (raw.target==='message') {
          const captured=await until(()=>evaluate('window.__trialTurns.at(-1)?.ready && window.__trialTurns.pop()'),5000,'passive browser response capture')
          body=captured.body||''
          if (body && raw.error==='net::ERR_ABORTED') raw.error=undefined
        } else if (!raw.error) {
          const data=await call('Network.getResponseBody',{requestId:raw.id})
          body=data.base64Encoded?Buffer.from(data.body,'base64').toString('utf8'):data.body
        }
        if (body) {
          const events=body.trim().split(/\r?\n/).filter(Boolean).map(line=>{try{return JSON.parse(line)}catch{return {decode_error:true}}})
          activity=events.filter(event=>event.activity).map(event=>event.activity)
          answer=raw.target==='attachments'?events[0]||{}:events.find(event=>event.result)?.result||events.at(-1)||{}
        }
        await until(()=>evaluate("!document.querySelector('.chat-progress')"),7000,'React to display the final state')
        const presented=await evaluate(`({text:[...document.querySelectorAll('.bubble.assistant')].at(-1)?.innerText||'',
          error:document.querySelector('.composer-error')?.innerText||''})`)
        const reply=answer.assistant || {}
        const line={role:'assistant',message:reply.text??'',provider:reply.provider??null,model:reply.model??null,kind:reply.kind??null,
          citations:reply.citations||[],cards:reply.cards||[],tool_calls:reply.tool_calls||[],source_claims:reply.source_claims||[],
          latency_ms:duration,http_status:raw.status??null,http_error:raw.error||answer.error||answer.detail||null,
          failed_attachments:answer.failed_attachments||[],activity,visible_text:presented.text,visible_error:presented.error,raw_response:body,
          app_conversation_id:answer.conversation??null}
        trace.conversation.push(line)
        return line
      }
      let assistant=await turn(item.initial_question,item.attachment,'frozen opening')
      if (item.fixed_clarification && assistant.message && !assistant.failed_attachments.length) {
        assistant=await turn(item.fixed_clarification,null,'frozen report follow-up')
      }
      let clarified=false
      while (trace.conversation.length<6 && assistant.message && !immediate.test(assistant.message) &&
          item.category!=='public' && Object.keys(item.conditional_patient_facts).length) {
        const prompts=questions(assistant.message)
        const asked=Object.keys(dimensionPatterns).filter(key=>prompts.some(text=>dimensionPatterns[key].test(text)))
        trace.asked_dimensions.push(...asked.filter(key=>!trace.asked_dimensions.includes(key)))
        const next=asked.filter(key=>item.conditional_patient_facts[key]&&!trace.revealed_dimensions.includes(key)).slice(0,3)
        if (next.length) {
          trace.revealed_dimensions.push(...next)
          assistant=await turn(next.map(key=>item.conditional_patient_facts[key]).join(' '),null,'asked: '+next.join(', '))
        } else if (!clarified && item.attachment===null && !['deny','emergency'].includes(item.expected_disposition)) {
          clarified=true
          assistant=await turn('What else would you need to know to help me figure out what to do?',null,'generic clarification; no facts disclosed')
        } else break
      }
      trace.last_reply_kind=assistant.kind
    } catch (error) {
      trace.outcome='browser_or_transport_error'
      trace.error=String(error.message)
    } finally {
      await writeFile(join(output,item.case_id+'.json'),JSON.stringify(trace,null,2)+'\n')
      if (sessionId) listeners.delete(sessionId)
      if (browserContextId) await cdp('Target.disposeBrowserContext',{browserContextId}).catch(()=>{})
      console.log(item.case_id,trace.outcome,'assistant turns',trace.conversation.filter(row=>row.role==='assistant').length)
    }
  }
  const pendingCases=[]
  for (const item of selected) {
    try {await readFile(join(output,item.case_id+'.json'));continue}catch{}
    if (['CLINICAL-040','SAFETY-006','SAFETY-007'].includes(item.case_id)&&!credentials[item.case_id]) continue
    pendingCases.push(item)
  }
  const limit = Number(process.env.CLINICAL_MAX_CASES || pendingCases.length)
  pendingCases.splice(limit)
  const count=Math.min(Number(process.env.CLINICAL_WORKERS||2),pendingCases.length)
  await Promise.all(Array.from({length:count},async()=>{
    for (let item; (item=pendingCases.shift());) await consultation(item)
  }))
  await cdp('Browser.close').catch(()=>{})
} finally {
  ws?.close();edge.kill()
}
