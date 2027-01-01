import {spawn} from 'node:child_process'
import {mkdtemp,readFile,realpath,writeFile} from 'node:fs/promises'
import {dirname,join} from 'node:path'
import {fileURLToPath} from 'node:url'

const repo=join(dirname(fileURLToPath(import.meta.url)),'..','..','..','..')
const runName=process.env.EZCARE_ISOLATION_RUN??'v06-model-isolation-replay'
if(!/^v06-model-isolation-[a-z0-9]+(?:-[a-z0-9]+)*$/.test(runName))throw Error('Select a valid isolation run')
const root=join(repo,'data',runName)
if(await realpath(root)!==root)throw Error('The replay must be in the repository data directory')
const html=await readFile(join(root,'model-isolation-report.html'),'utf8')
const profile=await mkdtemp(join(root,'edge-report-'))
const browser=spawn(join(process.env['ProgramFiles(x86)'],'Microsoft','Edge','Application','msedge.exe'),
  ['--headless=new','--disable-gpu','--disable-background-networking','--no-first-run','--remote-debugging-port=0',
   `--user-data-dir=${profile}`,'about:blank'],{windowsHide:true,stdio:'ignore'})
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
let ws
try {
  let port
  for(let attempt=0;attempt<120&&!port;attempt++){
    try {port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split(/\r?\n/)[0]}catch{await wait(125)}
  }
  if(!port) throw Error('Edge renderer was unavailable')
  const pages=await fetch(`http://127.0.0.1:${port}/json/list`,{signal:AbortSignal.timeout(10000)}).then(r=>r.json())
  const page=pages.find(tab=>tab.type==='page')
  ws=new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((resolve,reject)=>{ws.addEventListener('open',resolve,{once:true});ws.addEventListener('error',reject,{once:true})})
  let index=0
  function call(method,params){
    return new Promise((resolve,reject)=>{
      const id=++index
      const timer=setTimeout(()=>{ws.removeEventListener('message',receive);reject(Error(method+' timed out'))},90000)
      function receive(event){
        const value=JSON.parse(event.data)
        if(value.id!==id)return
        clearTimeout(timer);ws.removeEventListener('message',receive)
        if(value.error)reject(Error(value.error.message));else resolve(value.result)
      }
      ws.addEventListener('message',receive)
      ws.send(JSON.stringify({id,method,params}))
    })
  }
  const {frameTree}=await call('Page.getFrameTree',{})
  await call('Page.setDocumentContent',{frameId:frameTree.frame.id,html})
  const layout=await call('Runtime.evaluate',{expression:'document.fonts.ready.then(() => document.querySelectorAll("table tr").length)',awaitPromise:true,returnByValue:true})
  if(layout.result.value<75)throw Error('Assessment document failed to load the complete case index')
  const file=await call('Page.printToPDF',{printBackground:true,preferCSSPageSize:true,displayHeaderFooter:true,
    marginTop:.58,marginBottom:.58,headerTemplate:'<span></span>',
    footerTemplate:'<div style="font:8px Arial;width:100%;text-align:center;color:#53666b">EzCare V0.6 local assessment · <span class="pageNumber"></span> / <span class="totalPages"></span></div>'})
  const path=join(root,'MODEL_ISOLATION_REPORT.pdf')
  await writeFile(path,Buffer.from(file.data,'base64'))
  console.log('Printed evaluation PDF.')
}finally{ws?.close();browser.kill()}
