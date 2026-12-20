interface Props {
  page: number
  size: number
  total: number
  shown: number
  onPage: (page: number) => void
}

export function Pager({ page, size, total, shown, onPage }: Props) {
  const pages = Math.max(1, Math.ceil(total / size))
  return (
    <div className="pager small muted">
      <span>Показано {shown} із {total}</span>
      {pages > 1 && (
        <>
          <button className="round" aria-label="Попередня сторінка" disabled={page === 0} onClick={() => onPage(page - 1)}>‹</button>
          <strong>{page + 1} / {pages}</strong>
          <button className="round" aria-label="Наступна сторінка" disabled={page + 1 >= pages} onClick={() => onPage(page + 1)}>›</button>
        </>
      )}
    </div>
  )
}
