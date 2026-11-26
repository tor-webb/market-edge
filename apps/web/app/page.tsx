import Link from "next/link";

export default function Home() {
  return (
    <>
      <div className="hero">
        <h1>See the market.<br />Find your <b>edge.</b></h1>
        <p className="muted">African and global markets in one place. Practise with virtual money before you risk real money.</p>
        <Link href="/login" className="button" style={{ background: "var(--gold)", color: "var(--on-gold)", fontWeight: 600 }}>Start paper trading</Link>
      </div>
      <div className="grid">
        <section className="panel"><h2>Global Markets</h2><div className="body">A directory of African and major international exchanges.</div></section>
        <section className="panel"><h2>Paper Trading</h2><div className="body">Shares, forex, crypto, ETFs, funds, bonds and commodities, using prices you enter.</div></section>
        <section className="panel"><h2>Market Academy</h2><div className="body">The basics, in plain language.</div></section>
      </div>
    </>
  );
}
