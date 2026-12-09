"""Bounded, fixture-friendly Rayyan discovery and feed primitives."""
from __future__ import annotations
import hashlib, html, ipaddress, json, os, re, socket, time, uuid
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DEFAULTS = {"repository":"", "owner_login":"", "default_branch":"main", "visibility":"public", "pages_url":"", "schedule_hours":6, "clothing_majority":0.5, "search_provider":"mediawiki", "ai_provider":"disabled", "seed_urls":[], "directory_urls":[], "rss_urls":["https://openai.com/news/rss.xml","https://deepmind.google/blog/rss.xml","https://huggingface.co/blog/feed.xml"], "github_releases":["langchain-ai/langchain","n8n-io/n8n","ollama/ollama","microsoft/autogen","vercel/ai","microsoft/semantic-kernel","medusajs/medusa","saleor/saleor","zulip/zulip","openai/openai-python"], "search_wikis":{"en":"https://en.wikipedia.org/w/api.php","ur":"https://ur.wikipedia.org/w/api.php"}, "search_queries_per_run":3, "search_results_per_query":10, "search_interval_seconds":2, "search_cities":{"en":["Karachi","Lahore","Islamabad","Rawalpindi","Faisalabad","Multan","Peshawar","Quetta"],"ur":["کراچی","لاہور","اسلام آباد","راولپنڈی","فیصل آباد","ملتان","پشاور","کوئٹہ"]}, "search_categories":{"en":["Pakistan clothing brands","Pakistan fashion brands","Pakistan textile brands","Pakistan online clothing stores"],"ur":["پاکستانی کپڑوں کے برانڈز","پاکستانی فیشن برانڈز","پاکستانی ٹیکسٹائل برانڈز","پاکستانی آن لائن کپڑوں کی دکانیں"],"roman_ur":["Pakistan ke kapron ke brands","Pakistan ke fashion brands","Pakistan ke textile brands","Pakistan mein online kapron ki dukaanein"]}, "search_fabrics":{"en":["cotton","linen","khaddar","lawn","denim","embroidered fabric"],"ur":["کاٹن","لینن","کھدر","لان","ڈینم","کڑھائی والا کپڑا"],"roman_ur":["cotton","linen","khaddar","lawn","denim","embroidered kapra"]}, "max_domains_per_run":10, "max_pages_per_domain":6, "request_timeout_seconds":5, "run_budget_seconds":420, "tech_retention_days":30}
SECRET_NAMES = ("SEARCH_API_KEY", "AI_API_KEY", "GITHUB_TOKEN")

def load_config(path=ROOT/"config/settings.json", environ=None):
    raw=json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}
    if not isinstance(raw,dict): raise ValueError("settings.json must contain an object")
    c={**DEFAULTS,**raw}; env=dict(os.environ if environ is None else environ)
    if c["repository"] and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",c["repository"]):raise ValueError("repository must be owner/name")
    if c["visibility"] not in ("public","private"):raise ValueError("visibility must be public or private")
    if not isinstance(c["default_branch"],str) or not c["default_branch"]:raise ValueError("default_branch is required")
    if c["pages_url"] and not c["pages_url"].startswith("https://"):raise ValueError("pages_url must use HTTPS")
    if environ is None:
        envfile=ROOT/".env"
        if envfile.exists():
            for line in envfile.read_text(encoding="utf-8").splitlines():
                line=line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k,v=line.split("=",1);env.setdefault(k.strip(),v.strip().strip("\"'"))
    if c["schedule_hours"] != 6: raise ValueError("schedule_hours must remain 6")
    if not 0 < float(c["clothing_majority"]) <= 1: raise ValueError("clothing_majority must be in (0,1]")
    for k in ("max_domains_per_run","max_pages_per_domain","tech_retention_days","request_timeout_seconds","run_budget_seconds"):
        if not isinstance(c[k],int) or c[k]<1: raise ValueError(f"{k} must be a positive integer")
    if c["request_timeout_seconds"]>15 or c["run_budget_seconds"]>540:raise ValueError("request/run budget exceeds bounded workflow limits")
    if c["max_domains_per_run"]>30 or c["max_pages_per_domain"]>20:raise ValueError("crawl limits exceed configured hard caps")
    for k in ("seed_urls","directory_urls","rss_urls","github_releases"):
        if not isinstance(c[k],list): raise ValueError(f"{k} must be an array")
    if c["search_provider"] not in ("mediawiki","disabled"):raise ValueError("search_provider must be mediawiki or disabled")
    if c["search_provider"]=="mediawiki":
        if not isinstance(c["search_wikis"],dict) or not c["search_wikis"].get("en") or not c["search_wikis"].get("ur"):raise ValueError("search_wikis must define en and ur API endpoints")
        for k in ("search_queries_per_run","search_results_per_query","search_interval_seconds"):
            if not isinstance(c[k],int) or c[k]<1:raise ValueError(f"{k} must be a positive integer")
        if c["search_queries_per_run"]>10 or c["search_results_per_query"]>50 or c["search_interval_seconds"]>60:raise ValueError("search batch exceeds safe API limits")
        for endpoint in c["search_wikis"].values():
            if not isinstance(endpoint,str) or not endpoint.startswith("https://"):raise ValueError("search API endpoints must use HTTPS")
            try:normalize_url(endpoint)
            except ValueError as exc:raise ValueError("search API endpoint is invalid") from exc
        for k in ("search_cities","search_categories","search_fabrics"):
            if not isinstance(c[k],dict) or not all(isinstance(v,list) and v for v in c[k].values()):raise ValueError(f"{k} must map languages to non-empty arrays")
    c["readiness"]={"search":c["search_provider"]=="mediawiki" or bool(env.get("SEARCH_API_KEY")),"ai":bool(env.get("AI_API_KEY")),"github_actions":bool(env.get("GITHUB_ACTIONS"))}
    return c

def normalize_url(value, resolve=False):
    u=urlsplit(value.strip() if "://" in value else "https://"+value.strip())
    if u.scheme.lower() not in ("http","https") or not u.hostname or u.username or u.password: raise ValueError("Unsafe or invalid URL")
    host=u.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    if host.startswith("www."): host=host[4:]
    try:
        ip=ipaddress.ip_address(host)
        if not ip.is_global: raise ValueError("Non-public IP is not allowed")
    except ValueError as e:
        if "not allowed" in str(e): raise
        if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",host): raise ValueError("Invalid hostname")
    port=u.port
    if port not in (None,80,443): raise ValueError("Non-standard ports are not allowed")
    if resolve:
        for info in socket.getaddrinfo(host,port or (443 if u.scheme=="https" else 80),type=socket.SOCK_STREAM):
            if not ipaddress.ip_address(info[4][0]).is_global: raise ValueError("URL resolves to a non-public address")
    return urlunsplit((u.scheme.lower(),host,u.path or "/",urlencode([(k,v) for k,v in parse_qsl(u.query) if k.lower() not in ("utm_source","utm_medium","utm_campaign","fbclid")]),"")), host

def atomic_json(path, obj):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+"."+uuid.uuid4().hex+".tmp")
    try:
        with open(tmp,"x",encoding="utf-8",newline="\n") as f: json.dump(obj,f,ensure_ascii=False,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def read_json(path, default):
    p=Path(path)
    if not p.exists(): return default
    return json.loads(p.read_text(encoding="utf-8"))

@contextmanager
def write_lock(data_dir):
    d=Path(data_dir);d.mkdir(parents=True,exist_ok=True);lock=d/".rayyan-write.lock";fd=None;deadline=time.monotonic()+15
    while fd is None:
        try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError:
            if time.monotonic()>deadline:raise TimeoutError("Timed out waiting for Rayyan data lock")
            time.sleep(.05)
    try:yield
    finally:
        os.close(fd)
        try:lock.unlink()
        except FileNotFoundError:pass

def registry(path=DATA/"visited_domains.txt"):
    p=Path(path); return set(x.strip() for x in p.read_text(encoding="utf-8").splitlines() if x.strip()) if p.exists() else set()

def write_registry(domains,path=DATA/"visited_domains.txt"):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True); content="".join(d+"\n" for d in sorted(set(domains)));tmp=p.with_name(p.name+"."+uuid.uuid4().hex+".tmp")
    try:
        with open(tmp,"x",encoding="utf-8",newline="\n") as f:f.write(content);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

class SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        normalize_url(newurl,resolve=True)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url, timeout=None, limit=1_000_000):
    cfg=load_config();timeout=timeout or cfg["request_timeout_seconds"]
    safe,host=normalize_url(url,resolve=True)
    identity=cfg.get("repository") or "RayyanResearchBot";contact=cfg.get("owner_login") or "project-maintainer"
    req=Request(safe,headers={"User-Agent":f"RayyanResearchBot/1.0 (+https://github.com/{identity}; contact: {contact})","Api-User-Agent":f"RayyanResearchBot/1.0 (+https://github.com/{identity}; contact: {contact})","Accept":"text/html,application/xml,text/xml,application/json,*/*;q=0.5"})
    with build_opener(SafeRedirectHandler()).open(req,timeout=timeout) as r:
        if r.status>=400: raise OSError(f"HTTP {r.status}")
        final,final_host=normalize_url(r.geturl(),resolve=True)
        if host!=final_host: raise ValueError("Cross-domain redirect is not allowed")
        data=r.read(limit+1)
        if len(data)>limit: raise ValueError("Response exceeded byte cap")
        return data.decode(r.headers.get_content_charset() or "utf-8",errors="replace"),final,r.headers.get_content_type()

def links_and_products(document, base):
    decoded=html.unescape(document)
    links=[]
    for x in re.findall(r'''(?:href|content)\s*=\s*["']([^"']+)["']''',decoded,re.I):
        u=urljoin(base,x).split("#")[0]
        if urlsplit(u).scheme in ("http","https"): links.append(u)
    for x in re.findall(r"<loc>\s*([^<]+?)\s*</loc>",decoded,re.I):
        u=urljoin(base,html.unescape(x.strip())).split("#")[0]
        if urlsplit(u).scheme in ("http","https"):links.append(u)
    products=[]
    for block in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',decoded,re.I|re.S):
        try:
            obj=json.loads(block)
            def walk(v):
                if isinstance(v,dict):
                    typ=v.get("@type",[]); typ=[typ] if isinstance(typ,str) else typ
                    if "Product" in typ: products.append({"name":str(v.get("name", "")),"url":urljoin(base,str(v.get("url",""))),"text":json.dumps(v,ensure_ascii=False)})
                    for w in v.values(): walk(w)
                elif isinstance(v,list):
                    for w in v: walk(w)
            walk(obj)
        except (ValueError,TypeError): pass
    return list(dict.fromkeys(links)),products

def classify_products(products):
    counts={"clothing":0,"fragrance":0,"cosmetics":0,"accessories":0,"other":0}; seen=set()
    for p in products:
        key=(p.get("url") or p.get("name","")).lower().split("?")[0]
        if not key or key in seen: continue
        seen.add(key); t=(p.get("name","")+" "+p.get("text","")).lower()
        if re.search(r"clothing|apparel|shirt|dress|kurta|shalwar|suit|trouser|fabric|abaya|dupatta|saree",t): cat="clothing"
        elif re.search(r"perfume|fragrance|cologne|attar",t):cat="fragrance"
        elif re.search(r"cosmetic|makeup|lipstick|skincare|foundation",t):cat="cosmetics"
        elif re.search(r"jewel|bag|shoe|accessor|watch|wallet",t):cat="accessories"
        else:cat="other"
        counts[cat]+=1
    total=sum(counts.values());return {"counts":counts,"observed":total,"clothing_pct":round(100*counts["clothing"]/total,1) if total else None}

def pakistan_signals(text):
    t=html.unescape(text).lower(); strong=[]; weak=[]
    if re.search(r"pakistan.{0,50}(address|office|store|shipping|deliver)|(?:address|office|store|shipping|deliver).{0,50}pakistan",t):strong.append("Pakistan address or shipping statement")
    if re.search(r"\b(?:karachi|lahore|islamabad|rawalpindi|faisalabad|multan|peshawar|quetta)\b",t):strong.append("Pakistan city listed")
    if re.search(r"(?:pkr|rs\.?\s?\d|₨)",t):weak.append("PKR pricing")
    return {"strong":list(dict.fromkeys(strong)),"weak":list(dict.fromkeys(weak))}

def extract_brand_name(document, domain):
    """Prefer organization/brand metadata over a domain-derived display name."""
    candidates=[]
    for raw in re.findall(r"<meta\b([^>]+)>",document,re.I):
        attrs={k.lower():html.unescape(v) for k,v in re.findall(r'''([\w:-]+)\s*=\s*["']([^"']*)["']''',raw)}
        if attrs.get("property","").lower() in ("og:site_name","og:title") or attrs.get("name","").lower() in ("application-name","twitter:title"):
            candidates.append(attrs.get("content",""))
    for block in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',document,re.I|re.S):
        try:obj=json.loads(block)
        except (ValueError,TypeError):continue
        def walk(value):
            if isinstance(value,dict):
                types=value.get("@type",[]);types=[types] if isinstance(types,str) else types
                if any(str(x).lower() in {"organization","brand","store","clothingstore","localbusiness"} for x in types):candidates.append(str(value.get("name","")))
                for child in value.values():walk(child)
            elif isinstance(value,list):
                for child in value:walk(child)
        walk(obj)
    title=re.search(r"<title\b[^>]*>(.*?)</title>",document,re.I|re.S)
    if title:candidates.append(html.unescape(re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",title.group(1)))).strip())
    for candidate in candidates:
        name=re.sub(r"\s+"," ",candidate).strip(" \t\r\n-|·—:")
        if 1<len(name)<=100 and not re.fullmatch(r"https?://.+",name,re.I):return name
    return domain.split(".")[0].replace("-"," ").title()

def marketplace_signals(text):
    t=html.unescape(text).lower();patterns=(("Marketplace wording",r"\bmarketplace\b"),("Third-party sellers",r"third[ -]party sellers?"),("Multiple vendors",r"multi[ -]?vendor|multiple vendors?"),("Seller/vendor onboarding",r"become a (?:seller|vendor)|sell with us|vendor portal"))
    found=[label for label,pattern in patterns if re.search(pattern,t)]
    return {"is_marketplace":bool(found),"signals":found}

def discovery_query_pool(config=None):
    """Build a rotating, multilingual query pool from generic configured terms."""
    cfg=config or load_config(); pool=[]
    if cfg.get("search_provider")=="disabled":return pool
    cities=cfg["search_cities"]; categories=cfg["search_categories"]; fabrics=cfg["search_fabrics"]
    language_pools={}
    for language in ("en","ur","roman_ur"):
        endpoint_language="ur" if language=="ur" else "en"
        category_values=categories.get(language,categories.get("en",[]));fabric_values=fabrics.get(language,fabrics.get("en",[])); city_values=cities.get(language,cities.get("en",[]))
        language_pools[language]=[]
        for city in city_values:
            for category in category_values:
                language_pools[language].append({"language":language,"endpoint":cfg["search_wikis"][endpoint_language],"query":f"{category} {city}"})
            for fabric in fabric_values:
                language_pools[language].append({"language":language,"endpoint":cfg["search_wikis"][endpoint_language],"query":f"Pakistan {fabric} clothing {city}" if language=="en" else f"{fabric} {city}"})
    for i in range(max((len(v) for v in language_pools.values()),default=0)):
        for language in ("en","ur","roman_ur"):
            if i<len(language_pools[language]):pool.append(language_pools[language][i])
    return pool

def search_candidates(config, state, fetcher=fetch, sleeper=time.sleep, deadline=None):
    """Search a small serial batch using Wikimedia's public Action API.

    The API is keyless and returns cited Wikipedia pages with external links;
    those links are only leads. A bounded Rayyan crawl independently verifies
    each website before it enters the temporary review queue.
    """
    pool=discovery_query_pool(config)
    if not pool:return [],{"queries":0,"query_results":0,"candidate_links":0,"source_errors":0}
    cursors=state.setdefault("source_cursors",{});start=int(cursors.get("query_pool",0))%len(pool)
    progress=cursors.setdefault("query_offsets",{});found=[];provenance={};query_results=0;source_errors=0;used=[];attempted=0;limit=min(config["search_queries_per_run"],len(pool))
    for n in range(limit):
        if deadline is not None and time.monotonic()>=deadline:break
        attempted+=1
        item=pool[(start+n)%len(pool)];query=item["query"];endpoint=item["endpoint"];language=item["language"]
        key=hashlib.sha256((language+"|"+query).encode()).hexdigest()[:16];offset=int(progress.get(key,0))
        params={"action":"query","generator":"search","gsrsearch":query,"gsrnamespace":0,"gsrlimit":config["search_results_per_query"],"gsroffset":offset,"prop":"info|extlinks","inprop":"url","ellimit":"max","format":"json","formatversion":2,"maxlag":5}
        api=urlunsplit((urlsplit(endpoint).scheme,urlsplit(endpoint).netloc,urlsplit(endpoint).path,urlencode(params),""))
        try:
            body,_,_=fetcher(api,timeout=config["request_timeout_seconds"]);doc=json.loads(body)
            if doc.get("error"):raise OSError("MediaWiki search API returned an error")
            pages=(doc.get("query") or {}).get("pages",[])
            if isinstance(pages,dict):pages=list(pages.values())
            for page in pages:
                links=page.get("extlinks",[]) if isinstance(page,dict) else []
                source=page.get("canonicalurl") or ("https://"+urlsplit(endpoint).hostname+"/wiki/"+str(page.get("title","")).replace(" ","_"))
                for link_obj in links:
                    raw=link_obj.get("*","") if isinstance(link_obj,dict) else ""
                    try:
                        candidate,domain=normalize_url(raw);parsed=urlsplit(candidate);candidate=urlunsplit((parsed.scheme,domain,"/","",""))
                        host=normalize_url(endpoint)[1]
                        if domain==host or domain.endswith((".wikipedia.org",".wikimedia.org",".wikidata.org")):continue
                        path=urlsplit(candidate).path.lower()
                        if re.search(r"\.(?:pdf|jpg|jpeg|png|gif|svg|webp|zip)$",path):continue
                    except ValueError:continue
                    found.append(candidate);provenance.setdefault(domain,set()).add(source)
            query_results+=len(pages);used.append({"language":language,"query":query,"results":len(pages)})
            progress[key]=offset+config["search_results_per_query"] if pages else 0
        except Exception as exc:
            # Preserve the query offset on transient failures so the next run retries.
            source_errors+=1;used.append({"language":language,"query":query,"error":type(exc).__name__})
        if n+1<limit:
            delay=config["search_interval_seconds"] if deadline is None else min(config["search_interval_seconds"],max(0,deadline-time.monotonic()))
            if delay:sleeper(delay)
    cursors["query_pool"]=(start+attempted)%len(pool)
    return list(dict.fromkeys(found)),{"queries":len(used),"query_results":query_results,"candidate_links":len(set(found)),"source_errors":source_errors,"query_log":used,"provenance":{d:sorted(v) for d,v in provenance.items()}}

def crawl_domain(url, config=None, fetcher=fetch):
    cfg=config or load_config(); home,domain=normalize_url(url,resolve=fetcher is fetch)
    robots_url=f"{urlsplit(home).scheme}://{domain}/robots.txt"; parser=RobotFileParser(robots_url)
    try: body,_,_=fetcher(robots_url,timeout=cfg["request_timeout_seconds"]); parser.parse(body.splitlines())
    except Exception as e:
        if getattr(e,"code",None) in (404,410):parser.parse(["User-agent: *","Disallow:"])
        else:raise OSError("Robots policy unavailable; refusing to crawl") from e
    sitemaps=parser.site_maps() or [f"{urlsplit(home).scheme}://{domain}/sitemap.xml"]
    queue=[home]+[s for s in sitemaps if s!=home]; visited=[]; products=[]; all_text=[]; source=[]; maxp=cfg["max_pages_per_domain"]
    while queue and len(visited)<maxp:
        url0=queue.pop(0)
        try:
            nu,h=normalize_url(url0)
            if h!=domain or nu in visited or not parser.can_fetch("RayyanResearchBot",nu):continue
            body,final,ctype=fetcher(nu,timeout=cfg["request_timeout_seconds"])
            if "html" not in ctype and not final.endswith((".xml",".html")):continue
            visited.append(final);source.append(final);all_text.append(body)
            ls,ps=links_and_products(body,final);products.extend(ps)
            for link in ls:
                path=urlsplit(link).path.lower()
                if re.search(r"sitemap|product|collection|category|shop|about|contact",path) and link not in queue and link not in visited:queue.append(link)
        except Exception as e:
            if url0==home: raise
    text="\n".join(all_text); return {"domain":domain,"brand":extract_brand_name(all_text[0],domain) if all_text else domain.split(".")[0].title(),"source_urls":source,"products":classify_products(products),"pakistan":pakistan_signals(text),"marketplace":marketplace_signals(text),"pages_observed":len(visited),"pages_attempted":len(visited)+len(queue)}

def _discover_unlocked(seeds=None, config=None, fetcher=fetch, data_dir=DATA, retries=2):
    cfg=config or load_config(); d=Path(data_dir); d.mkdir(parents=True,exist_ok=True)
    pending=read_json(d/"pending.json",[]); pending_domains={r["domain"] for r in pending}; known=registry(d/"visited_domains.txt")
    state=read_json(d/"operational_state.json",{"tech_fingerprints":[],"source_cursors":{}});state.setdefault("source_cursors",{});candidate_sources={}
    started=time.monotonic();report={"started_at":datetime.now(timezone.utc).isoformat(),"candidates":0,"crawled":0,"skipped":0,"failed":0,"reports_added":0,"search_queries":0,"query_results":0,"candidate_links":0,"budget_exhausted":False}
    candidates=list(seeds if seeds is not None else cfg["seed_urls"])
    candidates.extend("https://"+r["domain"] for r in pending if r.get("status")=="recheck_queued")
    if seeds is None and cfg.get("search_provider")=="mediawiki":
        deadline=started+cfg["run_budget_seconds"];found,metrics=search_candidates(cfg,state,fetcher,deadline=deadline);candidates.extend(found)
        report.update({k:metrics[k] for k in ("queries","query_results","candidate_links","source_errors")});report["search_queries"]=report.pop("queries")
        report["search_log"]=metrics.get("query_log",[]);candidate_sources=metrics.get("provenance",{})
    if seeds is None and cfg.get("directory_urls"):
        cursors=state.setdefault("source_cursors",{});offset=cursors.get("directories",0)%len(cfg["directory_urls"])
        processed=0
        for n in range(min(len(cfg["directory_urls"]),5)):
            if time.monotonic()-started>=cfg["run_budget_seconds"]:report["budget_exhausted"]=True;break
            source=cfg["directory_urls"][(offset+n)%len(cfg["directory_urls"])]
            processed+=1
            try:
                body,final,_=fetcher(source,timeout=cfg["request_timeout_seconds"]);links,_=links_and_products(body,final);source_host=normalize_url(final)[1]
                candidates.extend(link for link in links if normalize_url(link)[1]!=source_host and re.search(r"fashion|brand|store|shop|boutique|clothing|apparel",urlsplit(link).path+" "+link,re.I))
            except Exception:continue
        cursors["directories"]=(offset+processed)%len(cfg["directory_urls"])
    candidates=list(dict.fromkeys(candidates))
    for raw in candidates[:cfg["max_domains_per_run"]]:
        if time.monotonic()-started>=cfg["run_budget_seconds"]:
            report["budget_exhausted"]=True;break
        try:url,domain=normalize_url(raw)
        except ValueError:report["failed"]+=1;continue
        report["candidates"]+=1
        current=next((r for r in pending if r["domain"]==domain),None)
        if domain in known or (current and current.get("status")!="recheck_queued"):
            report["skipped"]+=1;continue
        error=None
        for attempt in range(retries+1):
            try:result=crawl_domain(url,cfg,fetcher);error=None;break
            except Exception as e:
                error=e
                if attempt<retries:time.sleep(min(0.1*(2**attempt),0.4))
        if error:report["failed"]+=1;continue
        report["crawled"]+=1; stats=result["products"]; evidence=result["pakistan"]
        total=stats["observed"]; pct=stats["clothing_pct"]
        pk=bool(evidence["strong"]);market=result.get("marketplace",{"is_marketplace":False,"signals":[]})
        if not total or pct is None: confidence="low"
        elif pk and total>=5:confidence="high"
        elif pk or evidence["weak"]:confidence="medium"
        else:confidence="low"
        majority=pct is not None and pct>float(cfg["clothing_majority"])*100
        report_item={"id":hashlib.sha256((domain+report["started_at"]).encode()).hexdigest()[:12],"domain":domain,"brand":result.get("brand") or domain.split(".")[0].replace("-"," ").title(),"status":"candidate" if confidence!="low" and pk and majority and not market["is_marketplace"] else "uncertain","products":stats,"meets_clothing_majority":majority,"pakistan":evidence,"marketplace":market,"confidence":confidence,"source_urls":result["source_urls"],"discovery_sources":candidate_sources.get(domain,[]),"pages_observed":result["pages_observed"],"sample_coverage_pct":round(100*result["pages_observed"]/max(1,cfg["max_pages_per_domain"]),1),"created_at":datetime.now(timezone.utc).isoformat()}
        if current:
            report_item["id"]=current["id"];pending[pending.index(current)]=report_item;report["rechecked"] = report.get("rechecked",0)+1
        else:
            pending.append(report_item);pending_domains.add(domain);report["reports_added"]+=1
    atomic_json(d/"pending.json",pending);state["last_discovery_at"]=report["started_at"];atomic_json(d/"operational_state.json",state); report["finished_at"]=datetime.now(timezone.utc).isoformat();atomic_json(d/"last_discovery.json",report);return report

def discover(seeds=None, config=None, fetcher=fetch, data_dir=DATA, retries=2):
    with write_lock(data_dir):return _discover_unlocked(seeds,config,fetcher,data_dir,retries)

def parse_feed(xml, source):
    root=ElementTree.fromstring(xml); out=[]
    for item in root.findall(".//item"):
        title=item.findtext("title") or "Untitled";link=item.findtext("link") or ""; desc=item.findtext("description") or "";date=item.findtext("pubDate") or ""
        out.append({"title":html.unescape(title),"url":link,"description":re.sub("<[^>]+>"," ",html.unescape(desc)).strip(),"date":date,"source":source})
    ns={"a":"http://www.w3.org/2005/Atom"}
    for item in root.findall("a:entry",ns):
        title=item.findtext("a:title",default="Untitled",namespaces=ns);link=item.find("a:link",ns);url=link.get("href","") if link is not None else ""
        out.append({"title":title,"url":url,"description":item.findtext("a:summary",default="",namespaces=ns),"date":item.findtext("a:updated",default="",namespaces=ns),"source":source})
    return out

def canonical_link(url):
    clean,host=normalize_url(url);u=urlsplit(clean);return urlunsplit((u.scheme,host,u.path.rstrip("/"),"", ""))

def fingerprint(item):
    ident=item.get("version") or item.get("event") or re.sub(r"\s+"," ",item["title"].lower()).strip()
    return hashlib.sha256((canonical_link(item["url"])+"|"+ident.lower()).encode()).hexdigest()[:20]

def parse_review_form(body):
    headings={"Report ID":"report_id","Action":"action","Current report domain":"domain","Optional brand/note/alias":"extra"};fields={}
    for heading,key in headings.items():
        m=re.search(r"###\s+"+re.escape(heading)+r"\s*\n+([^\n#]+)",body,re.I)
        if m:fields[key]=m.group(1).strip()
    # Also accept the compact query-prefill body generated by the app.
    for line in body.splitlines():
        m=re.match(r"^(report_id|action|domain|extra):\s*(.*)$",line.strip(),re.I)
        if m:fields.setdefault(m.group(1).lower(),m.group(2).strip())
    if fields.get("extra", "").lower()=="_no response_":fields["extra"]=""
    if not all(fields.get(k) for k in ("report_id","action","domain")):raise ValueError("Issue form is missing a required field")
    return fields

def analyze_update(item, ai_available=False):
    content=(item.get("title","")+" "+item.get("description","")+" "+item.get("source","")).lower()
    topics=(("AI agents",r"\bagent|autonomous|agentic|autogen|langchain\b"),("Artificial intelligence",r"\bai\b|\bllm\b|artificial intelligence|machine learning|model|ollama"),("Automation",r"automation|workflow|orchestrat|n8n"),("E-commerce",r"e-?commerce|shop|checkout|catalog|commerce|medusajs|saleor"),("Communication",r"chat|messag|email|communication|video call|zulip"),("APIs and integrations",r"\bapi\b|sdk|integrat|webhook"),("Open-source software",r"open.source|\bgithub\b|license"),("Software development",r"developer|software|programming|framework|release"),("Productivity",r"productivity|task management|calendar|document"))
    category=next((name for name,pattern in topics if re.search(pattern,content)),"Emerging technology")
    free=bool(re.search(r"free of charge|free tier|open.source|open source",content));paid=bool(re.search(r"paid plan|paid tier|subscription|pricing plan|commercial plan",content))
    availability="Source mentions both free/open-source and paid options" if free and paid else "Source mentions free/open-source" if free else "Source mentions a paid option" if paid else "Not stated in source"
    return {**item,"timestamp":datetime.now(timezone.utc).timestamp(),"fingerprint":fingerprint(item),"category":category,"category_basis":"Heuristic from source title and description; verify against the original source","availability":availability,"analysis_available":False,"analysis_mode":"unavailable" if ai_available else "deterministic template","summary_ur":"یہ تازہ کاری اصل ماخذ سے حاصل کی گئی ہے۔ مکمل اردو تجزیہ دستیاب نہیں؛ اصل ماخذ ملاحظہ کریں۔","how_ur":"مزید تفصیل اور طریقۂ کار کے لیے اصل ماخذ کھولیں۔","limitations_ur":"خودکار نظام نے مکمل تجزیہ فراہم نہیں کیا؛ دعووں، عملی حدود اور لاگت کے لیے اصل ماخذ دیکھیں۔","costs":"ماخذ میں واضح نہیں","facts":[],"estimates":[]}

def update_tech(config=None, fetcher=fetch, data_dir=DATA):
    cfg=config or load_config();d=Path(data_dir);state=read_json(d/"operational_state.json",{"tech_fingerprints":[],"source_cursors":{}});existing=read_json(d/"tech_updates.json",[]); seen=set(state.get("tech_fingerprints",[])); added=[];feed_cursors=state.setdefault("tech_feed_cursors",{});release_cursors=state.setdefault("release_cursors",{})
    def ingest(item):
        fp=fingerprint(item);citation={"source":item.get("source",""),"url":item.get("url","")}
        if fp in seen:
            for old in added+existing:
                if old.get("fingerprint")==fp:
                    cites=old.setdefault("citations",[])
                    if citation not in cites:cites.append(citation)
                    break
            return
        seen.add(fp);entry=analyze_update(item,cfg["readiness"]["ai"]);entry["citations"]=[citation];added.append(entry)
    for url in cfg["rss_urls"]:
        try:
            body,final,_=fetcher(url,timeout=cfg["request_timeout_seconds"]);items=parse_feed(body,final)
            cursor=(feed_cursors.get(url) or {}).get("last_url");newest=items[0].get("url","") if items else ""
            for item in items:
                if cursor and item.get("url")==cursor:break
                ingest(item)
            if items:feed_cursors[url]={"last_url":newest,"checked_at":datetime.now(timezone.utc).isoformat()}
        except Exception:continue
    for repo in cfg.get("github_releases",[]):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo): continue
        try:
            body,_,_=fetcher("https://api.github.com/repos/"+repo+"/releases?per_page=20",timeout=cfg["request_timeout_seconds"])
            releases=json.loads(body);cursor=release_cursors.get(repo);newest=None
            for rel in releases:
                if not isinstance(rel,dict) or not rel.get("html_url"): continue
                if newest is None:newest=rel["html_url"]
                if rel["html_url"]==cursor:break
                item={"title":str(rel.get("name") or rel.get("tag_name") or "GitHub release"),"url":rel["html_url"],"description":str(rel.get("body") or ""),"date":str(rel.get("published_at") or ""),"source":repo+" GitHub Releases","version":str(rel.get("tag_name") or "")}
                ingest(item)
            if newest:release_cursors[repo]=newest
        except Exception: continue
    entries=(added+existing)[:500]; cutoff=time.time()-cfg["tech_retention_days"]*86400; entries=[e for e in entries if not e.get("timestamp") or e["timestamp"]>cutoff]
    atomic_json(d/"tech_updates.json",entries); state["tech_fingerprints"]=list(seen)[-2000:];state["updated_at"]=datetime.now(timezone.utc).isoformat();atomic_json(d/"operational_state.json",state);return {"added":len(added),"total":len(entries)}

def _review_action_unlocked(payload, actor, owner_login, data_dir=DATA):
    if not owner_login or actor.lower()!=owner_login.lower():raise PermissionError("Actor is not configured owner")
    action=payload.get("action");rid=payload.get("report_id"); allowed={"approve","reject","edit","merge","recheck"}
    if action not in allowed or not isinstance(rid,str) or not re.fullmatch(r"[a-f0-9]{12}",rid):raise ValueError("Invalid review request")
    d=Path(data_dir);pending=read_json(d/"pending.json",[]);report=next((x for x in pending if x["id"]==rid),None)
    if report is None:raise ValueError("Report is no longer pending")
    if payload.get("domain") and payload["domain"].lower()!=report["domain"].lower():raise ValueError("Report domain does not match current state")
    if action=="recheck":
        report["status"]="recheck_queued";report["recheck_requested_at"]=datetime.now(timezone.utc).isoformat();atomic_json(d/"pending.json",pending);return {"status":"recheck_queued","report":report}
    if action=="edit":
        edits=payload.get("edits",{})
        if not isinstance(edits,dict) or set(edits)-{"brand","notes"}:raise ValueError("Only brand and notes may be edited")
        if "brand" in edits:report["brand"]=str(edits["brand"])[:100]
        if "notes" in edits:report["owner_notes"]=str(edits["notes"])[:1000]
        atomic_json(d/"pending.json",pending);return {"status":"edited","report":report}
    if action=="merge":
        alias=payload.get("alias");_,alias_domain=normalize_url(alias)
        report.setdefault("aliases",[]);report["aliases"]=sorted(set(report["aliases"]+[alias_domain]));atomic_json(d/"pending.json",pending);return {"status":"merged","report":report}
    domains=registry(d/"visited_domains.txt");domains.add(report["domain"]);domains.update(report.get("aliases",[]));write_registry(domains,d/"visited_domains.txt");pending.remove(report);atomic_json(d/"pending.json",pending);return {"status":"approved" if action=="approve" else "rejected","domain":report["domain"]}

def review_action(payload, actor, owner_login, data_dir=DATA):
    with write_lock(data_dir):return _review_action_unlocked(payload,actor,owner_login,data_dir)

def validate_tracker(obj):
    if not isinstance(obj,dict) or not isinstance(obj.get("tasks"),list) or not isinstance(obj.get("phases"),list):
        raise ValueError("Invalid tracker shape")
    phases=obj["phases"]
    if len(phases)!=6 or any(not isinstance(p,dict) for p in phases):
        raise ValueError("Tracker must define six phases")
    phase_ids=[p.get("id") for p in phases]
    if phase_ids!=list(range(1,7)) or any(not isinstance(p.get("name"),str) or not p["name"].strip() for p in phases):
        raise ValueError("Phase IDs/names must be 1..6 with non-empty names")
    tasks=obj["tasks"]
    if len(tasks)!=32 or any(not isinstance(t,dict) for t in tasks):
        raise ValueError("Tracker must contain 32 task records")
    ids=[t.get("id") for t in tasks]
    expected={f"RAY-{n:02d}" for n in range(1,33)}
    if len(ids)!=len(set(ids)) or set(ids)!=expected:
        raise ValueError("Tracker task IDs must be exactly RAY-01 through RAY-32")
    known=set(ids);phase_set=set(phase_ids)
    for t in tasks:
        if t.get("phase") not in phase_set:
            raise ValueError(f"Unknown phase for {t['id']}")
        if t.get("status") not in {"pending","implementation","done"}:
            raise ValueError(f"Invalid status for {t['id']}")
        deps=t.get("dependencies")
        if not isinstance(deps,list) or any(not isinstance(d,str) for d in deps):
            raise ValueError(f"Dependencies must be a list for {t['id']}")
        if len(deps)!=len(set(deps)):
            raise ValueError(f"Duplicate dependency for {t['id']}")
        if any(d not in known for d in deps):
            raise ValueError(f"Unknown dependency for {t['id']}")
        if t["id"] in deps:
            raise ValueError(f"Self dependency for {t['id']}")
        if t.get("status")=="pending":
            blocker=str(t.get("blocker","")).strip()
            if not blocker:
                raise ValueError(f"Pending task requires an exact blocker: {t['id']}")
            missing=[d for d in deps if d not in blocker]
            if missing:
                raise ValueError(f"Pending task blocker must name dependencies {missing}: {t['id']}")
        if t.get("status")=="done" and not str(t.get("evidence","")).strip():
            raise ValueError(f"Done task requires test evidence: {t['id']}")
    by_id={t["id"]:t for t in tasks}
    for t in tasks:
        if t.get("status")=="done" and any(by_id[d].get("status")!="done" for d in t["dependencies"]):
            raise ValueError(f"Done task has an incomplete dependency: {t['id']}")
    graph={t["id"]:t["dependencies"] for t in tasks};visiting=set();visited=set()
    def visit(node):
        if node in visiting:raise ValueError("Dependency cycle")
        if node in visited:return
        visiting.add(node)
        for dep in graph[node]:visit(dep)
        visiting.remove(node);visited.add(node)
    for node in graph:visit(node)
    return True

def build_pages(output_dir):
    """Assemble only the allowlisted public app and data into a Pages artifact."""
    import shutil
    out=Path(output_dir).resolve();source=ROOT/"app";public_data=ROOT/"data"
    allowed={ (ROOT/"_site").resolve(), (ROOT/"tests/runtime/pages-site").resolve() }
    if out not in allowed:raise ValueError("Pages output must be _site or tests/runtime/pages-site within the project")
    if out.exists():shutil.rmtree(out)
    (out/"data").mkdir(parents=True)
    index=(source/"index.html").read_text(encoding="utf-8-sig")
    cfg=load_config();marker='window.RAYYAN_REPOSITORY||""';pages_marker='window.RAYYAN_PAGES_URL||""';schedule_marker='window.RAYYAN_SCHEDULE_HOURS||6'
    if marker not in index or pages_marker not in index or schedule_marker not in index:raise ValueError("Pages configuration placeholders are missing")
    index=index.replace(marker,json.dumps(cfg["repository"])).replace(pages_marker,json.dumps(cfg["pages_url"])).replace(schedule_marker,json.dumps(cfg["schedule_hours"]))
    (out/"index.html").write_text(index,encoding="utf-8")
    for name in ("manifest.webmanifest","sw.js","icon.svg","icon-192.png","icon-512.png","icon-512-maskable.png"):
        shutil.copyfile(source/name,out/name)
    for name in ("pending.json","tech_updates.json","visited_domains.txt","last_discovery.json"):
        src=public_data/name
        if not src.is_file():raise FileNotFoundError(f"Required public data is missing: {name}")
        shutil.copyfile(src,out/"data"/name)
    return {"output":str(out),"files":sorted(str(f.relative_to(out)).replace("\\","/") for f in out.rglob("*") if f.is_file()),"repository":cfg["repository"]}
