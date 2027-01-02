import { expect, test } from 'vitest'
import { defaultUnmarkedAlert, thresholdLabel, unmarkedBannerText, unmarkedRule } from './unmarkedRule'

test('у формі: для препарату правило увімкнене, для процедури й вакцинації — ні', () => {
  expect(defaultUnmarkedAlert('MEDICATION')).toBe(true)
  expect(defaultUnmarkedAlert('PROCEDURE')).toBe(false)
  expect(defaultUnmarkedAlert('VACCINATION')).toBe(false)
})

test('поріг у select і короткий опис правила', () => {
  expect(thresholdLabel(1)).toBe('після 1 невідміченої дози')
  expect(thresholdLabel(3)).toBe('після 3 невідмічених доз поспіль')
  expect(unmarkedRule({ place: 'HOME', unmarked_alert: true, unmarked_threshold: 2 })).toBe('нагадати власнику після 2 невідмічених доз поспіль')
  // вимкнене правило й процедура «у стаціонарі» — без опису
  expect(unmarkedRule({ place: 'HOME', unmarked_alert: false, unmarked_threshold: 2 })).toBeNull()
  expect(unmarkedRule({ place: 'CLINIC', unmarked_alert: true, unmarked_threshold: 2 })).toBeNull()
})

test('текст банера: кількість доз узгоджено', () => {
  expect(unmarkedBannerText({ pet_name: 'Барсик', name: 'Паста', count: 1 })).toBe('Барсик: 1 доза «Паста» без відмітки')
  expect(unmarkedBannerText({ pet_name: 'Луна', name: 'Краплі', count: 3 })).toBe('Луна: 3 дози «Краплі» без відмітки')
  expect(unmarkedBannerText({ pet_name: 'Луна', name: 'Краплі', count: 5 })).toBe('Луна: 5 доз «Краплі» без відмітки')
})
