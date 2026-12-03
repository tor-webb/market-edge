import Link from "next/link";
import { Icon } from "@/components/icons";

// Drawn illustrations, not data. Positions are fixed so the page renders the same every time.
const DRIFT = Array.from({ length: 26 }, (_, i) => ({
  left: (i * 37) % 100, top: (i * 53) % 100, scale: 0.6 + ((i * 7) % 10) / 10, delay: -((i * 1.7) % 14),
  time: 14 + ((i * 5) % 12), up: i % 3 !== 0, blur: i % 4 === 0 ? 2 : 0, body: 14 + ((i * 11) % 34), wick: 10 + ((i * 7) % 18),
}));
const CARD_BARS = [30, 42, 36, 52, 46, 60, 55, 70, 64, 80];
const BARS = Array.from({ length: 44 }, (_, i) => {
  const trend = (x: number) => 250 - x * 3.6 - Math.sin(x / 3.1) * 28 - Math.sin(x * 1.7) * 9;
  const open = trend(i), close = trend(i + 1);
  return { x: 12 + i * 12, top: Math.min(open, close), height: Math.max(Math.abs(open - close), 3), up: close < open, wick: 6 + ((i * 7) % 11) };
});

const FEATURES = [
  ["markets", "African and global markets", "A directory of exchanges from Nairobi to New York."],
  ["trade", "Paper trading", "Shares, forex, crypto, funds, bonds and commodities with virtual money."],
  ["chart", "Practice charts", "Candles, volume and a moving average on clearly simulated prices."],
  ["academy", "Market Academy", "The basics in plain language, before real money is involved."],
];

export default function Home() {
  return (
    <>
      <section className="stage">
        <div className="drift" aria-hidden="true">
          {DRIFT.map((c, i) => (
            <svg key={i} viewBox="0 0 12 80" style={{ left: `${c.left}%`, top: `${c.top}%`, height: 80 * c.scale, animationDelay: `${c.delay}s`, animationDuration: `${c.time}s`, filter: c.blur ? `blur(${c.blur}px)` : undefined }}>
              <rect x="5.4" y={40 - c.wick - c.body / 2} width="1.2" height={c.body + c.wick * 2} fill={c.up ? "var(--up)" : "var(--down)"} />
              <rect x="1" y={40 - c.body / 2} width="10" height={c.body} rx="1.5" fill={c.up ? "var(--up)" : "var(--down)"} />
            </svg>
          ))}
        </div>
        <div className="stage-copy">
          <h1>See the market. Find your edge.</h1>
          <p>Learn how African and global markets work, and practise with virtual money before you risk real money. Every wallet starts with 10,000 demo USD.</p>
          <div className="row">
            <Link href="/login" className="button primary">Start paper trading</Link>
            <Link href="/markets" className="button ghost">Browse exchanges</Link>
          </div>
        </div>
        <div className="floaters" aria-hidden="true">
          <div className="float f1">
            <small>Demo wallet</small><b>10,000 USD</b><span className="muted">+ 100 MEDGE demo tokens</span>
          </div>
          <div className="float f2">
            <small>Chart · illustration</small>
            <svg viewBox="0 0 120 50" width="150" height="62">
              {CARD_BARS.map((h, i) => <rect key={i} x={i * 12 + 2} y={50 - h * 0.6} width="7" height={h * 0.6} rx="1.5" fill={i % 3 === 1 ? "var(--down)" : "var(--up)"} />)}
            </svg>
          </div>
          <div className="float f3">
            <small>Order book · simulated</small>
            <div className="mini"><i className="down" style={{ width: "70%" }} /><i className="down" style={{ width: "48%" }} /><i className="up" style={{ width: "58%" }} /><i className="up" style={{ width: "82%" }} /></div>
          </div>
        </div>
        <p className="stage-note">Background and cards are illustrations, not market data.</p>
      </section>
      <section className="features">
        {FEATURES.map(([icon, title, text]) => (
          <div key={title}><Icon name={icon} /><h2>{title}</h2><p>{text}</p></div>
        ))}
      </section>
    </>
  );
}
