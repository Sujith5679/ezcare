import { test } from 'node:test'
import assert from 'node:assert/strict'
import { asLanguage, translate } from '../src/services/translations.ts'

test('language selection is bounded and unknown labels fall back to English',()=>{
  assert.equal(asLanguage('hi'),'hi')
  assert.equal(asLanguage('ta'),'ta')
  assert.equal(asLanguage('unknown'),'en')
  assert.equal(asLanguage(null),'en')
  assert.equal(translate('hi','Untranslated field'),'Untranslated field')
})
test('all four workspaces have translated entry labels and emergency guidance',()=>{
  for(const label of ['Administration','Patient workspace','Doctor workspace','Find care',
    'Professional verification','Emergency in India · 112','Medical records','Health assistant','Health timeline']) {
    assert.notEqual(translate('hi',label),label)
    assert.notEqual(translate('ta',label),label)
    assert.equal(translate('en',label),label)
  }
  assert.match(translate('hi','Emergency in India · 112'),/112/)
})
