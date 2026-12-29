import { useEffect, useRef, useState } from 'react'
import type { Language } from './translations'

const locales = { en: 'en-IN', hi: 'hi-IN', ta: 'ta-IN' }
export const spokenLanguage = (text: string, fallback: Language): Language =>
  /[\u0b80-\u0bff]/.test(text) ? 'ta' : /[\u0900-\u097f]/.test(text) ? 'hi' : fallback

type Recognition = EventTarget & { processLocally: boolean; lang: string; start(): void; abort(): void }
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

export function useDictation() {
  const [active, setActive] = useState(false)
  const [notice, setNotice] = useState('')
  const current = useRef<Recognition | null>(null)
  const sequence = useRef(0)

  function abort() {
    sequence.current++
    current.current?.abort()
    current.current = null
  }

  useEffect(() => () => abort(), [])

  async function record(language: Language, complete: (text: string) => void) {
    const ticket = ++sequence.current
    setNotice('')
    setActive(true)
    try {
      const factory = recognition()
      const lang = locales[language]
      if (!factory || await factory.available({ langs: [lang], processLocally: true }) !== 'available') {
        if (ticket === sequence.current) setNotice('On-device dictation is unavailable for this language.')
        return
      }
      if (ticket !== sequence.current) return
      const session = new factory()
      if (!('processLocally' in session)) throw new Error('Local recognition unavailable')
      current.current = session
      session.processLocally = true
      session.lang = lang
      session.addEventListener('result', event => {
        if (ticket !== sequence.current) return
        const results = (event as Event & { results: ArrayLike<{ 0: { transcript: string }; isFinal: boolean }> }).results
        const text = Array.from(results).filter(result => result.isFinal).map(result => result[0].transcript).join(' ').trim()
        if (text) complete(text)
      })
      session.addEventListener('error', () => {
        if (ticket === sequence.current) setNotice('Dictation could not use the local microphone or speech pack.')
      })
      session.addEventListener('end', () => {
        if (ticket === sequence.current) { current.current = null; setActive(false) }
      })
      session.start()
    } catch {
      if (ticket === sequence.current) {
        setNotice('On-device dictation is unavailable for this language.')
        current.current = null
      }
    } finally {
      if (ticket === sequence.current && !current.current) setActive(false)
    }
  }
  return { supported: Boolean(recognition()), active, notice, cancel: () => { abort(); setActive(false) }, record }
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
