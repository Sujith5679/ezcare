const sampleRate = 16_000
export const maxRecordingSeconds = 12
const maxSamples = maxRecordingSeconds * sampleRate

export function pcmWave(samples: Float32Array) {
  const count = Math.min(samples.length, maxSamples)
  const data = new DataView(new ArrayBuffer(44 + count * 2))
  function fourCC(offset: number, name: string) {
    for (let i = 0; i < name.length; i++) data.setUint8(offset + i, name.charCodeAt(i))
  }
  fourCC(0, 'RIFF')
  data.setUint32(4, data.byteLength - 8, true)
  fourCC(8, 'WAVE')
  fourCC(12, 'fmt ')
  data.setUint32(16, 16, true)
  data.setUint16(20, 1, true)
  data.setUint16(22, 1, true)
  data.setUint32(24, sampleRate, true)
  data.setUint32(28, sampleRate * 2, true)
  data.setUint16(32, 2, true)
  data.setUint16(34, 16, true)
  fourCC(36, 'data')
  data.setUint32(40, count * 2, true)
  for (let i = 0; i < count; i++) {
    const sample = Math.max(-1, Math.min(1, samples[i]))
    data.setInt16(44 + i * 2, Math.round(sample * (sample < 0 ? 32768 : 32767)), true)
  }
  return data.buffer
}

export async function recordingWave(chunks: Blob[]) {
  const context = new AudioContext()
  try {
    const recording = await context.decodeAudioData(await new Blob(chunks).arrayBuffer())
    const frames = Math.min(maxSamples, Math.ceil(recording.duration * sampleRate))
    const render = new OfflineAudioContext(1, frames, sampleRate)
    const source = render.createBufferSource()
    source.buffer = recording
    source.connect(render.destination)
    source.start()
    return pcmWave((await render.startRendering()).getChannelData(0))
  } finally {
    await context.close()
  }
}
