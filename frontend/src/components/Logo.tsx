import paw from '../assets/logo-paw.svg'

export function Logo({ accent = false }: { accent?: boolean }) {
  return (
    <span className="logo">
      <span className="logo-mark">
        <img src={paw} alt="" />
      </span>
      <span className="logo-text">
        Vet<span className={accent ? 'logo-accent' : undefined}>Connect</span>
      </span>
    </span>
  )
}
