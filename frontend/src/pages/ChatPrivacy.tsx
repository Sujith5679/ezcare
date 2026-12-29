import { useState } from 'react'
import type { Account } from '../services/api'
import { readChatPrivacy, saveChatPrivacy, type ChatPrivacy as Choice } from '../services/chatPrivacy'

export function ChatPrivacy({ account }: { account: Account }) {
  const [choice, setChoice] = useState(() => readChatPrivacy(account))

  function update(value: Choice) {
    saveChatPrivacy(account, value)
    setChoice(value)
  }

  return <section className="stack">
    <header className="page-heading"><h1>Chat privacy</h1></header>
    <div className="card stack">
      <p>Online assistance can answer general questions through Groq. Private health questions, reports, and saved records stay on this device.</p>
      <p role="status">{choice === 'online' ? 'General questions use online assistance automatically in this browser.' :
        'Chat is set to local only for this browser.'}</p>
      <div className="actions">
        <button className="button secondary" aria-pressed={choice === 'online'} onClick={() => update('online')}>Allow online assistance</button>
        <button className="button secondary" aria-pressed={choice === 'local'} onClick={() => update('local')}>Keep chat local</button>
      </div>
      <a href="#assistant">Back to chat</a>
    </div>
  </section>
}
