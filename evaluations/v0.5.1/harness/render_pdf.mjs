import {spawn} from 'node:child_process'
import {mkdtemp,readFile,writeFile} from 'node:fs/promises'
import {dirname,join} from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'

const bundle=dirname(dirname(fileURLToPath(import.meta.url)))
const root=join(bundle,'..','..','data','clinical-evaluation-replay-v051')
const profile=await mkdtemp(join(root,'edge-report-'))
const browser=spawn(join(process.env['ProgramFiles(x86)'],'Microsoft','Edge','Application','msedge.exe'),
  ['--headless=new','--disable-gpu','--disable-background-networking','--no-first-run','--remote-debugging-port=0',
   `--user-data-dir=${profile}`,pathToFileURL(join(root,'evaluation-report.html')).href],{windowsHide:true,stdio:'ignore'})
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
let ws
try {
  let port
  for(let attempt=0;attempt<120&&!port;attempt++){
    try {port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split(/\r?\n/)[0]}catch{await wait(125)}
  }
  if(!port) throw Error('Edge renderer was unavailable')
  const pages=await fetch(`http://127.0.0.1:${port}/json/list`).then(r=>r.json())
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
  await call('Runtime.evaluate',{expression:'document.fonts.ready',awaitPromise:true})
  const file=await call('Page.printToPDF',{printBackground:true,preferCSSPageSize:true,displayHeaderFooter:true,
    marginTop:.58,marginBottom:.58,headerTemplate:'<span></span>',
    footerTemplate:'<div style="font:8px Arial;width:100%;text-align:center;color:#53666b">EzCare fictional-data evaluation · <span class="pageNumber"></span> / <span class="totalPages"></span></div>'})
  const path=join(root,'EZCARE_CLINICAL_EVALUATION_REPORT.pdf')
  await writeFile(path,Buffer.from(file.data,'base64'))
  console.log('Printed evaluation PDF.')
}finally{ws?.close();browser.kill()}
