import json,unittest
from contextlib import contextmanager
from pathlib import Path
from rayyan.core import normalize_url, classify_products, pakistan_signals, links_and_products, discover, review_action, write_registry, registry, validate_tracker, DEFAULTS, parse_feed, fingerprint, update_tech, parse_review_form, build_pages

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
 def test_feed_and_dedup_fingerprint(self):
  items=parse_feed('<rss><channel><item><title>Release 1</title><link>https://x.example/release?utm_source=a</link></item></channel></rss>','feed')
  self.assertEqual(fingerprint(items[0]),fingerprint({**items[0],'url':'https://x.example/release'}))
 def test_github_issue_form_parsing(self):
  body='### Report ID\n\nabc123def456\n\n### Action\n\napprove\n\n### Current report domain\n\nloom.example\n\n### Optional brand/note/alias\n\nLoom'
  self.assertEqual(parse_review_form(body),{'report_id':'abc123def456','action':'approve','domain':'loom.example','extra':'Loom'})
  self.assertEqual(parse_review_form('report_id: abc123def456\naction: approve\ndomain: loom.example\nextra: '),{'report_id':'abc123def456','action':'approve','domain':'loom.example','extra':''})
  with self.assertRaises(ValueError):parse_review_form('### Action\n\napprove')
 def test_pages_build_allowlist_and_repository_injection(self):
  output=Path(__file__).parent/'runtime/pages-site'
  result=build_pages(output)
  self.assertEqual(len(result['files']),7)
  self.assertEqual(set(result['files']),{'index.html','manifest.webmanifest','sw.js','data/pending.json','data/tech_updates.json','data/visited_domains.txt','data/last_discovery.json'})
  page=(output/'index.html').read_text(encoding='utf-8')
  self.assertIn('"shaazad007/Rayyan"',page)
  self.assertIn('"https://shaazad007.github.io/Rayyan/"',page)
  self.assertFalse((output/'dashboard.html').exists());self.assertFalse((output/'config').exists());self.assertFalse((output/'.env').exists())
 def test_review_ui_explains_empty_queue_and_submits_issue_template(self):
  page=(Path(__file__).parents[1]/'app'/'index.html').read_text(encoding='utf-8-sig')
  self.assertIn('Approve',page);self.assertIn('Reject',page);self.assertIn('Recheck',page)
  self.assertIn('No pending reports',page);self.assertIn('template=rayyan-review.yml',page)
  self.assertIn('aria-label="Review actions"',page)
  self.assertIn('These controls are inactive until a report exists.',page)
 def test_workflow_actions_are_pinned_to_full_commits(self):
  import re
  workflow_dir=Path(__file__).parents[1]/'.github'/'workflows'
  refs=[m.group(1) for p in workflow_dir.glob('*.yml') for m in re.finditer(r'^\s*uses:\s*([^\s#]+)',p.read_text(encoding='utf-8-sig'),re.M)]
  self.assertTrue(refs)
  self.assertTrue(all(re.fullmatch(r'[^@]+@[0-9a-f]{40}',ref) for ref in refs),refs)
 def test_app_renders_before_waiting_for_published_data(self):
  import re
  app=(Path(__file__).parents[1]/'app'/'index.html').read_text(encoding='utf-8-sig')
  script=re.search(r'<script>(.*?)</script>',app,re.S).group(1)
  self.assertIn('}render();loadData();if("serviceWorker"',script)
  self.assertIn('Local file preview cannot read published data files',script)
 def test_public_directory_and_github_release_adapters(self):
  with scratch() as td:
   html=(Path(__file__).parent/'fixtures/store.html').read_text()
   def f(url,**kw):
    if 'directory.example' in url:return '<a href="https://loom.example/fashion-brand">Loom</a>',url,'text/html'
    if url.endswith('robots.txt'):return 'User-agent: *\nAllow: /',url,'text/plain'
    return html,url,'text/html'
   cfg={**DEFAULTS,'directory_urls':['https://directory.example/brands'],'max_pages_per_domain':1,'max_domains_per_run':4}
   out=discover(config=cfg,fetcher=f,data_dir=td,retries=0)
   self.assertEqual(out['reports_added'],1)
   def releases(url,**kw):return '[{"name":"Agent v2","tag_name":"v2","html_url":"https://github.com/a/b/releases/tag/v2","published_at":"2026-12-01"}]',url,'application/json'
   result=update_tech({**cfg,'github_releases':['a/b'],'rss_urls':['https://feed.one/rss','https://feed.two/rss'],'readiness':{'ai':False,'search':False}},lambda url,**kw: releases(url) if 'github.com' in url else ('<rss><channel><item><title>Same event</title><link>https://example.org/event</link></item></channel></rss>',url,'application/rss+xml'),td)
   self.assertEqual(result['added'],2)
   entry=next(x for x in json.loads((td/'tech_updates.json').read_text(encoding='utf-8')) if x['title']=='Same event')
   self.assertIn('یہ',entry['summary_ur']);self.assertEqual(len(entry['citations']),2)
 def test_tracker_schema(self):
  import re
  text=(Path(__file__).parents[1]/'dashboard.html').read_text(encoding='utf-8-sig');obj=json.loads(re.search(r'<script id="task-data" type="application/json">(.*?)</script>',text,re.S).group(1));self.assertTrue(validate_tracker(obj))
  invalid=json.loads(json.dumps(obj));next(t for t in invalid['tasks'] if t['id']=='RAY-30')['status']='done'
  with self.assertRaises(ValueError):validate_tracker(invalid)

if __name__=='__main__':unittest.main()
