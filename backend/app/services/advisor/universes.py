"""Curated NSE universes, ETFs and company-name aliases.

Baskets are liquid large/mid caps per sector, used as research universes -
not recommendations in themselves. Any ticker that Yahoo no longer serves is
simply skipped by the research layer, so a stale entry degrades gracefully.
"""

SECTORS: dict[str, dict] = {
    "it": {
        "label": "IT services",
        "etf": "ITBEES.NS",
        "index": "^CNXIT",
        "symbols": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS", "LTIM.NS",
                    "PERSISTENT.NS", "COFORGE.NS", "MPHASIS.NS", "LTTS.NS", "OFSS.NS", "KPITTECH.NS"],
    },
    "bank": {
        "label": "Banking",
        "etf": "BANKBEES.NS",
        "index": "^NSEBANK",
        "symbols": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS",
                    "INDUSINDBK.NS", "BANKBARODA.NS", "PNB.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS", "AUBANK.NS"],
    },
    "pharma": {
        "label": "Pharma & healthcare",
        "etf": "PHARMABEES.NS",
        "index": None,
        "symbols": ["SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS", "LUPIN.NS",
                    "ZYDUSLIFE.NS", "TORNTPHARM.NS", "AUROPHARMA.NS", "APOLLOHOSP.NS", "MANKIND.NS"],
    },
    "auto": {
        "label": "Automobiles",
        "etf": "AUTOBEES.NS",
        "index": None,
        "symbols": ["MARUTI.NS", "TMPV.NS", "TMCV.NS", "BAJAJ-AUTO.NS", "EICHERMOT.NS",
                    "HEROMOTOCO.NS", "TVSMOTOR.NS", "ASHOKLEY.NS", "BHARATFORG.NS", "MOTHERSON.NS"],
    },
    "fmcg": {
        "label": "FMCG & consumer",
        "etf": None,
        "index": None,
        "symbols": ["HINDUNILVR.NS", "ITC.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS",
                    "GODREJCP.NS", "MARICO.NS", "TATACONSUM.NS", "COLPAL.NS", "VBL.NS"],
    },
    "energy": {
        "label": "Energy, oil & power",
        "etf": None,
        "index": None,
        "symbols": ["RELIANCE.NS", "ONGC.NS", "NTPC.NS", "POWERGRID.NS", "COALINDIA.NS",
                    "BPCL.NS", "IOC.NS", "TATAPOWER.NS", "ADANIGREEN.NS", "GAIL.NS"],
    },
    "metal": {
        "label": "Metals & mining",
        "etf": None,
        "index": None,
        "symbols": ["TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "VEDL.NS", "SAIL.NS",
                    "NMDC.NS", "JINDALSTEL.NS", "NATIONALUM.NS"],
    },
    "defence": {
        "label": "Defence",
        "etf": None,
        "index": None,
        "symbols": ["HAL.NS", "BEL.NS", "BDL.NS", "MAZDOCK.NS", "COCHINSHIP.NS", "BEML.NS", "DATAPATTNS.NS"],
    },
    "finance": {
        "label": "Financial services (NBFC & insurance)",
        "etf": None,
        "index": None,
        "symbols": ["BAJFINANCE.NS", "BAJAJFINSV.NS", "HDFCLIFE.NS", "SBILIFE.NS", "ICICIPRULI.NS",
                    "CHOLAFIN.NS", "SHRIRAMFIN.NS", "MUTHOOTFIN.NS", "LICI.NS"],
    },
    "infra": {
        "label": "Infrastructure & capital goods",
        "etf": "INFRABEES.NS",
        "index": None,
        "symbols": ["LT.NS", "ULTRACEMCO.NS", "GRASIM.NS", "SIEMENS.NS", "ABB.NS",
                    "ADANIPORTS.NS", "DLF.NS", "BHEL.NS", "CGPOWER.NS"],
    },
}

# Broad large-cap core: used for open-ended "what should I buy" questions
# and the daily briefing.
CORE = ["RELIANCE.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "TCS.NS", "BHARTIARTL.NS",
        "ITC.NS", "LT.NS", "SBIN.NS", "HINDUNILVR.NS", "BAJFINANCE.NS", "KOTAKBANK.NS",
        "AXISBANK.NS", "MARUTI.NS", "SUNPHARMA.NS", "TITAN.NS", "ULTRACEMCO.NS",
        "NTPC.NS", "HCLTECH.NS"]

ETFS = {
    "core": "NIFTYBEES.NS",      # Nifty 50 index ETF
    "next50": "JUNIORBEES.NS",   # Nifty Next 50 ETF
    "gold": "GOLDBEES.NS",
    "liquid": "LIQUIDBEES.NS",
}

MARKET_DASHBOARD = [
    ("Nifty 50", "^NSEI"),
    ("Sensex", "^BSESN"),
    ("Nifty Bank", "^NSEBANK"),
    ("Nifty IT", "^CNXIT"),
    ("USD/INR", "USDINR=X"),
    ("Brent crude", "BZ=F"),
    ("Gold", "GC=F"),
    ("Bitcoin", "BTC-USD"),
]

SECTOR_KEYWORDS: dict[str, tuple[str, ...]] = {
    "it": ("it stock", "it stocks", "it sector", "it share", "it shares", "it compan", "it services",
           "information technology", "tech stock", "tech stocks", "technology", "software", "it space",
           "it name", "it pick"),
    "bank": ("bank", "banking", "psu bank", "private bank", "lender"),
    "pharma": ("pharma", "healthcare", "hospital", "drug"),
    "auto": ("auto", "automobile", "car maker", "carmaker", "two-wheeler", "two wheeler", "ev stock", "vehicle"),
    "fmcg": ("fmcg", "consumer", "consumption"),
    "energy": ("energy", "oil", "power", "renewable", "gas", "utilities", "green energy"),
    "metal": ("metal", "steel", "mining", "aluminium", "aluminum"),
    "defence": ("defence", "defense"),
    "finance": ("nbfc", "insurance", "financial services", "fintech"),
    "infra": ("infra", "infrastructure", "capital goods", "cement", "construction", "real estate", "realty"),
}

# Common names -> NSE tickers (lower-case keys).
ALIASES: dict[str, str] = {
    "tcs": "TCS.NS", "tata consultancy": "TCS.NS",
    "infosys": "INFY.NS", "infy": "INFY.NS",
    "hcl": "HCLTECH.NS", "hcl tech": "HCLTECH.NS", "hcltech": "HCLTECH.NS",
    "wipro": "WIPRO.NS", "tech mahindra": "TECHM.NS", "techm": "TECHM.NS",
    "ltimindtree": "LTIM.NS", "lti mindtree": "LTIM.NS", "persistent": "PERSISTENT.NS",
    "coforge": "COFORGE.NS", "mphasis": "MPHASIS.NS", "kpit": "KPITTECH.NS",
    "reliance": "RELIANCE.NS", "ril": "RELIANCE.NS",
    "hdfc bank": "HDFCBANK.NS", "hdfcbank": "HDFCBANK.NS", "icici bank": "ICICIBANK.NS", "icici": "ICICIBANK.NS",
    "sbi": "SBIN.NS", "state bank": "SBIN.NS", "kotak": "KOTAKBANK.NS", "axis bank": "AXISBANK.NS",
    "indusind": "INDUSINDBK.NS", "bank of baroda": "BANKBARODA.NS", "pnb": "PNB.NS",
    "bajaj finance": "BAJFINANCE.NS", "bajaj finserv": "BAJAJFINSV.NS", "lic": "LICI.NS",
    "itc": "ITC.NS", "hul": "HINDUNILVR.NS", "hindustan unilever": "HINDUNILVR.NS", "nestle": "NESTLEIND.NS",
    "britannia": "BRITANNIA.NS", "dabur": "DABUR.NS", "tata consumer": "TATACONSUM.NS",
    "l&t": "LT.NS", "larsen": "LT.NS", "larsen and toubro": "LT.NS", "ultratech": "ULTRACEMCO.NS",
    "airtel": "BHARTIARTL.NS", "bharti airtel": "BHARTIARTL.NS", "jio financial": "JIOFIN.NS",
    "maruti": "MARUTI.NS", "tata motors": "TMPV.NS", "tmpv": "TMPV.NS", "tata motors passenger": "TMPV.NS",
    "tata motors cv": "TMCV.NS", "tata commercial vehicles": "TMCV.NS", "tmcv": "TMCV.NS",
    "kotak bank": "KOTAKBANK.NS", "kotak mahindra": "KOTAKBANK.NS", "trent": "TRENT.NS", "dixon": "DIXON.NS",
    "polycab": "POLYCAB.NS", "pidilite": "PIDILITIND.NS", "havells": "HAVELLS.NS", "suzlon": "SUZLON.NS",
    "yes bank": "YESBANK.NS", "idfc first": "IDFCFIRSTB.NS", "irfc": "IRFC.NS", "rvnl": "RVNL.NS",
    "nykaa": "NYKAA.NS", "adani power": "ADANIPOWER.NS", "jsw energy": "JSWENERGY.NS", "bhel": "BHEL.NS",
    "hdfc life": "HDFCLIFE.NS", "sbi life": "SBILIFE.NS", "shriram finance": "SHRIRAMFIN.NS",
    "ashok leyland": "ASHOKLEY.NS", "bharat forge": "BHARATFORG.NS", "cochin shipyard": "COCHINSHIP.NS",
    "bharat dynamics": "BDL.NS", "data patterns": "DATAPATTNS.NS", "colgate": "COLPAL.NS", "marico": "MARICO.NS",
    "godrej consumer": "GODREJCP.NS", "varun beverages": "VBL.NS", "hero": "HEROMOTOCO.NS", "bpcl": "BPCL.NS",
    "indian oil": "IOC.NS", "gail": "GAIL.NS", "sail": "SAIL.NS", "nmdc": "NMDC.NS", "grasim": "GRASIM.NS",
    "siemens": "SIEMENS.NS", "dlf": "DLF.NS", "jio": "JIOFIN.NS", "torrent pharma": "TORNTPHARM.NS",
    "zydus": "ZYDUSLIFE.NS", "mankind": "MANKIND.NS", "federal bank": "FEDERALBNK.NS", "au bank": "AUBANK.NS",
    "cholamandalam": "CHOLAFIN.NS", "muthoot": "MUTHOOTFIN.NS", "cg power": "CGPOWER.NS", "abb": "ABB.NS",
    "bajaj auto": "BAJAJ-AUTO.NS", "eicher": "EICHERMOT.NS", "hero motocorp": "HEROMOTOCO.NS", "tvs": "TVSMOTOR.NS",
    "sun pharma": "SUNPHARMA.NS", "dr reddy": "DRREDDY.NS", "cipla": "CIPLA.NS", "divis": "DIVISLAB.NS",
    "lupin": "LUPIN.NS", "apollo hospitals": "APOLLOHOSP.NS",
    "tata steel": "TATASTEEL.NS", "jsw steel": "JSWSTEEL.NS", "hindalco": "HINDALCO.NS", "vedanta": "VEDL.NS",
    "ongc": "ONGC.NS", "ntpc": "NTPC.NS", "power grid": "POWERGRID.NS", "coal india": "COALINDIA.NS",
    "tata power": "TATAPOWER.NS", "adani green": "ADANIGREEN.NS", "adani enterprises": "ADANIENT.NS",
    "adani ports": "ADANIPORTS.NS", "hal": "HAL.NS", "hindustan aeronautics": "HAL.NS",
    "bel": "BEL.NS", "bharat electronics": "BEL.NS", "mazagon": "MAZDOCK.NS",
    "titan": "TITAN.NS", "asian paints": "ASIANPAINT.NS", "zomato": "ETERNAL.NS", "eternal": "ETERNAL.NS",
    "dmart": "DMART.NS", "avenue supermarts": "DMART.NS", "irctc": "IRCTC.NS", "paytm": "PAYTM.NS",
    "nifty": "^NSEI", "nifty 50": "^NSEI", "sensex": "^BSESN", "bank nifty": "^NSEBANK", "nifty bank": "^NSEBANK",
    "bitcoin": "BTC-USD", "btc": "BTC-USD", "ethereum": "ETH-USD", "gold": "GOLDBEES.NS",
    "apple": "AAPL", "microsoft": "MSFT", "nvidia": "NVDA", "google": "GOOGL", "alphabet": "GOOGL",
    "amazon": "AMZN", "tesla": "TSLA", "meta": "META",
}

NAMES = {
    "TCS.NS": "TCS", "INFY.NS": "Infosys", "HCLTECH.NS": "HCL Technologies", "WIPRO.NS": "Wipro",
    "TECHM.NS": "Tech Mahindra", "LTIM.NS": "LTIMindtree", "PERSISTENT.NS": "Persistent Systems",
    "COFORGE.NS": "Coforge", "MPHASIS.NS": "Mphasis", "LTTS.NS": "L&T Technology Services",
    "OFSS.NS": "Oracle Financial Services", "KPITTECH.NS": "KPIT Technologies",
    "HDFCBANK.NS": "HDFC Bank", "ICICIBANK.NS": "ICICI Bank", "SBIN.NS": "State Bank of India",
    "KOTAKBANK.NS": "Kotak Mahindra Bank", "AXISBANK.NS": "Axis Bank", "INDUSINDBK.NS": "IndusInd Bank",
    "BANKBARODA.NS": "Bank of Baroda", "PNB.NS": "Punjab National Bank", "FEDERALBNK.NS": "Federal Bank",
    "IDFCFIRSTB.NS": "IDFC First Bank", "AUBANK.NS": "AU Small Finance Bank",
    "SUNPHARMA.NS": "Sun Pharma", "DRREDDY.NS": "Dr. Reddy's", "CIPLA.NS": "Cipla", "DIVISLAB.NS": "Divi's Labs",
    "LUPIN.NS": "Lupin", "ZYDUSLIFE.NS": "Zydus Lifesciences", "TORNTPHARM.NS": "Torrent Pharma",
    "AUROPHARMA.NS": "Aurobindo Pharma", "APOLLOHOSP.NS": "Apollo Hospitals", "MANKIND.NS": "Mankind Pharma",
    "MARUTI.NS": "Maruti Suzuki", "TMPV.NS": "Tata Motors Passenger Vehicles", "TMCV.NS": "Tata Motors (commercial vehicles)", "BAJAJ-AUTO.NS": "Bajaj Auto",
    "EICHERMOT.NS": "Eicher Motors", "HEROMOTOCO.NS": "Hero MotoCorp", "TVSMOTOR.NS": "TVS Motor",
    "ASHOKLEY.NS": "Ashok Leyland", "BHARATFORG.NS": "Bharat Forge", "MOTHERSON.NS": "Samvardhana Motherson",
    "HINDUNILVR.NS": "Hindustan Unilever", "ITC.NS": "ITC", "NESTLEIND.NS": "Nestle India",
    "BRITANNIA.NS": "Britannia", "DABUR.NS": "Dabur", "GODREJCP.NS": "Godrej Consumer", "MARICO.NS": "Marico",
    "TATACONSUM.NS": "Tata Consumer", "COLPAL.NS": "Colgate-Palmolive India", "VBL.NS": "Varun Beverages",
    "RELIANCE.NS": "Reliance Industries", "ONGC.NS": "ONGC", "NTPC.NS": "NTPC", "POWERGRID.NS": "Power Grid",
    "COALINDIA.NS": "Coal India", "BPCL.NS": "BPCL", "IOC.NS": "Indian Oil", "TATAPOWER.NS": "Tata Power",
    "ADANIGREEN.NS": "Adani Green", "GAIL.NS": "GAIL",
    "TATASTEEL.NS": "Tata Steel", "JSWSTEEL.NS": "JSW Steel", "HINDALCO.NS": "Hindalco", "VEDL.NS": "Vedanta",
    "SAIL.NS": "SAIL", "NMDC.NS": "NMDC", "JINDALSTEL.NS": "Jindal Steel", "NATIONALUM.NS": "NALCO",
    "HAL.NS": "Hindustan Aeronautics", "BEL.NS": "Bharat Electronics", "BDL.NS": "Bharat Dynamics",
    "MAZDOCK.NS": "Mazagon Dock", "COCHINSHIP.NS": "Cochin Shipyard", "BEML.NS": "BEML",
    "DATAPATTNS.NS": "Data Patterns",
    "BAJFINANCE.NS": "Bajaj Finance", "BAJAJFINSV.NS": "Bajaj Finserv", "HDFCLIFE.NS": "HDFC Life",
    "SBILIFE.NS": "SBI Life", "ICICIPRULI.NS": "ICICI Prudential Life", "CHOLAFIN.NS": "Cholamandalam Finance",
    "SHRIRAMFIN.NS": "Shriram Finance", "MUTHOOTFIN.NS": "Muthoot Finance", "LICI.NS": "LIC",
    "LT.NS": "Larsen & Toubro", "ULTRACEMCO.NS": "UltraTech Cement", "GRASIM.NS": "Grasim", "SIEMENS.NS": "Siemens",
    "ABB.NS": "ABB India", "ADANIPORTS.NS": "Adani Ports", "DLF.NS": "DLF", "BHEL.NS": "BHEL",
    "CGPOWER.NS": "CG Power", "BHARTIARTL.NS": "Bharti Airtel", "TITAN.NS": "Titan", "ASIANPAINT.NS": "Asian Paints",
    "ETERNAL.NS": "Eternal (Zomato)", "DMART.NS": "DMart", "IRCTC.NS": "IRCTC", "PAYTM.NS": "Paytm",
    "JIOFIN.NS": "Jio Financial", "ADANIENT.NS": "Adani Enterprises", "TRENT.NS": "Trent", "DIXON.NS": "Dixon Technologies",
    "POLYCAB.NS": "Polycab", "PIDILITIND.NS": "Pidilite", "HAVELLS.NS": "Havells", "SUZLON.NS": "Suzlon Energy",
    "YESBANK.NS": "Yes Bank", "IRFC.NS": "IRFC", "RVNL.NS": "RVNL", "NYKAA.NS": "Nykaa", "ADANIPOWER.NS": "Adani Power",
    "JSWENERGY.NS": "JSW Energy",
    "NIFTYBEES.NS": "Nifty 50 ETF", "JUNIORBEES.NS": "Nifty Next 50 ETF", "GOLDBEES.NS": "Gold ETF",
    "LIQUIDBEES.NS": "Liquid ETF", "ITBEES.NS": "Nifty IT ETF", "BANKBEES.NS": "Bank Nifty ETF",
    "PHARMABEES.NS": "Nifty Pharma ETF", "AUTOBEES.NS": "Nifty Auto ETF", "INFRABEES.NS": "Nifty Infra ETF",
    "^NSEI": "Nifty 50", "^BSESN": "Sensex", "^NSEBANK": "Nifty Bank", "^CNXIT": "Nifty IT",
    "BTC-USD": "Bitcoin", "ETH-USD": "Ethereum", "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia",
    "GOOGL": "Alphabet", "AMZN": "Amazon", "TSLA": "Tesla", "META": "Meta",
}


def display_name(symbol: str) -> str:
    return NAMES.get(symbol, symbol.replace(".NS", "").replace(".BO", ""))
