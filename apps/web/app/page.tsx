import Link from "next/link";
import { Icon } from "@/components/icons";

// A drawn illustration, not data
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
      <section className="hero">
        <div>
          <h1>See the market. Find your edge.</h1>
          <p>Learn how African and global markets work, and practise with virtual money before you risk real money.</p>
          <div className="row">
            <Link href="/login" className="button primary">Start paper trading</Link>
            <Link href="/markets" className="button ghost">Browse exchanges</Link>
          </div>
        </div>
        <figure>
          <svg viewBox="0 0 540 300" role="img" aria-label="Illustration of a rising candlestick chart">
            {[60, 120, 180, 240].map((y) => <line key={y} x1="0" x2="540" y1={y} y2={y} stroke="var(--line)" />)}
            {BARS.map((b) => (
              <g key={b.x} fill={b.up ? "var(--up)" : "var(--down)"}>
                <rect x={b.x + 3.4} y={b.top - b.wick} width="1.2" height={b.height + b.wick * 2} />
                <rect x={b.x} y={b.top} width="8" height={b.height} rx="1" />
              </g>
            ))}
            <path d="M12 286 C 170 270, 330 200, 520 40" fill="none" stroke="var(--gold-fill)" strokeWidth="3" />
            <path d="M494 42 L524 34 L518 66" fill="none" stroke="var(--gold-fill)" strokeWidth="3" />
          </svg>
          <figcaption>Illustration, not market data</figcaption>
        </figure>
      </section>
      <section className="features">
        {FEATURES.map(([icon, title, text]) => (
          <div key={title}><Icon name={icon} /><h2>{title}</h2><p>{text}</p></div>
        ))}
      </section>
    </>
  );
}
