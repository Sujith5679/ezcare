import assert from 'node:assert/strict'
import test from 'node:test'
import { chatStream } from '../src/services/api.ts'

test('chat streams only activity and returns the final result across chunk boundaries', async () => {
  const previous = globalThis.fetch
  const stages = []
  globalThis.fetch = async (_url, request) => {
    assert.equal(request.headers.Accept, 'application/x-ndjson')
    const chunks = ['{"activity":"refer', 'ences"}\n{"result":{"text":"Verified reply"}}\n']
    return new Response(new ReadableStream({
      start(controller) {
        for (const chunk of chunks) controller.enqueue(new TextEncoder().encode(chunk))
        controller.close()
      },
    }), { headers: { 'Content-Type': 'application/x-ndjson' } })
  }
  try {
    assert.deepEqual(await chatStream({ text: 'sources' }, new AbortController().signal,
      stage => stages.push(stage)), { text: 'Verified reply' })
    assert.deepEqual(stages, ['references'])
  } finally { globalThis.fetch = previous }
})
