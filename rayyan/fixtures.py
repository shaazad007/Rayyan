"""Offline fixture runner for safe end-to-end smoke demos."""
from pathlib import Path
from .core import discover, update_tech, DEFAULTS
ROOT=Path(__file__).resolve().parents[1]
def demo():
 d=ROOT/"data"/"demo";fixture=(ROOT/"tests"/"fixtures"/"store.html").read_text(encoding="utf-8")
 d.mkdir(parents=True,exist_ok=True)
 for name in ("pending.json","last_discovery.json","visited_domains.txt"):
  try:(d/name).unlink()
  except FileNotFoundError:pass
 def fetcher(url,timeout=10,limit=1_000_000):
  if url.endswith("robots.txt"):return ("User-agent: *\nAllow: /","https://loom.example/robots.txt","text/plain")
  return fixture,url,"text/html"
 config={**DEFAULTS,"seed_urls":["https://loom.example"],"max_pages_per_domain":5,"max_domains_per_run":2,"rss_urls":[],"readiness":{"ai":False,"search":False}}
 return {"discovery":discover(config["seed_urls"],config,fetcher,d,retries=0),"note":"Fixture mode writes only to data/demo."}
