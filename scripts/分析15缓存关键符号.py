#!/usr/bin/env python3
"""比较目标 19F77 dyld 声明与本机 iOS16.5 SDK TAPI；只做静态符号存在性盘点。"""
from pathlib import Path
import argparse, json, re, sys
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'build/sdk15.5_tbds'
SDK=Path('/opt/theos/sdks/iPhoneOS16.5.sdk')
PAIRS={
 'UIKit':('/System/Library/Frameworks/UIKit.framework/UIKit','System/Library/Frameworks/UIKit.framework/UIKit.tbd'),
 'SwiftUI':('/System/Library/Frameworks/SwiftUI.framework/SwiftUI','System/Library/Frameworks/SwiftUI.framework/SwiftUI.tbd'),
 'WidgetKit':('/System/Library/Frameworks/WidgetKit.framework/WidgetKit','System/Library/Frameworks/WidgetKit.framework/WidgetKit.tbd'),
 'StoreKit':('/System/Library/Frameworks/StoreKit.framework/StoreKit','System/Library/Frameworks/StoreKit.framework/StoreKit.tbd'),
 'Foundation':('/System/Library/Frameworks/Foundation.framework/Foundation','System/Library/Frameworks/Foundation.framework/Foundation.tbd'),
 'CoreFoundation':('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation','System/Library/Frameworks/CoreFoundation.framework/CoreFoundation.tbd'),
 'Network':('/System/Library/Frameworks/Network.framework/Network','System/Library/Frameworks/Network.framework/Network.tbd'),
 'libswiftNetwork':('/usr/lib/swift/libswiftNetwork.dylib','usr/lib/swift/libswiftNetwork.tbd'),
 'libswiftUIKit':('/usr/lib/swift/libswiftUIKit.dylib','usr/lib/swift/libswiftUIKit.tbd'),
}

def symbols(path, install_name=None):
 text=path.read_text(errors='replace')
 result=set()
 # TAPI files can contain several concatenated documents, each with a different install name.
 for document in re.split(r'(?m)(?=^--- !tapi-tbd)', text):
  if not document.strip(): continue
  install = re.search(r"(?m)^install-name:\s*['\"]?([^'\"\n]+)", document)
  if install_name and (not install or install.group(1).strip() != install_name): continue
  targets = re.search(r'(?m)^targets:\s*\[([^\]]+)\]', document)
  if install_name and targets and 'arm64-ios' not in targets.group(1) and 'arm64e-ios' not in targets.group(1): continue
  section=document.split('exports:',1)[1] if 'exports:' in document else ''
  for array in re.findall(r'symbols:\s*\[(.*?)\]',section,re.S):
   for raw in array.split(','):
    name=raw.strip().strip("'\"").lstrip('_')
    if name and not name.startswith('$ld$'): result.add(name)
 return result

def main():
 parser=argparse.ArgumentParser()
 parser.add_argument('--sdk',type=Path,default=SDK)
 parser.add_argument('--cache-dir',type=Path,default=CACHE)
 parser.add_argument('--out',type=Path,default=ROOT/'build/15-缓存差异/SDK15.5_vs_16.5_关键符号.json')
 args=parser.parse_args()
 sdk_root=args.sdk; cache_root=args.cache_dir
 rows=[]
 for name,(install_name,sdk_rel) in PAIRS.items():
  cache_leaf=install_name.rsplit('/',1)[-1]+'.tbd'
  p15=cache_root/cache_leaf
  if not p15.exists(): p15=cache_root/'按安装路径'/(install_name.lstrip('/')+'.tbd')
  p16=sdk_root/sdk_rel
  if not p15.exists() or not p16.exists():
   rows.append({'library':name,'status':'missing declaration','cacheDeclaration':str(p15),'sdkDeclaration':str(p16),'cacheExists':p15.exists(),'sdkExists':p16.exists()})
   continue
  old=symbols(p15,install_name); new=symbols(p16,install_name); missing=sorted(new-old)
  rows.append({'library':name,'cache15Declarations':len(old),'sdk16Declarations':len(new),'sdk16AbsentFrom15':len(missing),'missingSample':missing[:80]})
  print(f'{name}: 15.5 declarations={len(old)}, iOS16.5 SDK declarations={len(new)}, SDK16-only names={len(missing)}')
  for value in missing[:12]: print('  absent in 15.5 cache:',value)
 out=args.out
 out.parent.mkdir(parents=True,exist_ok=True)
 out.write_text(json.dumps({'scope':'link/export declaration comparison only; not API behavior/ABI compatibility','target':'iPhone14,3 iOS15.5 19F77 RootHide','reference':str(sdk_root),'results':rows},ensure_ascii=False,indent=2)+'\n')
 print('report:',out)
if __name__=='__main__': main()
