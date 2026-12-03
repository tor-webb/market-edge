"""Reference data only: names and identifiers. No prices, volumes or statuses are invented."""
from decimal import Decimal

from sqlalchemy import select

from .db import SessionLocal
from .models import Exchange, Instrument, Token

# code (internal, not a MIC), name, country, region, currency, timezone
EXCHANGES = [
    ("NSE-KE", "Nairobi Securities Exchange", "Kenya", "East Africa", "KES", "Africa/Nairobi"),
    ("USE", "Uganda Securities Exchange", "Uganda", "East Africa", "UGX", "Africa/Kampala"),
    ("DSE", "Dar es Salaam Stock Exchange", "Tanzania", "East Africa", "TZS", "Africa/Dar_es_Salaam"),
    ("RSE", "Rwanda Stock Exchange", "Rwanda", "East Africa", "RWF", "Africa/Kigali"),
    ("ESX", "Ethiopian Securities Exchange", "Ethiopia", "East Africa", "ETB", "Africa/Addis_Ababa"),
    ("JSE", "Johannesburg Stock Exchange", "South Africa", "Southern Africa", "ZAR", "Africa/Johannesburg"),
    ("BSE-BW", "Botswana Stock Exchange", "Botswana", "Southern Africa", "BWP", "Africa/Gaborone"),
    ("NSX", "Namibia Securities Exchange", "Namibia", "Southern Africa", "NAD", "Africa/Windhoek"),
    ("LUSE", "Lusaka Securities Exchange", "Zambia", "Southern Africa", "ZMW", "Africa/Lusaka"),
    ("ZSE", "Zimbabwe Stock Exchange", "Zimbabwe", "Southern Africa", "ZWG", "Africa/Harare"),
    ("MSE-MW", "Malawi Stock Exchange", "Malawi", "Southern Africa", "MWK", "Africa/Blantyre"),
    ("BVM", "Mozambique Stock Exchange", "Mozambique", "Southern Africa", "MZN", "Africa/Maputo"),
    ("ESE", "Eswatini Stock Exchange", "Eswatini", "Southern Africa", "SZL", "Africa/Mbabane"),
    ("NGX", "Nigerian Exchange", "Nigeria", "West Africa", "NGN", "Africa/Lagos"),
    ("GSE", "Ghana Stock Exchange", "Ghana", "West Africa", "GHS", "Africa/Accra"),
    ("BRVM", "Bourse Régionale des Valeurs Mobilières", "WAEMU", "West Africa", "XOF", "Africa/Abidjan"),
    ("BVC-CV", "Cape Verde Stock Exchange", "Cabo Verde", "West Africa", "CVE", "Atlantic/Cape_Verde"),
    ("EGX", "Egyptian Exchange", "Egypt", "North Africa", "EGP", "Africa/Cairo"),
    ("CSE-MA", "Casablanca Stock Exchange", "Morocco", "North Africa", "MAD", "Africa/Casablanca"),
    ("BVMT", "Tunis Stock Exchange", "Tunisia", "North Africa", "TND", "Africa/Tunis"),
    ("LSM", "Libyan Stock Market", "Libya", "North Africa", "LYD", "Africa/Tripoli"),
    ("SGBV", "Algiers Stock Exchange", "Algeria", "North Africa", "DZD", "Africa/Algiers"),
    ("BVMAC", "BVMAC", "CEMAC", "Central Africa", "XAF", "Africa/Douala"),
    ("SEM", "Stock Exchange of Mauritius", "Mauritius", "Indian Ocean", "MUR", "Indian/Mauritius"),
    ("MERJ", "Seychelles Securities Exchange (MERJ)", "Seychelles", "Indian Ocean", "SCR", "Indian/Mahe"),
    ("NYSE", "New York Stock Exchange", "United States", "International", "USD", "America/New_York"),
    ("NASDAQ", "Nasdaq", "United States", "International", "USD", "America/New_York"),
    ("LSE", "London Stock Exchange", "United Kingdom", "International", "GBP", "Europe/London"),
    ("EURONEXT", "Euronext", "Europe", "International", "EUR", "Europe/Paris"),
    ("TSX", "Toronto Stock Exchange", "Canada", "International", "CAD", "America/Toronto"),
    ("ASX", "Australian Securities Exchange", "Australia", "International", "AUD", "Australia/Sydney"),
    ("TSE", "Tokyo Stock Exchange", "Japan", "International", "JPY", "Asia/Tokyo"),
    ("HKEX", "Hong Kong Exchanges", "Hong Kong", "International", "HKD", "Asia/Hong_Kong"),
    ("SGX", "Singapore Exchange", "Singapore", "International", "SGD", "Asia/Singapore"),
]

# asset class, symbol, name, currency, exchange
INSTRUMENTS = [
    ("equity", "SCOM", "Safaricom", "KES", "NSE-KE"),
    ("equity", "EQTY", "Equity Group Holdings", "KES", "NSE-KE"),
    ("equity", "KCB", "KCB Group", "KES", "NSE-KE"),
    ("equity", "DANGCEM", "Dangote Cement", "NGN", "NGX"),
    ("equity", "MTNN", "MTN Nigeria", "NGN", "NGX"),
    ("equity", "AAPL", "Apple", "USD", "NASDAQ"),
    ("equity", "MSFT", "Microsoft", "USD", "NASDAQ"),
    ("etf", "SPY", "SPDR S&P 500 ETF Trust", "USD", None),
    ("forex", "EUR/USD", "Euro / US dollar", "USD", None),
    ("forex", "GBP/USD", "Pound sterling / US dollar", "USD", None),
    ("forex", "USD/JPY", "US dollar / Japanese yen", "JPY", None),
    ("forex", "USD/KES", "US dollar / Kenyan shilling", "KES", None),
    ("forex", "USD/ZAR", "US dollar / South African rand", "ZAR", None),
    ("forex", "USD/NGN", "US dollar / Nigerian naira", "NGN", None),
    ("crypto", "BTC/USD", "Bitcoin", "USD", None),
    ("crypto", "ETH/USD", "Ether", "USD", None),
    ("commodity", "XAU", "Gold, spot, per troy ounce", "USD", None),
    ("commodity", "XAG", "Silver, spot, per troy ounce", "USD", None),
]


def seed():
    with SessionLocal() as db:
        for code, name, country, region, currency, tz in EXCHANGES:
            if not db.get(Exchange, code):
                db.add(Exchange(code=code, name=name, country=country, region=region,
                                currency=currency, timezone=tz))
        db.flush()
        for asset_class, symbol, name, currency, exchange in INSTRUMENTS:
            if not db.scalars(select(Instrument).where(Instrument.symbol == symbol,
                                                       Instrument.owner_id.is_(None))).first():
                db.add(Instrument(asset_class=asset_class, symbol=symbol, name=name, currency=currency,
                                  exchange_code=exchange, price_multiplier=Decimal("1")))
        if not db.scalars(select(Token.id).where(Token.symbol == "MEDGE")).first():
            db.add(Token(symbol="MEDGE", name="Market Edge demo token", supply=Decimal("0"),
                         staking_rate=Decimal("0.08"), creator_id=None))
        db.commit()


if __name__ == "__main__":
    seed()
