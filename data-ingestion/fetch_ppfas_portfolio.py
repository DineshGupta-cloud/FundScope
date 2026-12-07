#!/usr/bin/env python3
"""PPFAS monthly portfolio ingestion from the official AMC disclosure page."""
import json, re, sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
import pandas as pd
import requests
from bs4 import BeautifulSoup

PAGE = "https://amc.ppfas.com/downloads/portfolio-disclosure/"
OUT = Path("frontend/public/data/ppfas-holdings.json")
MONTHS = {m.lower(): i for i, m in enumerate(
 ["January","February","March","April","May","June","July","August","September","October","November","December"], 1)}

def month_key(text):
    m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)[ _-]+(\\d{4})", text, re.I)
    return (int(m.group(2)), MONTHS[m.group(1).lower()]) if m else None

def discover(session):
    response = session.get(PAGE, timeout=45); response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        url = urljoin(PAGE, a["href"])
        if not re.search(r"\\.xlsx?(?:$|\\?)", url, re.I): continue
        context = " ".join([a.get_text(" ", strip=True), a.parent.get_text(" ", strip=True) if a.parent else "", url])
        key = month_key(context) or month_key(url)
        if key: links.append((key, url))
    if not links: raise RuntimeError("No dated Excel links found on official PPFAS disclosure page.")
    return sorted(links, reverse=True)[0][1]

def norm(v): return re.sub(r"[^a-z0-9%]+", " ", str(v).lower()).strip()
def find_col(cols, keys):
    return next((c for c in cols if any(k in norm(c) for k in keys)), None)

def parse(path, source):
    book = pd.ExcelFile(path); rows = []
    for sheet in book.sheet_names:
        raw = pd.read_excel(book, sheet_name=sheet, header=None)
        header = None
        for i in range(min(len(raw), 40)):
            vals = " ".join(norm(v) for v in raw.iloc[i].tolist())
            if "isin" in vals and any(k in vals for k in ("security", "instrument", "company", "name")):
                header = i; break
        if header is None: continue
        frame = raw.iloc[header+1:].copy()
        frame.columns = [str(v).strip() if pd.notna(v) else "col_"+str(i) for i,v in enumerate(raw.iloc[header].tolist())]
        cols = list(frame.columns)
        isin = find_col(cols, ("isin",)); name = find_col(cols, ("security name","instrument name","name of instrument","company name","name"))
        qty = find_col(cols, ("quantity","qty")); value = find_col(cols, ("market value","marketvalue","market val"))
        weight = find_col(cols, ("% to nav","% of nav","percentage to nav","nav %"))
        if not isin or not name: continue
        for _, r in frame.iterrows():
            code = str(r.get(isin,"")).strip().upper(); security = str(r.get(name,"")).strip()
            if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\\d", code) or not security or security.lower()=="nan": continue
            def num(c):
                if not c or pd.isna(r.get(c)): return None
                n = pd.to_numeric(str(r.get(c)).replace(",","").replace("%",""), errors="coerce")
                return None if pd.isna(n) else float(n)
            rows.append({"amc":"PPFAS Mutual Fund","schemeName":sheet.strip(),"securityName":security,
              "isin":code,"quantity":num(qty),"marketValue":num(value),"weightPercent":num(weight),
              "asOf":None,"sourceUrl":source,"sourcePage":PAGE})
    unique = {(x["schemeName"],x["isin"]):x for x in rows}
    if not unique: raise RuntimeError("No holding rows parsed; workbook layout may have changed. Existing data preserved.")
    return list(unique.values())

def main():
    s=requests.Session(); s.headers["User-Agent"]="FundScopeIndia/0.1 public research ingestion"
    try:
        url=discover(s); print("Selected:",url)
        r=s.get(url,timeout=90); r.raise_for_status()
        suffix=".xlsx" if ".xlsx" in url.lower() else ".xls"
        temp=Path("ppfas-source"+suffix); temp.write_bytes(r.content)
        rows=parse(temp,url)
        m=re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)[ _-]+(\\d{1,2})[, _-]+(\\d{4})",url,re.I)
        asof=datetime.strptime(" ".join(m.groups()),"%B %d %Y").date().isoformat() if m else None
        for x in rows: x["asOf"]=asof
        payload={"schemaVersion":1,"amc":"PPFAS Mutual Fund","asOf":asof,"sourcePage":PAGE,
          "sourceFile":url,"fetchedAt":datetime.utcnow().replace(microsecond=0).isoformat()+"Z",
          "recordCount":len(rows),"holdings":rows}
        OUT.parent.mkdir(parents=True,exist_ok=True)
        tmp=OUT.with_suffix(".tmp"); tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8"); tmp.replace(OUT)
        print("Published",len(rows),"records to",OUT); return 0
    except Exception as e:
        print("PPFAS ingestion failed:",e,file=sys.stderr); return 1
if __name__=="__main__": raise SystemExit(main())
