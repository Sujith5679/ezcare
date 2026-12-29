import type { Account } from './api'

export type ChatPrivacy = 'online' | 'local'

const temporaryChoices = new Map<string, ChatPrivacy>()

function storageKey(account: Account) {
  const identity = account.authenticated && account.email ? 'account:' + account.email.toLowerCase() : 'guest'
  return 'ezcare-chat-privacy:' + identity
}

export function readChatPrivacy(account: Account): ChatPrivacy {
  const key = storageKey(account)
  const temporary = temporaryChoices.get(key)
  if (temporary) return temporary
  try {
    const choice = localStorage.getItem(key)
    return choice === 'local' ? 'local' : 'online'
  } catch {
    return 'local'
  }
}

export function saveChatPrivacy(account: Account, choice: ChatPrivacy) {
  const key = storageKey(account)
  try {
    localStorage.setItem(key, choice)
    temporaryChoices.delete(key)
  } catch {
    temporaryChoices.set(key, choice)
  }
}
