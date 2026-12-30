import { expect, test } from 'vitest'
import { firstSentence, recordHeading, TITLE_LIMIT } from './recordTitle'

test('перше речення: до крапки, знаку оклику, питання чи «…»; крапку в кінці прибрано', () => {
  expect(firstSentence('Гастрит легкого ступеня. Рекомендовано дієту.')).toBe('Гастрит легкого ступеня')
  expect(firstSentence('Підозра на отит? Потрібен мазок.')).toBe('Підозра на отит?')
  expect(firstSentence('Здорова')).toBe('Здорова')
  expect(firstSentence('Вага 4.5 кг у нормі. Далі.')).toBe('Вага 4.5 кг у нормі')
})

test('короткий висновок з одного речення — лише заголовок', () => {
  expect(recordHeading('Терапевтичний огляд', 'Здорова.')).toEqual({ title: 'Терапевтичний огляд: Здорова', full: null })
})

test('кілька речень: у заголовку перше, повний висновок окремо', () => {
  const text = 'Гастрит легкого ступеня. Рекомендовано дієту на 2 тижні.'
  expect(recordHeading('Огляд', text)).toEqual({ title: 'Огляд: Гастрит легкого ступеня', full: text })
})

test('довге речення обрізається до 80 символів з «…»', () => {
  const text = 'Хронічний гастрит з періодичним блюванням, зниженням апетиту та втратою ваги протягом останніх двох місяців'
  const { title, full } = recordHeading('Терапевтичний огляд', text)
  expect(title.length).toBeLessThanOrEqual(TITLE_LIMIT)
  expect(title.endsWith('…')).toBe(true)
  expect(title.startsWith('Терапевтичний огляд: Хронічний гастрит')).toBe(true)
  expect(full).toBe(text)
})

test('без висновку — лише назва послуги', () => {
  expect(recordHeading('Огляд', null)).toEqual({ title: 'Огляд', full: null })
  expect(recordHeading('Огляд', '  ')).toEqual({ title: 'Огляд', full: null })
})
