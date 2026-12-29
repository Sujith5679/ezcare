import assert from 'node:assert/strict'
import test from 'node:test'
import { readChatPrivacy, saveChatPrivacy } from '../src/services/chatPrivacy.ts'

test('chat privacy persists across conversations and remains separate per account and guest', () => {
  const storage = new Map()
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) },
  })
  try {
    const guest = { authenticated: false, email: null }
    const patient = { authenticated: true, email: 'patient@example.test' }
    const doctor = { authenticated: true, email: 'doctor@example.test' }
    assert.equal(readChatPrivacy(patient), 'online')
    saveChatPrivacy(patient, 'local')
    assert.equal(readChatPrivacy({ ...patient, email: 'PATIENT@example.test' }), 'local')
    assert.equal(readChatPrivacy(guest), 'online')
    assert.equal(readChatPrivacy(doctor), 'online')
    saveChatPrivacy(guest, 'local')
    assert.equal(readChatPrivacy(doctor), 'online')
    assert.equal(readChatPrivacy(patient), 'local')
    saveChatPrivacy(patient, 'online')
    assert.equal(readChatPrivacy(guest), 'local')
  } finally {
    if (previous) Object.defineProperty(globalThis, 'localStorage', previous)
    else delete globalThis.localStorage
  }
})
