import { Panel, Title } from "@/components/ui";

const PATHS = {
  "Beginner · Market basics": [
    ["What a share is", "A share is a small piece of ownership in a company."],
    ["How a stock exchange works", "Buyers and sellers place orders through licensed brokers; the exchange matches them."],
    ["Risk and return", "Higher possible returns usually come with a bigger chance of loss. You can lose money."],
  ],
  "Intermediate · Reading the market": [
    ["Candlesticks", "Each candle shows the open, high, low and close for one period."],
    ["P/E ratio", "Share price divided by earnings per share."],
    ["Dividend yield", "Annual dividend per share divided by share price."],
  ],
  "Advanced · Building a portfolio": [
    ["Goals", "Decide what the money is for and when you need it."],
    ["Diversification", "Spreading money across holdings reduces the damage any one can do. It does not remove risk."],
    ["Bonds", "A bond is a loan to a government or company that usually pays interest and repays at maturity."],
  ],
};

export default function Academy() {
  return (
    <>
      <Title sub="Learn first, then invest">Market Academy</Title>
      <div className="grid">
        {Object.entries(PATHS).map(([name, lessons]) => (
          <Panel key={name} title={name}>
            {lessons.map(([t, d]) => <p key={t}><b>{t}.</b> {d}</p>)}
          </Panel>
        ))}
      </div>
    </>
  );
}
