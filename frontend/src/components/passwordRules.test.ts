import { describe, expect, it } from 'vitest'
import { checkPasswordChange, newPasswordError, serverPasswordError, tokenFromHash } from './passwordRules'

describe('newPasswordError', () => {
  it('порожній, короткий і задовгий пароль', () => {
    expect(newPasswordError('')).toBe('Вкажіть новий пароль')
    expect(newPasswordError('1234567')).toMatch(/щонайменше 8/)
    expect(newPasswordError('a'.repeat(72))).toBeNull()
    expect(newPasswordError('a'.repeat(73))).toMatch(/задовгий/)
    // кирилиця — 2 байти на літеру
    expect(newPasswordError('я'.repeat(36))).toBeNull()
    expect(newPasswordError('я'.repeat(37))).toMatch(/задовгий/)
  })
})

describe('checkPasswordChange', () => {
  it('правильна форма без помилок', () => {
    expect(checkPasswordChange({ current: 'Old12345', next: 'New12345', repeat: 'New12345' })).toEqual({})
  })

  it('кожне поле отримує свою помилку', () => {
    expect(checkPasswordChange({ current: '', next: '', repeat: '' })).toEqual({
      current: 'Вкажіть поточний пароль',
      next: 'Вкажіть новий пароль',
      repeat: 'Повторіть новий пароль',
    })
    expect(checkPasswordChange({ current: 'Old12345', next: 'New12345', repeat: 'New12346' })).toEqual({ repeat: 'Паролі не збігаються' })
    expect(checkPasswordChange({ current: 'Same1234', next: 'Same1234', repeat: 'Same1234' }).next).toMatch(/відрізнятися/)
  })

  it('поки новий пароль хибний, «не збігаються» не показуємо', () => {
    expect(checkPasswordChange({ current: 'Old12345', next: 'short', repeat: 'other' })).toEqual({ next: expect.stringMatching(/щонайменше/) })
  })
})

describe('serverPasswordError', () => {
  it('помилки сервера біля полів', () => {
    expect(serverPasswordError('Неправильний пароль')).toEqual({ current: 'Неправильний поточний пароль' })
    expect(serverPasswordError('Новий пароль має відрізнятися від поточного')).toEqual({ next: 'Новий пароль має відрізнятися від поточного' })
    expect(serverPasswordError('Сервер недоступний')).toEqual({ form: 'Сервер недоступний' })
  })
})

describe('tokenFromHash', () => {
  it('токен із фрагмента посилання', () => {
    expect(tokenFromHash('#token=abc-DEF_123')).toBe('abc-DEF_123')
    expect(tokenFromHash('token=abc')).toBe('abc')
    expect(tokenFromHash('')).toBe('')
    expect(tokenFromHash('#other=1')).toBe('')
  })
})
