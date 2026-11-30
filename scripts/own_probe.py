#!/usr/bin/env python3
"""Own-indicator search: can each data source be reached from here? Reads no outcomes. Writes research/own/probe.json."""
import io, json, os, pathlib, sys, time, urllib.parse, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA_SEC = os.environ.get("SEC_USER_AGENT") or "AFMX risk-ledger AFMX.risk@gmail.com"
FR = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FRENCH = ["49_Industry_Portfolios_daily", "Portfolios_Formed_on_ME_Daily", "10_Portfolios_Prior_12_2_Daily", "25_Portfolios_5x5_Daily",
          "F-F_Momentum_Factor_daily", "F-F_Research_Data_5_Factors_2x3_daily", "Portfolios_Formed_on_BE-ME_Daily",
          "F-F_ST_Reversal_Factor_daily", "F-F_LT_Reversal_Factor_daily", "Portfolios_Formed_on_BETA", "25_Portfolios_ME_BETA_5x5_daily",
          "Portfolios_Formed_on_VAR", "Portfolios_Formed_on_RESVAR", "Portfolios_Formed_on_NI", "Portfolios_Formed_on_OP_Daily",
          "Portfolios_Formed_on_INV_Daily", "Portfolios_Formed_on_E-P", "Portfolios_Formed_on_D-P", "Developed_3_Factors_Daily",
          "Europe_3_Factors_Daily", "Japan_3_Factors_Daily", "Asia_Pacific_ex_Japan_3_Factors_Daily", "North_America_3_Factors_Daily",
          "Emerging_5_Factors", "Developed_ex_US_3_Factors_Daily", "6_Portfolios_2x3_daily", "100_Portfolios_10x10_Daily"]
FRED = """VXVCLS VXNCLS GVZCLS OVXCLS VXEEMCLS RVXCLS T10Y2Y DGS2 DGS10 DFII10 THREEFYTP10 AAA10Y BAA10Y BAAFFM TEDRATE CPFF DCPF3M SOFR
DTWEXBGS DTWEXM DEXJPUS DEXCHUS DEXUSEU DCOILWTICO DCOILBRENTEU PCOPPUSDM UMCSENT NFCIRISK NFCICREDIT NFCILEVERAGE NFCINONFINLEVERAGE
QUSPAM770A QJPPAM770A QCNPAM770A QXMPAM770A QDEPAM770A QGBPAM770A QKRPAM770A QUSR628BIS QJPR628BIS QCNR628BIS QXMR628BIS
CRDQUSAPABIS CRDQJPAPABIS CRDQCNAPABIS CRDQXMAPABIS QUSHAM770A QUSNAM770A
SPASTT01USM661N SPASTT01JPM661N SPASTT01DEM661N SPASTT01CNM661N SPASTT01KRM661N SPASTT01GBM661N SPASTT01FRM661N SPASTT01EZM661N
EMVOVERALLEMV EMVMACROBUS EMVFINCRISES EMVMACROINTEREST EMVTRADEPOLEMV WUIGLOBALWEIGHTAVG WUIUSA WUICHN WUIJPN
USALOLITONOSTSAM CHNLOLITONOSTSAM JPNLOLITONOSTSAM DEULOLITONOSTSAM G7LOLITONOSTSAM OECDLOLITONOSTSAM
IRLTLT01ITM156N IRLTLT01DEM156N IRLTLT01JPM156N IRLTLT01ESM156N BOGZ1FL663067003Q NCBEILQ027S BOGZ1LM153064105Q BOGZ1FL894090005Q
WILL5000PR WILL5000INDFC NASDAQCOM DJIA M1SL TOTBKCR BUSLOANS DRTSCILM STLFSI4 KCFSI ANFCI CFNAI CFNAIDIFF USEPUINDXD
BAMLH0A0HYM2 BAMLC0A0CM BAMLH0A3HYC BAMLEMCBPIOAS DPRIME MORTGAGE30US CSUSHPINSA ICSA PERMIT T5YIFR T10YIE VIXCLS VXOCLS VXDCLS
XTEXVA01KRM667S XTEXVA01CNM667S XTEXVA01JPM667S LRHUTTTTUSM156S PSAVERT TDSP CDSP MDSP FODSP""".split()
YAHOO = """^SKEW ^VVIX ^VIX3M ^VIX9D ^VIX6M ^VIX1Y ^MOVE ^COR3M ^COR1M ^PUT ^BXM ^VXN ^RVX ^GVZ ^OVX ^VXEEM ^TNX ^IRX ^TYX ^FVX
GC=F HG=F CL=F SI=F HYG LQD IEF TLT SHY JNK EMB BKLN XLY XLP XLU XLF XLK XLE XLI XLV XLB XLRE XLC KBE KRE IWM SPY QQQ RSP MDY DIA
EEM EFA FXI EWJ EWG EWU EWY EWZ EWT VGK SPHB SPLV MTUM USMV QUAL BTC-USD ETH-USD AUDJPY=X JPY=X CNY=X EURUSD=X DX-Y.NYB
^GSPC ^IXIC ^RUT ^DJI ^NYA ^W5000 ^SP500EW ^BVSP ^MXX ^TWII ^STI ^JKSE ^KLSE ^NZ50 ^IBEX ^AEX ^OMX ^ATX ^BFX ^TA125.TA ^MERV 000001.SS 399001.SZ
^NSEI ^STOXX50E ^STOXX FTSEMIB.MI ^OSEAX ^OMXC25 PSI20.LS ^SET.BK ^IPSA ^TASI.SR ^N225 ^FTSE ^GDAXI ^FCHI ^HSI ^KS11 ^AXJO ^GSPTSE ^BSESN ^SSMI
^HSCE ^TPX ^KQ11 ^CASE30 ^JN0U.JO ^XU100 IMOEX.ME ^BUK100P ^FTMC ^MDAXI ^SOX ^NBI ^DJT ^DJU ^XAU ^HUI""".split()
URLS = {
 "ofr_fsi": "https://www.financialresearch.gov/financial-stress-index/data/fsi.csv",
 "ecb_ciss_all": "https://data-api.ecb.europa.eu/service/data/CISS?format=csvdata&lastNObservations=1",
 "sec_form_idx_1993": "https://www.sec.gov/Archives/edgar/full-index/1993/QTR1/form.gz",
 "sec_form_idx_2024": "https://www.sec.gov/Archives/edgar/full-index/2024/QTR1/form.gz",
 "sec_daily_idx": "https://www.sec.gov/Archives/edgar/daily-index/2024/QTR1/index.json",
 "sffed_news_sentiment": "https://www.frbsf.org/wp-content/uploads/news_sentiment_data.xlsx",
 "shiller_yale": "http://www.econ.yale.edu/~shiller/data/ie_data.xls",
 "cftc_1986": "https://www.cftc.gov/files/dea/history/deacot1986.zip",
 "cftc_2024": "https://www.cftc.gov/files/dea/history/deacot2024.zip",
 "cftc_tff_2024": "https://www.cftc.gov/files/dea/history/fut_fin_txt_2024.zip",
 "aaii": "https://www.aaii.com/files/surveys/sentiment.xls",
 "naaim_page": "https://www.naaim.org/programs/naaim-exposure-index/",
 "wurgler_page": "https://pages.stern.nyu.edu/~jwurgler/",
 "ritter_page": "https://site.warrington.ufl.edu/ritter/ipo-data/",
 "cboe_skew": "https://cdn.cboe.com/api/global/us_indices/daily_prices/SKEW_History.csv",
 "cboe_vvix": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VVIX_History.csv",
 "cboe_vix3m": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv",
 "cboe_vix9d": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX9D_History.csv",
 "cboe_cor3m": "https://cdn.cboe.com/api/global/us_indices/daily_prices/COR3M_History.csv",
 "cboe_put": "https://cdn.cboe.com/api/global/us_indices/daily_prices/PUT_History.csv",
 "cboe_vix": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
 "cboe_totalpc": "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/totalpc.csv",
 "cboe_equitypc": "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/equitypc.csv",
 "cboe_indexpc": "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/indexpc.csv",
 "bis_total_credit": "https://data.bis.org/static/bulk/WS_TC_csv_flat.zip",
 "bis_credit_gap": "https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_flat.zip",
 "bis_dsr": "https://data.bis.org/static/bulk/WS_DSR_csv_flat.zip",
 "bis_property": "https://data.bis.org/static/bulk/WS_SPP_csv_flat.zip",
 "jst_macrohistory": "https://www.macrohistory.net/app/download/9834512569/JSTdatasetR6.xlsx",
 "nyfed_cmdi_page": "https://www.newyorkfed.org/research/policy/cmdi",
 "epu_daily": "https://www.policyuncertainty.com/media/All_Daily_Policy_Data.csv",
 "wikipedia_pageviews": "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/Recession/monthly/20150701/20251101",
 "fed_fomc_calendar": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
 "fed_fsr_page": "https://www.federalreserve.gov/publications/financial-stability-report.htm",
 "ecb_fsr_page": "https://www.ecb.europa.eu/press/financial-stability-publications/fsr/html/index.en.html",
 "boj_fsr_page": "https://www.boj.or.jp/en/research/brp/fsr/index.htm",
 "boj_stat": "https://www.stat-search.boj.or.jp/index_en.html",
 "pboc_en": "http://www.pbc.gov.cn/en/3688006/index.html",
 "finra_margin": "https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx",
 "ici_flows_page": "https://www.ici.org/research/stats/flows",
 "goyal_page": "https://sites.google.com/view/agoyal145",
 "zhou_manager_sentiment": "https://apps.olin.wustl.edu/faculty/zhou/zpublications.html",
 "gdelt_doc": "https://api.gdeltproject.org/api/v2/doc/doc?query=%22financial%20crisis%22&mode=timelinevol&format=csv&timespan=3m",
 "nber_cycles": "https://www.nber.org/research/data/us-business-cycle-expansions-and-contractions",
 "treasury_auctions": "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query?page[size]=1",
 "eia_brent": "https://www.eia.gov/dnav/pet/hist_xls/RBRTEd.xls",
 "eurostat_api": "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/teibs010?format=JSON",
 "estat_japan": "https://www.e-stat.go.jp/en",
 "nbs_china": "https://data.stats.gov.cn/english/",
 "imf_data": "https://www.imf.org/external/datamapper/api/v1/indicators",
 "worldbank_api": "https://api.worldbank.org/v2/country/all/indicator/FS.AST.PRVT.GD.ZS?format=json&per_page=1",
 "oecd_sdmx": "https://sdmx.oecd.org/public/rest/dataflow/all?references=none",
}


def get(url, ua="Mozilla/5.0", n=400000, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.headers.get("Content-Type"), r.read(n)


def main():
    out = {"french": {}, "fred": {}, "yahoo": {}, "urls": {}}
    for name in FRENCH:
        try:
            st, ct, b = get(FR + name + "_CSV.zip", n=None)
            z = zipfile.ZipFile(io.BytesIO(b))
            t = z.read(z.namelist()[0]).decode("latin-1")
            lines = [l for l in t.splitlines() if l.strip()]
            dates = [l.split(",")[0].strip() for l in lines if l.split(",")[0].strip().isdigit()]
            out["french"][name] = {"ok": True, "bytes": len(b), "first": dates[0] if dates else None, "last_in_first_block": None,
                                   "rows": len(dates), "head": lines[:3]}
        except Exception as e:  # noqa: BLE001
            out["french"][name] = {"ok": False, "err": f"{type(e).__name__} {getattr(e, 'code', '')}"}
    key = os.environ.get("FRED_API_KEY")
    for sid in FRED:
        if not key:
            out["fred"][sid] = {"ok": False, "err": "no key"}
            continue
        try:
            _, _, b = get(f"https://api.stlouisfed.org/fred/series?series_id={sid}&api_key={key}&file_type=json")
            s = json.loads(b)["seriess"][0]
            out["fred"][sid] = {"ok": True, "title": s["title"], "freq": s["frequency_short"], "start": s["observation_start"],
                                "end": s["observation_end"], "notes_copyright": "copyright" in (s.get("notes") or "").lower()}
        except Exception as e:  # noqa: BLE001  (never print the URL: it holds the key)
            out["fred"][sid] = {"ok": False, "err": f"{type(e).__name__} {getattr(e, 'code', '')}"}
        time.sleep(0.15)
    for sym in YAHOO:
        try:
            u = f"https://query2.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1=0&period2=1800000000&interval=1d"
            _, _, b = get(u, n=None)
            r = json.loads(b)["chart"]["result"][0]
            ts = r["timestamp"]
            c = [x for x in r["indicators"]["quote"][0]["close"] if x]
            out["yahoo"][sym] = {"ok": True, "name": r["meta"].get("shortName") or r["meta"].get("longName"), "rows": len(c),
                                 "first": time.strftime("%Y-%m-%d", time.gmtime(ts[0])), "last": time.strftime("%Y-%m-%d", time.gmtime(ts[-1]))}
        except Exception as e:  # noqa: BLE001
            out["yahoo"][sym] = {"ok": False, "err": f"{type(e).__name__} {getattr(e, 'code', '')}"}
        time.sleep(0.3)
    for name, url in URLS.items():
        try:
            st, ct, b = get(url, ua=UA_SEC if "sec.gov" in url else "Mozilla/5.0")
            head = b[:300].decode("utf-8", "replace") if not b[:2] in (b"PK", b"\x1f\x8b", b"\xd0\xcf") else f"<binary {b[:2]!r}>"
            out["urls"][name] = {"ok": True, "status": st, "type": ct, "bytes_read": len(b), "head": head}
        except Exception as e:  # noqa: BLE001
            out["urls"][name] = {"ok": False, "err": f"{type(e).__name__} {getattr(e, 'code', '')}"}
        time.sleep(0.3)
    p = ROOT / "research" / "own" / "probe.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1) + "\n")
    for k, v in out.items():
        print(k, sum(1 for x in v.values() if x["ok"]), "of", len(v))


if __name__ == "__main__":
    main()
