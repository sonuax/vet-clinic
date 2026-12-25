/** Контакти клініки: єдине місце, звідки їх беруть сторінки (для пошукових систем ще й `index.html`) */
export const ADDRESS = 'Львів, вул. Зелена, 15'
export const HOURS = 'Пн–Сб 9:00–18:00'
export const PHONE = '+380 32 000 00 00'
export const PHONE_HREF = `tel:${PHONE.replace(/\s/g, '')}`
export const EMAIL = 'hello@vetconnect.ua'
export const MAP_URL = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(ADDRESS)}`

/** Порядок послуг із макетів; нові послуги адміністратора — в кінці */
const SERVICE_ORDER = ['Профілактичний огляд', 'Прийом при захворюванні', 'Вакцинація', 'Аналізи', 'УЗД', 'Чистка зубів', 'Обробка від паразитів']
const position = (name: string) => SERVICE_ORDER.indexOf(name) + 1 || SERVICE_ORDER.length + 1
export const inServiceOrder = <T extends { name: string }>(services: T[]) => [...services].sort((a, b) => position(a.name) - position(b.name))
