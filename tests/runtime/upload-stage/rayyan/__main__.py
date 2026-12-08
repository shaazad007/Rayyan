import argparse
import json
import re
from .core import ROOT, build_pages, load_config, discover, update_tech, validate_tracker

def main():
    parser=argparse.ArgumentParser(prog="rayyan")
    commands=parser.add_subparsers(dest="command",required=True)
    commands.add_parser("check-config")
    commands.add_parser("discover")
    commands.add_parser("tech")
    commands.add_parser("demo")
    commands.add_parser("validate-dashboard")
    build=commands.add_parser("build-pages");build.add_argument("--output",default="_site")
    args=parser.parse_args()
    if args.command=="check-config":
        c=load_config()
        print(json.dumps({"valid":True,"repository":c["repository"],"owner_login":c["owner_login"],"default_branch":c["default_branch"],"visibility":c["visibility"],"pages_url":c["pages_url"],"providers":{"search":c["search_provider"],"ai":c["ai_provider"]},"readiness":c["readiness"],"settings_file":"config/settings.json"},indent=2))
    elif args.command=="validate-dashboard":
        text=(ROOT/"dashboard.html").read_text(encoding="utf-8-sig")
        match=re.search(r'<script id="task-data" type="application/json">(.*?)</script>',text,re.S)
        obj=json.loads(match.group(1));validate_tracker(obj)
        print(f"valid: {len(obj['tasks'])} tasks, {len(obj['phases'])} phases")
    elif args.command=="demo":
        from .fixtures import demo
        print(json.dumps(demo(),indent=2))
    elif args.command=="discover":print(json.dumps(discover(),indent=2))
    elif args.command=="tech":print(json.dumps(update_tech(),indent=2))
    else:print(json.dumps(build_pages(args.output),indent=2))

if __name__=="__main__":main()
