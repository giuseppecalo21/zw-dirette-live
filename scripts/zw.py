#!/usr/bin/env python3
"""Strumenti a riga di comando per le dirette di Zona Wrestling (uso di Claude).

  python3 scripts/zw.py send FILE.json [FILE.json ...]   invia job alla coda e attende gli esiti
  python3 scripts/zw.py job '{"action": "get", ...}'      come send, ma con il JSON in linea
  python3 scripts/zw.py feed SHOW DATA [--key CHIAVE]      scarica il feed Wrestleview tramite GitHub,
                                                           trova il report dello show e stampa SOLO
                                                           i paragrafi nuovi rispetto al giro precedente
        SHOW = raw | nxt | smackdown | dynamite | collision | <evento speciale in shows.json>   DATA = AAAA-MM-GG (data USA dello show)
  python3 scripts/zw.py page URL --key CHIAVE              come feed ma su una pagina (fonte di riserva)
  python3 scripts/zw.py state CHIAVE [--set k=v ...]       legge/aggiorna lo stato della diretta (state/CHIAVE.json)
  python3 scripts/zw.py read URL [--links PAROLA]          scarica una pagina tramite GitHub (domini consentiti in
                                                           process_queue.py) e stampa meta tag (og:image, date di
                                                           pubblicazione/modifica), testo e, con --links, i link che
                                                           contengono PAROLA. Serve quando WebFetch è bloccato.
"""
import html
import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE, RESULTS, STATE = ROOT / "queue", ROOT / "results", ROOT / "state"
FEED_URL = "https://www.wrestleview.com/feed/"

SHOW_WORDS = {
    "raw": ["raw"],
    "nxt": ["nxt"],
    "smackdown": ["smackdown"],
    "dynamite": ["dynamite"],
    "collision": ["collision"],
}


def git(*args, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=check)


def sync():
    git("pull", "-q", "--rebase", "origin", "main", check=False)


def push(msg):
    git("add", "-A")
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        return
    git("commit", "-qm", msg)
    for _ in range(5):
        if git("push", "-q", "origin", "main", check=False).returncode == 0:
            return
        sync()
        time.sleep(3)
    sys.exit("push fallito")


def send(jobs, timeout=240):
    """jobs: lista di (nome, dict). Ritorna la lista degli esiti (dict)."""
    sync()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    names = []
    for i, (name, job) in enumerate(jobs):
        fn = f"{stamp}-{i:02d}-{re.sub(r'[^a-z0-9-]', '-', name.lower())[:40]}.json"
        (QUEUE / fn).write_text(json.dumps(job, ensure_ascii=False), "utf-8")
        names.append(fn)
    push(f"coda: {', '.join(n for n, _ in jobs)[:60]}")
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(10)
        sync()
        if all((RESULTS / n).exists() for n in names):
            return [json.loads((RESULTS / n).read_text("utf-8")) for n in names]
    sys.exit(f"Timeout: nessun esito dopo {timeout}s per {names} (controlla GitHub Actions)")


def summarize(res):
    r = res.get("response")
    txt = json.dumps(r, ensure_ascii=False)
    if len(txt) > 700:
        txt = txt[:700] + "…"
    return f"[{res['http_status']}] {res['action']} {res['file']}: {txt}"


def strip_html(fragment):
    fragment = re.sub(r"(?is)<(script|style).*?</\1>", " ", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>", "\n", fragment)
    fragment = re.sub(r"(?i)</(p|h[1-6]|li|div|blockquote)>", "\n\n", fragment)
    text = html.unescape(re.sub(r"<[^>]+>", " ", fragment))
    paras = [re.sub(r"[ \t\xa0]+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return [p for p in paras if p]


def date_patterns(d):
    dt = datetime.strptime(d, "%Y-%m-%d")
    m, day, yy = dt.month, dt.day, dt.strftime("%y")
    return [f"{m}/{day}/{yy}", f"{m}-{day}-{yy}", f"{m:02d}/{day:02d}/{yy}", f"{m}/{day}/{dt.year}",
            dt.strftime("%B ") + str(day)]


def diff_and_save(key, paras, meta):
    STATE.mkdir(exist_ok=True)
    latest = STATE / f"{key}.source.txt"
    prev = latest.read_text("utf-8").split("\n\n") if latest.exists() else []
    seen = set(prev)
    new = [p for p in paras if p not in seen]
    latest.write_text("\n\n".join(paras), "utf-8")
    print(json.dumps(meta, ensure_ascii=False))
    print(f"Paragrafi totali: {len(paras)} | nuovi o modificati rispetto al giro precedente: {len(new)}")
    tail = " ".join(paras[-3:]).lower()
    if "thanks for following" in tail or "that's all for" in tail or "that’s all for" in tail:
        print("NOTA: il live blog segnala la chiusura dello show.")
    elif any("touch up" in p.lower() or "refresh" in p.lower() for p in paras[-3:]):
        print("NOTA: il report risulta ancora in aggiornamento.")
    print("=" * 60)
    for p in new:
        print(p, end="\n\n")


MONTH_SLUGS = ["jan", "feb", "mar", "apr", "may", "june", "july", "aug", "sept", "oct", "nov", "dec"]


def show_config(show):
    cfg = json.loads((ROOT / "config" / "shows.json").read_text("utf-8"))
    return cfg["shows"][show]


def cageside_paras(body):
    comps = re.split(r'(?=<div[^>]*class="duet--article--article-body-component)', body)
    out = []
    for c in comps[1:]:
        for p in strip_html(c[:12000]):
            if p.startswith("See More"):
                return out
            if p.startswith("<img") or len(p) < 3:
                continue
            out.append(p)
    return out


def cmd_cageside(show, d, key, fonte):
    """Trova il live blog dello show nella pagina di categoria di Cageside Seats e ne legge il testo."""
    st_file = STATE / f"{key}.json"
    st = json.loads(st_file.read_text("utf-8")) if st_file.exists() else {}
    url = st.get("source_url")
    if not url:
        res = send([("fetch-cageside-cat", {"action": "fetch", "url": fonte["categoria"]})])[0]
        if not res["ok"]:
            sys.exit(f"Categoria Cageside non scaricata: {summarize(res)}")
        body = (RESULTS / res["body_file"]).read_text("utf-8")
        dt = datetime.strptime(d, "%Y-%m-%d")
        tag = f"-{MONTH_SLUGS[dt.month - 1]}-{dt.day}-{dt.year}"
        links = sorted(set(re.findall(r'href="(/wwe/\d+/' + re.escape(fonte["slug"]) + r'[^"#?]*)"', body)))
        match = [l for l in links if tag in l or (MONTH_SLUGS[dt.month - 1][:3] + f"-{dt.day}-{dt.year}") in l]
        if not match:
            print("REPORT NON ANCORA PRESENTE NEL FEED (live blog di Cageside non trovato). Ultimi link:")
            for l in sorted(links, key=lambda x: int(x.split("/")[2]))[-5:]:
                print(" -", l)
            return
        url = "https://www.cagesideseats.com" + sorted(match, key=lambda x: int(x.split("/")[2]))[-1]
        cmd_state(key, [f"source_url={url}"], quiet=True)
    res = send([("fetch-cageside-post", {"action": "fetch", "url": url})])[0]
    if not res["ok"]:
        sys.exit(f"Live blog non scaricato: {summarize(res)}")
    paras = cageside_paras((RESULTS / res["body_file"]).read_text("utf-8"))
    diff_and_save(key, paras, {"link": url})


def cmd_feed(show, d, key):
    fonte = show_config(show).get("fonte", {"tipo": "wrestleview"})
    if fonte.get("tipo") == "cageside":
        return cmd_cageside(show, d, key, fonte)
    res = send([("fetch-feed", {"action": "fetch", "url": FEED_URL})])[0]
    if not res["ok"]:
        sys.exit(f"Feed non scaricato: {summarize(res)}")
    body = (RESULTS / res["body_file"]).read_text("utf-8")
    ns = {"content": "http://purl.org/rss/1.0/modules/content/"}
    root = ET.fromstring(body)
    cfg = show_config(show)
    words = cfg.get("parole") or SHOW_WORDS[show]
    dates = date_patterns(d)
    # Filtri facoltativi nello stato della diretta (es. due puntate nello stesso giorno):
    # "richiedi"/"escludi" = parola o lista di parole da cercare in titolo + link del report.
    st_file = STATE / f"{key}.json"
    st = json.loads(st_file.read_text("utf-8")) if st_file.exists() else {}
    as_list = lambda v: [v] if isinstance(v, str) else (v or [])
    if st.get("parole"):
        words = [w.lower() for w in as_list(st.get("parole"))]  # sostituisce le parole dello show
    need = [w.lower() for w in as_list(st.get("richiedi"))]
    skip = [w.lower() for w in as_list(st.get("escludi"))]
    if cfg.get("evento_speciale"):
        dates = dates + [d[:4]]  # PPV/PLE: basta l'anno nel titolo
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        link = item.findtext("link") or ""
        hay = (title + " " + link).lower()
        if cfg.get("evento_speciale") and re.search(r"\b(dynamite|collision|rampage|raw|smackdown|nxt|preview|predictions?)\b", hay):
            continue  # puntate TV che citano il PPV, anteprime e pronostici
        if any(w not in hay for w in need) or any(w in hay for w in skip):
            continue  # filtri dello stato della diretta
        if any(w in hay for w in words) and "result" in hay and any(p.lower() in hay or p.replace("/", "-").lower() in hay for p in dates):
            content = item.findtext("content:encoded", default="", namespaces=ns) or item.findtext("description") or ""
            meta = {"title": title, "link": link, "pubDate": item.findtext("pubDate")}
            diff_and_save(key, strip_html(content), meta)
            return
    titles = [i.findtext("title") for i in root.iter("item")][:12]
    print("REPORT NON ANCORA PRESENTE NEL FEED. Ultimi titoli:")
    for t in titles:
        print(" -", t)


def cmd_page(url, key):
    res = send([("fetch-page", {"action": "fetch", "url": url})])[0]
    if not res["ok"]:
        sys.exit(f"Pagina non scaricata: {summarize(res)}")
    body = (RESULTS / res["body_file"]).read_text("utf-8")
    m = re.search(r'(?is)<div[^>]+class="[^"]*(entry-content|td-post-content|article-content|post-content)[^"]*"[^>]*>(.*)', body)
    diff_and_save(key, strip_html(m.group(2) if m else body), {"url": url})


def cmd_read(url, link_word=None):
    res = send([("read", {"action": "fetch", "url": url})])[0]
    if not res["ok"]:
        sys.exit(f"Pagina non scaricata: {summarize(res)}")
    body = (RESULTS / res["body_file"]).read_text("utf-8")
    meta = {}
    for m in re.finditer(r'<meta\s+[^>]*>', body, re.I):
        tag = m.group(0)
        k = re.search(r'(?:property|name|itemprop)=["\']([^"\']+)["\']', tag, re.I)
        v = re.search(r'content=["\']([^"\']*)["\']', tag, re.I)
        if k and v and k.group(1).lower() in ("og:title", "og:image", "twitter:image", "article:published_time",
                                              "article:modified_time", "og:updated_time", "datepublished", "datemodified",
                                              "description", "og:description"):
            meta[k.group(1).lower()] = html.unescape(v.group(1))
    for k in ("datePublished", "dateModified"):
        m = re.search(r'"' + k + r'"\s*:\s*"([^"]+)"', body)
        if m:
            meta["jsonld_" + k] = m.group(1)
    t = re.search(r"(?is)<title>(.*?)</title>", body)
    print(json.dumps({"url": url, "title": html.unescape(t.group(1).strip()) if t else None, **meta}, ensure_ascii=False, indent=1))
    if link_word:
        from urllib.parse import urljoin
        seen = set()
        print("=" * 60 + f"\nLINK che contengono '{link_word}':")
        for m in re.finditer(r'<a\s[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', body, re.I | re.S):
            href = urljoin(url, html.unescape(m.group(1)))
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
            if link_word.lower() in href.lower() and href not in seen and text:
                seen.add(href)
                print(f"- {text[:160]} | {href}")
    m = re.search(r'(?is)<article[^>]*>(.*?)</article>', body)
    paras = strip_html(m.group(1) if m else body)
    print("=" * 60)
    print("\n\n".join(paras)[:60000])


def cmd_state(key, sets, quiet=False):
    STATE.mkdir(exist_ok=True)
    f = STATE / f"{key}.json"
    st = json.loads(f.read_text("utf-8")) if f.exists() else {}
    if sets:
        sync()
        st = json.loads(f.read_text("utf-8")) if f.exists() else {}
        for kv in sets:
            k, v = kv.split("=", 1)
            if k == "add_ref":
                st.setdefault("refs", [])
                if v not in st["refs"]:
                    st["refs"].append(v)
            else:
                try:
                    st[k] = json.loads(v)
                except ValueError:
                    st[k] = v
        st["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        f.write_text(json.dumps(st, ensure_ascii=False, indent=2), "utf-8")
        push(f"stato {key}")
    if not quiet:
        print(json.dumps(st, ensure_ascii=False, indent=2))


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd = argv[1]
    if cmd == "send":
        jobs = [(Path(a).stem, json.loads(Path(a).read_text("utf-8"))) for a in argv[2:]]
        for r in send(jobs):
            print(summarize(r))
    elif cmd == "job":
        job = json.loads(argv[2])
        for r in send([(job.get("action", "job"), job)]):
            print(summarize(r))
    elif cmd == "feed":
        key = argv[argv.index("--key") + 1] if "--key" in argv else f"{argv[2]}-{argv[3]}"
        cmd_feed(argv[2], argv[3], key)
    elif cmd == "page":
        cmd_page(argv[2], argv[argv.index("--key") + 1])
    elif cmd == "read":
        lw = argv[argv.index("--links") + 1] if "--links" in argv else None
        cmd_read(argv[2], lw)
    elif cmd == "state":
        sets = [a for a in argv[3:] if a != "--set"]
        cmd_state(argv[2], sets)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
