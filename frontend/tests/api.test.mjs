import { test } from 'node:test'
import assert from 'node:assert/strict'
import { api, safeLink } from '../src/services/api.ts'

test('form integration sends JSON and propagates server feedback safely',async context=>{
  context.mock.method(globalThis,'fetch',async (url, options)=>{
    assert.equal(url,'/api/admin/doctors/sample/review')
    assert.equal(options.credentials,'same-origin')
    assert.equal(options.headers.get('Content-Type'),'application/json')
    assert.deepEqual(JSON.parse(options.body),{ revision:2, decision:'verified', confirmed:true })
    return new Response(JSON.stringify({detail:'The submission changed or was already reviewed.'}),{status:409})
  })
  await assert.rejects(api('/admin/doctors/sample/review',{method:'PUT',
    body:JSON.stringify({revision:2,decision:'verified',confirmed:true})}),/submission changed/)
})
test('attachment submission lets the browser set the multipart boundary',async context=>{
  const form = new FormData()
  form.set('file',new Blob(['fixture']),'credential.txt')
  context.mock.method(globalThis,'fetch', async (url, options)=>{
    assert.equal(url,'/api/workspace/professional/2/documents')
    assert.equal(options.headers.get('Content-Type'),null)
    assert.equal(options.body,form)
    return new Response(JSON.stringify({id:'fixture'}),{status:201})
  })
  assert.deepEqual(await api('/workspace/professional/2/documents',{method:'POST',body:form}),{id:'fixture'})
})
test('citation links are limited to web URLs and logout accepts a 204 response',async context=>{
  assert.equal(safeLink('javascript:alert(1)'),undefined)
  assert.equal(safeLink('https://example.test/source'),'https://example.test/source')
  context.mock.method(globalThis,'fetch', async ()=>new Response(null,{status:204}))
  assert.equal(await api('/logout',{method:'POST'}),undefined)
})
