import json,unittest
from contextlib import contextmanager
from pathlib import Path
from rayyan.core import normalize_url, classify_products, pakistan_signals, links_and_products, discover, review_action, write_registry, registry, validate_tracker, DEFAULTS, parse_feed, fingerprint, update_tech, parse_review_form, build_pages, discovery_query_pool, search_candidates, load_config, extract_brand_name, marketplace_signals

@contextmanager
def scratch():
 d=Path(__file__).parent/'runtime';d.mkdir(exist_ok=True)
 for name in ('pending.json','last_discovery.json','visited_domains.txt','operational_state.json','tech_updates.json'):
  try:(d/name).unlink()
  except FileNotFoundError:pass
 yield d

class CoreTests(unittest.TestCase):
 def test_normalization_and_safety(self):
  self.assertEqual(normalize_url('HTTPS://WWW.Example.com/path?utm_source=x')[1],'example.com')
  with self.assertRaises(ValueError):normalize_url('file:///etc/passwd')
  with self.assertRaises(ValueError):normalize_url('http://127.0.0.1')
 def test_classification_dedup_and_observed_share(self):
  x=classify_products([{'name':'cotton kurta','url':'a'},{'name':'Perfume','url':'b'},{'name':'duplicate','url':'a'}])
  self.assertEqual(x['observed'],2);self.assertEqual(x['clothing_pct'],50.0)
 def test_country_signals(self):
  x=pakistan_signals('Karachi, Pakistan shipping and PKR Rs 500')
  self.assertTrue(x['strong']);self.assertTrue(x['weak'])
 def test_brand_identity_and_marketplace_evidence(self):
  page='<meta content="Loom & Co" property="og:site_name"><title>Home | Store</title><script type="application/ld+json">{"@type":"Organization","name":"Organization Name"}</script>'
  self.assertEqual(extract_brand_name(page,'loom.example'),'Loom & Co')
  self.assertEqual(extract_brand_name('<title>Example Store</title>','example.com'),'Example Store')
  self.assertFalse(marketplace_signals('Pakistan clothing store shipping from Lahore')['is_marketplace'])
  signals=marketplace_signals('Our marketplace connects many third-party sellers and vendors')
  self.assertTrue(signals['is_marketplace']);self.assertTrue(signals['signals'])
 def test_jsonld_extraction(self):
  _,p=links_and_products('<script type="application/ld+json">{"@type":"Product","name":"Kurta"}</script>','https://x.example/')
  self.assertEqual(len(p),1)
 def test_fixture_discovery_dedup_failure_retry_and_review(self):
  with scratch() as td:
   d=td;calls=[];html=(Path(__file__).parent/'fixtures/store.html').read_text()
   def fixture(url,**kw):
    calls.append(url)
    if url.endswith('robots.txt'):return 'User-agent: *\nAllow: /',url,'text/plain'
    return html,url,'text/html'
   cfg={**DEFAULTS,'max_pages_per_domain':1,'max_domains_per_run':5}
   one=discover(['https://loom.example'],cfg,fixture,d,0);n=len(calls)
   two=discover(['https://loom.example'],cfg,fixture,d,0)
   self.assertEqual(one['reports_added'],1);self.assertEqual(two['skipped'],1);self.assertEqual(len(calls),n)
   r=json.loads((d/'pending.json').read_text())[0]
   with self.assertRaises(PermissionError):review_action({'report_id':r['id'],'action':'approve'},'stranger','owner',d)
   review_action({'report_id':r['id'],'action':'recheck','domain':r['domain']},'owner','owner',d)
   again=discover([],cfg,fixture,d,0)
   self.assertEqual(again.get('rechecked'),1);self.assertEqual(len(json.loads((d/'pending.json').read_text())),1)
   r=json.loads((d/'pending.json').read_text())[0]
   review_action({'report_id':r['id'],'action':'approve'},'owner','owner',d)
   self.assertEqual(registry(d/'visited_domains.txt'),{'loom.example'});self.assertEqual(json.loads((d/'pending.json').read_text()),[])
 def test_failed_crawl_retries_without_registry(self):
  with scratch() as td:
   calls=[]
   def fail(url,**kw):calls.append(url);raise OSError('fixture failure')
   out=discover(['https://fail.example'],{**DEFAULTS},fail,td,2)
   self.assertEqual(out['failed'],1);self.assertEqual(len(calls),3);self.assertFalse(registry(td/'visited_domains.txt'))
 def test_discovery_stops_at_run_budget_without_partial_candidate(self):
  from unittest.mock import patch
  with scratch() as td:
   cfg={**DEFAULTS,'search_provider':'disabled','run_budget_seconds':1}
   with patch('rayyan.core.time.monotonic',side_effect=[0,0,2]):
    out=discover(['https://not-yet-crawled.example'],cfg,lambda url,**kw:('','https://not-yet-crawled.example/','text/html'),td,0)
   self.assertTrue(out['budget_exhausted']);self.assertEqual(out['crawled'],0)
   self.assertEqual(json.loads((td/'pending.json').read_text(encoding='utf-8')),[])
 def test_feed_and_dedup_fingerprint(self):
  items=parse_feed('<rss><channel><item><title>Release 1</title><link>https://x.example/release?utm_source=a</link></item></channel></rss>','feed')
  self.assertEqual(fingerprint(items[0]),fingerprint({**items[0],'url':'https://x.example/release'}))
 def test_technology_feed_retention_prunes_expired_entries(self):
  import time
  with scratch() as td:
   entries=[{'title':'Old','url':'https://old.example','timestamp':time.time()-3*86400,'fingerprint':'old'},{'title':'Recent','url':'https://new.example','timestamp':time.time(),'fingerprint':'new'}]
   (td/'tech_updates.json').write_text(json.dumps(entries),encoding='utf-8')
   cfg={**DEFAULTS,'rss_urls':[],'github_releases':[],'tech_retention_days':1}
   result=update_tech(cfg,lambda url,**kw:('',url,'application/json'),td)
   saved=json.loads((td/'tech_updates.json').read_text(encoding='utf-8'))
   self.assertEqual(result['total'],1);self.assertEqual([x['title'] for x in saved],['Recent'])
 def test_github_issue_form_parsing(self):
  body='### Report ID\n\nabc123def456\n\n### Action\n\napprove\n\n### Current report domain\n\nloom.example\n\n### Optional brand/note/alias\n\nLoom'
  self.assertEqual(parse_review_form(body),{'report_id':'abc123def456','action':'approve','domain':'loom.example','extra':'Loom'})
  self.assertEqual(parse_review_form('report_id: abc123def456\naction: approve\ndomain: loom.example\nextra: '),{'report_id':'abc123def456','action':'approve','domain':'loom.example','extra':''})
  with self.assertRaises(ValueError):parse_review_form('### Action\n\napprove')
 def test_pages_build_allowlist_and_repository_injection(self):
  output=Path(__file__).parent/'runtime/pages-site'
  result=build_pages(output)
  self.assertEqual(len(result['files']),11)
  self.assertEqual(set(result['files']),{'index.html','manifest.webmanifest','sw.js','icon.svg','icon-192.png','icon-512.png','icon-512-maskable.png','data/pending.json','data/tech_updates.json','data/visited_domains.txt','data/last_discovery.json'})
  page=(output/'index.html').read_text(encoding='utf-8')
  self.assertIn('"shaazad007/Rayyan"',page)
  self.assertIn('"https://shaazad007.github.io/Rayyan/"',page)
  self.assertIn('scheduleHours=6',page)
  manifest=json.loads((output/'manifest.webmanifest').read_text(encoding='utf-8'))
  icon_sizes={icon['sizes'] for icon in manifest['icons']}
  self.assertIn('192x192',icon_sizes);self.assertIn('512x512',icon_sizes)
  import struct
  for icon in manifest['icons']:
   img=(output/icon['src']).read_bytes();self.assertEqual(img[:8],b'\x89PNG\r\n\x1a\n')
   width,height=struct.unpack('>II',img[16:24]);self.assertEqual((width,height),(int(icon['sizes'].split('x')[0]),)*2)
  self.assertIn('rayyan-shell-v2',(output/'sw.js').read_text(encoding='utf-8'))
  self.assertFalse((output/'dashboard.html').exists());self.assertFalse((output/'config').exists());self.assertFalse((output/'.env').exists())
 def test_review_ui_explains_empty_queue_and_submits_issue_template(self):
  page=(Path(__file__).parents[1]/'app'/'index.html').read_text(encoding='utf-8-sig')
  self.assertIn('Approve',page);self.assertIn('Reject',page);self.assertIn('Recheck',page)
  self.assertIn('No pending reports',page);self.assertIn('template=rayyan-review.yml',page)
  self.assertIn('aria-label="Review actions"',page)
  self.assertIn('These controls are inactive until a report exists.',page)
 def test_discover_ui_prioritizes_automatic_results_and_real_run_metrics(self):
  page=(Path(__file__).parents[1]/'app'/'index.html').read_text(encoding='utf-8-sig')
  for label in ('Automatic discovery','Candidate domains found','Successful crawls','Duplicate domains skipped','Crawl failures','Search queries run','Search source errors','Pending owner review','Last completed run','Next expected run','Run discovery now in GitHub Actions','discovery_sources'):
   self.assertIn(label,page)
  self.assertNotIn('id="url"',page)
  self.assertIn('x.category',page);self.assertIn('x.availability',page)
 def test_default_search_is_keyless_and_enabled_from_central_config(self):
  cfg=load_config(environ={})
  self.assertEqual(cfg['search_provider'],'mediawiki')
  self.assertIn('Keyless MediaWiki search is enabled by default', (Path(__file__).parents[1]/'README.md').read_text(encoding='utf-8-sig'))
  self.assertTrue(cfg['readiness']['search'])
  self.assertFalse(cfg['readiness']['ai'])
  self.assertEqual(len(cfg['rss_urls']),3);self.assertEqual(len(cfg['github_releases']),10)
  self.assertEqual(cfg['max_domains_per_run'],10);self.assertEqual(cfg['max_pages_per_domain'],6)
  self.assertEqual(cfg['request_timeout_seconds'],5);self.assertEqual(cfg['run_budget_seconds'],420)
 def test_workflow_actions_are_pinned_to_full_commits(self):
  import re
  workflow_dir=Path(__file__).parents[1]/'.github'/'workflows'
  refs=[m.group(1) for p in workflow_dir.glob('*.yml') for m in re.finditer(r'^\s*uses:\s*([^\s#]+)',p.read_text(encoding='utf-8-sig'),re.M)]
  self.assertTrue(refs)
  self.assertTrue(all(re.fullmatch(r'[^@]+@[0-9a-f]{40}',ref) for ref in refs),refs)
 def test_pwa_refreshes_data_when_owner_returns_to_app(self):
  import re
  app=(Path(__file__).parents[1]/"app"/"index.html").read_text(encoding="utf-8-sig")
  script=re.search(r"<script>(.*?)</script>",app,re.S).group(1)
  self.assertIn('document.addEventListener("visibilitychange"',script)
  self.assertIn('document.visibilityState==="visible"',script)
  sw=(Path(__file__).parents[1]/"app"/"sw.js").read_text(encoding="utf-8-sig")
  self.assertIn("fetch(e.request)",sw)
  self.assertIn('u.pathname.includes("/data/")',sw)
  self.assertIn("caches.match(e.request)",sw)

 def test_app_renders_before_waiting_for_published_data(self):
  import re
  app=(Path(__file__).parents[1]/'app'/'index.html').read_text(encoding='utf-8-sig')
  script=re.search(r'<script>(.*?)</script>',app,re.S).group(1)
  self.assertIn('}render();loadData();document.addEventListener("visibilitychange"',script)
  self.assertIn('navigator.serviceWorker.register("./sw.js")',script)
  self.assertIn('Local file preview cannot read published data files',script)
  self.assertIn('No reports published yet',script)
  self.assertIn('Run discovery in GitHub Actions',script)
  self.assertIn('No technology updates published yet',script)
  self.assertNotIn('until an official source is configured',script)
 def test_public_directory_and_github_release_adapters(self):
  with scratch() as td:
   html=(Path(__file__).parent/'fixtures/store.html').read_text()
   def f(url,**kw):
    if 'directory.example' in url:return '<a href="https://loom.example/fashion-brand">Loom</a>',url,'text/html'
    if url.endswith('robots.txt'):return 'User-agent: *\nAllow: /',url,'text/plain'
    return html,url,'text/html'
   cfg={**DEFAULTS,'search_provider':'disabled','directory_urls':['https://directory.example/brands'],'max_pages_per_domain':1,'max_domains_per_run':4}
   out=discover(config=cfg,fetcher=f,data_dir=td,retries=0)
   self.assertEqual(out['reports_added'],1)
   def releases(url,**kw):return '[{"name":"Agent v2","tag_name":"v2","html_url":"https://github.com/a/b/releases/tag/v2","published_at":"2026-12-01"}]',url,'application/json'
   result=update_tech({**cfg,'github_releases':['a/b'],'rss_urls':['https://feed.one/rss','https://feed.two/rss'],'readiness':{'ai':False,'search':False}},lambda url,**kw: releases(url) if 'github.com' in url else ('<rss><channel><item><title>Same event</title><link>https://example.org/event</link></item></channel></rss>',url,'application/rss+xml'),td)
   self.assertEqual(result['added'],2)
   entry=next(x for x in json.loads((td/'tech_updates.json').read_text(encoding='utf-8')) if x['title']=='Same event')
   self.assertIn('یہ',entry['summary_ur']);self.assertEqual(len(entry['citations']),2)
   self.assertEqual(entry['category'],'Emerging technology');self.assertEqual(entry['availability'],'Not stated in source')
   release=next(x for x in json.loads((td/'tech_updates.json').read_text(encoding='utf-8')) if x['title']=='Agent v2')
   self.assertEqual(release['category'],'AI agents');self.assertEqual(release['source'],'a/b GitHub Releases')
   state=json.loads((td/'operational_state.json').read_text(encoding='utf-8'))
   self.assertEqual(set(state['tech_feed_cursors']),{'https://feed.one/rss','https://feed.two/rss'});self.assertEqual(state['release_cursors']['a/b'],'https://github.com/a/b/releases/tag/v2')
   again=update_tech({**cfg,'readiness':{'ai':False,'search':False}},lambda url,**kw: releases(url) if 'github.com' in url else ('<rss><channel><item><title>Same event</title><link>https://example.org/event</link></item></channel></rss>',url,'application/rss+xml'),td)
   self.assertEqual(again['added'],0)
 def test_autonomous_query_pool_covers_english_urdu_and_roman_urdu(self):
  pool=discovery_query_pool(DEFAULTS);languages={q['language'] for q in pool}
  self.assertTrue({'en','ur','roman_ur'}<=languages)
  self.assertGreater(len(pool),100)
  self.assertTrue(any('Karachi' in q['query'] for q in pool))
  self.assertTrue(any('کراچی' in q['query'] for q in pool))
  self.assertTrue(any('Pakistan ke kapron' in q['query'] for q in pool))
  self.assertEqual({q['language'] for q in pool[:3]},{'en','ur','roman_ur'})
 def test_default_autodiscovery_searches_rotates_and_skips_pending_domains(self):
  from urllib.parse import urlsplit,parse_qs
  with scratch() as td:
   cfg={**DEFAULTS,'search_queries_per_run':1,'search_results_per_query':2,'max_pages_per_domain':1,'max_domains_per_run':4}
   calls=[];html=(Path(__file__).parent/'fixtures/store.html').read_text(encoding='utf-8')
   def fixture(url,**kw):
    calls.append(url)
    if 'wikipedia.org/w/api.php' in url:
     q=parse_qs(urlsplit(url).query)
     return json.dumps({'query':{'pages':[{'title':'Pakistani brands list','canonicalurl':'https://en.wikipedia.org/wiki/Pakistani_brands','extlinks':[{'*':'https://loom.example/'}]}]}}),url,'application/json'
    if url.endswith('robots.txt'):return 'User-agent: *\nAllow: /',url,'text/plain'
    return html,url,'text/html'
   first=discover(config=cfg,fetcher=fixture,data_dir=td,retries=0)
   report=json.loads((td/'pending.json').read_text(encoding='utf-8'))[0]
   self.assertEqual(report['brand'],'Example Loom');self.assertFalse(report['marketplace']['is_marketplace'])
   self.assertEqual(first['search_queries'],1);self.assertEqual(first['candidate_links'],1)
   self.assertIn('https://en.wikipedia.org/wiki/Pakistani_brands',report['discovery_sources'])
   self.assertEqual(report['products']['observed'],3)
   target_requests=sum('loom.example' in c for c in calls);self.assertEqual(target_requests,2)
   second=discover(config=cfg,fetcher=fixture,data_dir=td,retries=0)
   self.assertEqual(second['skipped'],1)
   self.assertEqual(sum('loom.example' in c for c in calls),target_requests)
   state=json.loads((td/'operational_state.json').read_text(encoding='utf-8'))
   self.assertEqual(state['source_cursors']['query_pool'],2)
 def test_marketplace_reports_remain_uncertain_for_manual_review(self):
  with scratch() as td:
   page='''<title>Fashion House Directory</title><p>Pakistan shipping. Marketplace with third-party sellers.</p>
   <script type="application/ld+json">{"@type":"Product","name":"Cotton kurta","url":"https://directory.example/p/1"}</script>
   <script type="application/ld+json">{"@type":"Product","name":"Lawn fabric suit","url":"https://directory.example/p/2"}</script>'''
   def fixture(url,**kw):
    if url.endswith('robots.txt'):return 'User-agent: *\nAllow: /',url,'text/plain'
    return page,url,'text/html'
   out=discover(['https://directory.example'],{**DEFAULTS,'search_provider':'disabled','max_pages_per_domain':1},fixture,td,0)
   report=json.loads((td/'pending.json').read_text(encoding='utf-8'))[0]
   self.assertEqual(out['reports_added'],1);self.assertEqual(report['brand'],'Fashion House Directory')
   self.assertTrue(report['marketplace']['is_marketplace']);self.assertEqual(report['status'],'uncertain')
 def test_search_adapter_paginates_and_extracts_only_safe_external_sites(self):
  from urllib.parse import urlsplit,parse_qs
  cfg={**DEFAULTS,'search_queries_per_run':1,'search_results_per_query':2};pool=discovery_query_pool(cfg)
  state={'source_cursors':{'query_pool':0,'query_offsets':{}}};seen=[]
  def fixture(url,**kw):
   q=parse_qs(urlsplit(url).query);seen.append(int(q.get('gsroffset',['0'])[0]))
   return json.dumps({'query':{'pages':[{'title':'Fashion','canonicalurl':'https://en.wikipedia.org/wiki/Fashion','extlinks':[{'*':'https://brand.example/collections'},{'*':'https://en.wikipedia.org/wiki/Fashion'},{'*':'javascript:alert(1)'}]}]}}),url,'application/json'
  found,meta=search_candidates(cfg,state,fixture,lambda _:None)
  self.assertEqual(found,['https://brand.example/'])
  state['source_cursors']['query_pool']=0
  search_candidates(cfg,state,fixture,lambda _:None)
  self.assertEqual(seen,[0,2]);self.assertEqual(meta['query_results'],1)
 def test_tracker_schema(self):
  import re
  text=(Path(__file__).parents[1]/'dashboard.html').read_text(encoding='utf-8-sig');obj=json.loads(re.search(r'<script id="task-data" type="application/json">(.*?)</script>',text,re.S).group(1));self.assertTrue(validate_tracker(obj))
  cases=[]
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-32')['id']='RAY-33';cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-30')['status']='complete';cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-31')['blocker']='';cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-31')['blocker']='Waiting for config.';cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-01')['evidence']='';cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-02')['dependencies']=['NOT-A-TASK'];cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-01')['dependencies']=['RAY-02'];cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-30')['status']='done';cases.append(invalid)
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-31')['phase']=7;cases.append(invalid)
  for invalid in cases:
   with self.assertRaises(ValueError):validate_tracker(invalid)
 def test_dashboard_tracker_admin_contract(self):
  page=(Path(__file__).parents[1]/'dashboard.html').read_text(encoding='utf-8-sig')
  for contract in ('showOpenFilePicker','createWritable','getFile()','baselineHtml','Pending task requires','task.status===\'pending\'','dependencies.map','notes','replace(/</g','replace(/</g,\'\\\\u003c\')','canonicalHtml(disk)!==baselineHtml'):
   self.assertIn(contract,page)

if __name__=='__main__':unittest.main()
