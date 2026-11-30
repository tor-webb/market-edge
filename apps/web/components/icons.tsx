const PATHS: Record<string, string> = {
  dashboard: "M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z",
  markets: "M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM20 20l-4-4",
  star: "M12 4l2.4 5 5.6.8-4 3.9 1 5.5-5-2.7-5 2.7 1-5.5-4-3.9 5.6-.8z",
  chart: "M7 4v3M7 17v3M5 7h4v10H5zM17 2v4M17 14v5M15 6h4v8h-4z",
  trade: "M4 8h14l-4-4M20 16H6l4 4",
  futures: "M5 5h14v15H5zM5 10h14M9 3v4M15 3v4M9 15l2 2 4-4",
  bots: "M5 9h14v11H5zM12 5v4M12 4h.01M9 14h.01M15 14h.01M2 13v4M22 13v4",
  wallet: "M3 7h16v13H3zM3 7l12-3v3M15 12h6v4h-6z",
  launch: "M12 3c4 3 5 8 3 13H9C7 11 8 6 12 3zM12 8v3M9 16l-3 4M15 16l3 4",
  stake: "M5 6c0-4 14-4 14 0s-14 4-14 0v12c0 4 14 4 14 0V6M5 12c0 4 14 4 14 0",
  research: "M5 3h10l4 4v14H5zM8 12h8M8 16h8M8 8h4",
  news: "M4 5h13v14H4zM17 9h3v8a2 2 0 01-3 2M7 9h7M7 13h7M7 16h4",
  academy: "M2 9l10-5 10 5-10 5zM6 11v5c3 3 9 3 12 0v-5",
  assistant: "M4 5h16v11H9l-5 4zM9 10h.01M12 10h.01M15 10h.01",
  account: "M12 4a4 4 0 100 8 4 4 0 000-8zM4 21c1-5 15-5 16 0",
  identity: "M3 5h18v14H3zM8 9a2 2 0 100 4 2 2 0 000-4zM5 17c1-3 5-3 6 0M14 10h4M14 14h4",
  admin: "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zM9 12l2 2 4-4",
  menu: "M4 6h16M4 12h16M4 18h16",
  theme: "M12 3a9 9 0 109 9 7 7 0 01-9-9z",
};

export function Icon({ name }: { name: string }) {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
  );
}

export function Logo() {
  return (
    <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
      <path d="M3 29V20h5v9zM11 29V15h5v14zM19 29V10h5v19z" fill="var(--gold-fill)" />
      <path d="M3 16L25 4M18 3.5l8-.5-3 7.5" stroke="var(--gold-fill)" strokeWidth="2.4" fill="none" />
    </svg>
  );
}

export function Spark({ values, up, width = 96, height = 28 }: { values: number[]; up: boolean; width?: number; height?: number }) {
  const min = Math.min(...values), span = Math.max(...values) - min || 1;
  const points = values.map((v, i) => `${(i / (values.length - 1)) * width},${height - 2 - ((v - min) / span) * (height - 4)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} preserveAspectRatio="none" aria-hidden="true">
      <polyline points={points} fill="none" stroke={up ? "var(--up)" : "var(--down)"} strokeWidth="1.5" />
    </svg>
  );
}
