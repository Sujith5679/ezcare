import assert from 'node:assert/strict'
import { test } from 'node:test'
import { pcmWave } from '../src/services/recording.ts'

test('dictation encodes bounded mono PCM without changing sample sign', () => {
  const samples = new Float32Array(192_010)
  samples.set([-1.2, 0, 1.2])
  const wave = new DataView(pcmWave(samples))
  assert.equal(wave.byteLength, 384_044)
  assert.equal(new TextDecoder().decode(new Uint8Array(wave.buffer, 0, 4)), 'RIFF')
  assert.equal(wave.getUint16(22, true), 1)
  assert.equal(wave.getUint32(24, true), 16_000)
  assert.equal(wave.getUint16(34, true), 16)
  assert.deepEqual([44, 46, 48].map(offset => wave.getInt16(offset, true)), [-32768, 0, 32767])
})
