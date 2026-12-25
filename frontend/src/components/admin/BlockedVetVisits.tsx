import { useCallback, useEffect, useState } from 'react'
import type { User } from '../../api/auth'
import * as api from '../../api/schedule'
import { AffectedList } from '../schedule/AffectedList'
import { notifyAffectedChanged } from '../useAffectedCount'
import { Drawer } from './Drawer'

/** Після блокування лікаря: його майбутні прийоми, які треба передати чи скасувати. */
export function BlockedVetVisits({ vet, initial, onClose }: { vet: User; initial: api.Affected[]; onClose: () => void }) {
  const [items, setItems] = useState(initial)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(
    () => api.fetchAffected(vet.id).then((list) => (setItems(list), notifyAffectedChanged())).catch((err) => setError(err.message)),
    [vet.id],
  )
  useEffect(() => {
    notifyAffectedChanged()
  }, [])

  return (
    <Drawer title="Прийоми заблокованого лікаря" onClose={onClose}>
      {(close) => (
        <div className="column">
          <p>{vet.full_name}: вхід закрито, у формі запису лікаря більше немає.</p>
          {items.length > 0
            ? <p className="small muted">Передайте кожен прийом іншому лікарю на той самий час або скасуйте. Якщо відкласти, прийоми чекатимуть у «Розкладі клініки».</p>
            : <p className="small">Усі майбутні прийоми вирішено.</p>}
          {message && <p className="notice small" role="status">{message}</p>}
          {error && <p className="small error" role="alert">{error}</p>}
          <AffectedList items={items} canTransfer onChanged={(text) => (setMessage(text), load())} />
          <div className="form-actions"><button className="btn btn-secondary" onClick={close}>{items.length ? 'Вирішити пізніше' : 'Готово'}</button></div>
        </div>
      )}
    </Drawer>
  )
}
