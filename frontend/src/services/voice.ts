import { useEffect, useRef, useState } from 'react'
import type { Language } from './translations'
import { api } from './api'
import { maxRecordingSeconds, recordingWave } from './recording'

const locales = { en: 'en-IN', hi: 'hi-IN', ta: 'ta-IN' }
export const spokenLanguage = (text: string, fallback: Language): Language =>
  /[\u0b80-\u0bff]/.test(text) ? 'ta' : /[\u0900-\u097f]/.test(text) ? 'hi' : fallback

type Recognition = EventTarget & { processLocally: boolean; lang: string; start(): void; stop(): void; abort(): void }
type RecognitionFactory = {
  new (): Recognition
  available(options: { langs: string[]; processLocally: true }): Promise<string>
}
type SpeechWindow = Window & { SpeechRecognition?: RecognitionFactory; webkitSpeechRecognition?: RecognitionFactory }

function recognition() {
  const browser = window as SpeechWindow
  const candidate = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
  return typeof candidate?.available === 'function' ? candidate : undefined
}

export function useDictation(authenticated: boolean) {
  const [phase, setPhase] = useState<'idle' | 'starting' | 'listening' | 'transcribing'>('idle')
  const [notice, setNotice] = useState('')
  const current = useRef<{ controller: AbortController; stop?: () => void; release?: () => void } | null>(null)
  const canRecord = typeof navigator.mediaDevices?.getUserMedia === 'function' && typeof MediaRecorder !== 'undefined'

  function abort() {
    const session = current.current
    current.current = null
    session?.controller.abort()
    session?.release?.()
  }

  useEffect(() => () => abort(), [])

  async function record(language: Language, complete: (text: string) => void) {
    abort()
    const session: NonNullable<typeof current.current> = { controller: new AbortController() }
    current.current = session
    const { signal } = session.controller
    function finish(message = '') {
      if (signal.aborted) return
      abort()
      setPhase('idle')
      setNotice(message)
    }
    setNotice('')
    setPhase('starting')
    const unavailable = 'On-device dictation is unavailable for this language.'
    const noSpeech = 'No clear speech was recognized. Try again or type your message.'
    try {
      const factory = recognition()
      const lang = locales[language]
      const browserLocal = await factory?.available({ langs: [lang], processLocally: true }).catch(() => '')
      if (signal.aborted) return
      if (factory && browserLocal === 'available') {
        const browser = new factory()
        if (!('processLocally' in browser)) { finish(unavailable); return }
        const stop = () => { browser.stop(); setPhase('transcribing') }
        const deadline = window.setTimeout(stop, maxRecordingSeconds * 1000)
        session.release = () => { window.clearTimeout(deadline); browser.abort() }
        session.stop = stop
        browser.processLocally = true
        browser.lang = lang
        let text = ''
        browser.addEventListener('result', event => {
          const results = (event as Event & { results: ArrayLike<{ 0: { transcript: string }; isFinal: boolean }> }).results
          text = Array.from(results).filter(result => result.isFinal).map(result => result[0].transcript).join(' ').trim()
        })
        browser.addEventListener('error', () => finish('Dictation could not use the local microphone or speech pack.'))
        browser.addEventListener('end', () => {
          if (signal.aborted) return
          finish(text ? '' : noSpeech)
          if (text) complete(text)
        })
        browser.start()
        setPhase('listening')
        return
      }
      if (!canRecord) { finish(unavailable); return }
      if (!authenticated) await api('/guest', { method: 'POST', signal })
      const { languages } = await api<{ languages: string[] }>('/conversations/dictation', { signal })
      if (!languages.includes(language)) { finish(unavailable); return }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, autoGainControl: false, noiseSuppression: false, echoCancellation: false },
      })
      const closeMic = () => stream.getTracks().forEach(track => track.stop())
      if (signal.aborted) { closeMic(); return }
      session.release = closeMic
      const microphone = new MediaRecorder(stream)
      const chunks: Blob[] = []
      microphone.addEventListener('dataavailable', event => { if (event.data.size) chunks.push(event.data) })
      microphone.addEventListener('error', () => finish('Dictation could not use the local microphone or speech pack.'))
      microphone.addEventListener('stop', async () => {
        closeMic()
        window.clearTimeout(deadline)
        if (signal.aborted) return
        setPhase('transcribing')
        try {
          const wave = await recordingWave(chunks)
          const response = await fetch('/api/conversations/dictation?language=' + language, {
            method: 'POST', credentials: 'same-origin', signal,
            headers: { 'Content-Type': 'audio/wav' }, body: wave,
          })
          if (response.status === 503) { finish(unavailable); return }
          if (!response.ok) { finish(noSpeech); return }
          const { text } = await response.json() as { text: string }
          if (!signal.aborted) { finish(); complete(text) }
        } catch { finish(noSpeech) }
      }, { once: true })
      const stop = () => { if (microphone.state !== 'inactive') microphone.stop() }
      const deadline = window.setTimeout(stop, maxRecordingSeconds * 1000)
      session.stop = stop
      session.release = () => { window.clearTimeout(deadline); stop(); closeMic() }
      microphone.start()
      setPhase('listening')
    } catch (error) {
      if (error instanceof DOMException && error.name === 'NotAllowedError') {
        finish('Microphone access was denied. Allow it in your browser or type your message.')
      } else {
        finish(unavailable)
      }
    }
  }
  return {
    supported: Boolean(recognition()) || canRecord, active: phase !== 'idle', phase, notice, record,
    stop: () => current.current?.stop?.(), cancel: () => { abort(); setPhase('idle') },
  }
}

export function usePlayback() {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [reading, setReading] = useState(false)
  const [paused, setPaused] = useState(false)
  const [rate, setRate] = useState(1)
  const [notice, setNotice] = useState('')
  const current = useRef<SpeechSynthesisUtterance | null>(null)
  const player = useRef<HTMLAudioElement | null>(null)
  const audioUrl = useRef<string | null>(null)
  const request = useRef<AbortController | null>(null)

  function releaseAudio() {
    request.current?.abort()
    request.current = null
    player.current?.pause()
    player.current = null
    if (audioUrl.current) URL.revokeObjectURL(audioUrl.current)
    audioUrl.current = null
  }

  useEffect(() => {
    const engine = window.speechSynthesis
    if (!engine) return releaseAudio
    function refresh() { setVoices(engine.getVoices().filter(voice => voice.localService)) }
    refresh()
    engine.addEventListener('voiceschanged', refresh)
    return () => { engine.removeEventListener('voiceschanged', refresh); current.current = null; engine.cancel(); releaseAudio() }
  }, [])

  function stop() {
    releaseAudio()
    current.current = null
    window.speechSynthesis?.cancel()
    setReading(false); setPaused(false)
  }
  async function play(text: string, language: Language) {
    stop()
    setNotice('')
    const voice = voices.find(item => item.lang.toLowerCase() === locales[language].toLowerCase())
      ?? voices.find(item => item.lang.toLowerCase().split('-')[0] === language)
    if (!voice) {
      if (text.length > 2800) { setNotice('This response is too long for the installed playback service.'); return }
      const controller = new AbortController()
      request.current = controller
      setNotice('Preparing local playback…')
      try {
        const response = await fetch('/api/conversations/playback', {
          method: 'POST', credentials: 'same-origin', signal: controller.signal,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text, language, rate: Math.round((rate - 1) * 10) }),
        })
        if (!response.ok || !response.headers.get('content-type')?.includes('audio/wav')) {
          throw new Error('No installed playback voice matches this language.')
        }
        const wav = await response.blob()
        if (controller.signal.aborted) return
        const url = URL.createObjectURL(wav)
        const audio = new Audio(url)
        audioUrl.current = url
        player.current = audio
        audio.addEventListener('ended', () => { if (player.current === audio) stop() }, { once: true })
        setNotice('')
        await audio.play()
        if (!controller.signal.aborted) setReading(true)
      } catch (error) {
        if (!controller.signal.aborted) {
          stop()
          setNotice(error instanceof Error && error.message.startsWith('No installed') ? error.message :
            'The installed voice could not play this reply.')
        }
      }
      return
    }
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.voice = voice
    utterance.lang = voice.lang
    utterance.rate = rate
    utterance.onend = () => { if (current.current === utterance) stop() }
    utterance.onerror = () => {
      if (current.current === utterance) { stop(); setNotice('The installed voice could not play this reply.') }
    }
    current.current = utterance
    setReading(true)
    window.speechSynthesis.speak(utterance)
  }
  function togglePause() {
    if (player.current) {
      if (paused) void player.current.play().catch(() => setNotice('The installed voice could not play this reply.'))
      else player.current.pause()
    } else if (current.current) {
      if (paused) window.speechSynthesis.resume()
      else window.speechSynthesis.pause()
    } else return
    setPaused(!paused)
  }
  return { reading, paused, rate, notice, setRate, play, stop, togglePause }
}
