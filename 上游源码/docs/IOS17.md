# iOS 17

`dev.px86.encore-lite17` runs App Store apps that require up to iOS 18 on iOS 17.0 to 17.3.1, on rootless (`iphoneos-arm64`) and RootHide
(`iphoneos-arm64e`) jailbreaks.
It shares the installer hook, the patcher and the control app with the package for iOS 16 ([TWEAK.md](TWEAK.md)); what differs is built
with `ENCORE_SYSTEM=17` or is in [tweak/ios17](../tweak/ios17). Without that definition the iOS 16 package keeps its behaviour, except that
the control app's menu for a patched app also offers to open it.

It needs ElleKit, AppSync Unified, ldid and launchctl. SpringBoard has to be restarted once after AppSync Unified is installed.

## Tested

| System | Device | |
|---|---|---|
| iOS 17.0 | iPhone 12 mini, Dopamine | ChatGPT, Claude, Gemini, Google Meet, Life Time, Muse, Perplexity and Slack open |
| iOS 17.1.1 | iPhone 15 Pro, Dopamine | 0.4.11 installs and patches ChatGPT, Claude, FlashScore, Google Calendar, Grok, Mastodon, Muse, Perplexity and Shazam; what 0.4.11 fixes was tested on 17.0 only |
| iOS 17.2.1 | iPhone 15 Pro Max, RootHide | Claude opens with 0.4.12; nothing else was reported |
| iOS 17.2 to 17.3.1, rootless | none | never ran |
| iOS 17.3, 17.3.1 | none | the library is built from the system's exports, and never ran with 0.4.12 |

That an app opens does not say that all of it works. Known problems: Airalo ends itself in its payment library, ChatGPT's widget exceeds
the memory limit, and features that need a whole framework of iOS 18, such as Vision's new requests, are not there.
Apps that require iOS 26 cannot run.

## What differs from iOS 16

- **Nothing is patched by itself.** `encore-patch requests` does what the control app asks for and keeps its list; it runs when an app is
  installed or a request arrives. There is no hook in SpringBoard or CommCenter.
- **Apps that work are kept.** The App Store offers versions for iOS 18 also for installed apps. The hook refuses one that would replace an
  app that works on this iOS, unless the update was started in the control app ("Apps You Can Update"). That leaves
  `/private/var/tmp/encore-update.<bundle id>`, which counts for a day and is removed after the update.
  An app without its program file is the App Store's stand-in for a download, not an app that works, and is not kept.
  To make that list, the control app asks Apple's public lookup service (`itunes.apple.com/lookup`) what the apps with an update need.
- **Crash reporters are refused from 17.2 on.** Since iOS 17.2 the kernel can end an app whose crash reporter asks for its exceptions the usual
  way; Claude was gone at launch. `compat/ExceptionPorts17.c` answers such a request with an error, only in the libraries for 17.2 and 17.3.
- **Previous versions are noted.** `versions.plist`, in the state folder, has the version of each app and the ones before, with the
  App Store's identifier of the version.
- **A library for each system.** 17.0, 17.1, 17.2 and 17.3 each have their own `EncoreApps16.dylib` (the name the shims look for). iOS 17
  already has much of what iOS 16 lacks, such as Observation and SwiftData, and a type that exists twice breaks apps, so a library
  never has a type its system has.
- **Swift's hook sections are renamed.** An app can bring its own conformance lookups in a section named after the Swift runtime,
  `__swift60_hooks` or later. iOS 17's runtime reads `__swift59_hooks`, so the patcher gives the section that name (Claude).
- **Names with a pack of conformances are rewritten.** iOS 17's Swift cannot read `HX` in a mangled type name.
  [PackNames17.cpp](../tweak/ios17/compat/PackNames17.cpp) finds where the list starts, and `compat.c` writes it the older way.
- **The list of apps is asked for again when the control app opens**, and `requests` waits up to 15 minutes for an app that is still arriving:
  launchd only tells of new folders, not of what lands in one later. An app whose Info.plist asks for a newer iOS than its program does is
  listed too, as one that needs no patch.
- **UIKit gives up earlier on icon names it does not list**, before it asks the catalog, so `SymbolNames.m` also answers in `_UIAssetManager`.
- **Not every fix for iOS 16 belongs here.** `SymbolTransforms.m` must stay out: iOS 17 applies the transform itself, and icons come out moved
  or blank with it. `OpusAudio.m`, `SceneIdentifier.m`, `DataSourceInvalidation.m`, `WeakReferences.c` and `missing/runtime/ClassNames.cpp`
  repair what iOS 17.0 does right by itself.
- **The control app gets permission for the network.** iPhones made for mainland China ask for each app, but may not ask for one that a
  jailbreak installed. `encore-patch network` allows it once, on those iPhones only; `encore-patch network always` does it on any.
  This has not been tried on such an iPhone.
- decrypt.day downloads, exporting an app as an IPA, TestFlight betas, and the App Store page without its "Requires iOS" banner are for iOS 16 only.

`/private/var/tmp/encore-installer.off` turns the hook off, as on iOS 16.

## Building it

On an Apple silicon Mac with Xcode, `ldid`, `ipsw` and Python 3 with NumPy:

```
scripts/modern/swiftrt/fetch_sources.sh                          Swift's sources, for RangeSet
ipsw extract --dyld --dyld-arch arm64e --remote <url of .ipsw>   the shared cache of iOS 17.0, 17.1, 17.2, 17.3 and 18.6
python3 tweak/ios17/reference.py 17.0 <folder of the cache>      once for each of them: what that system exports
python3 tweak/ios17/build_compat.py 17.0                         once for each of 17.0 to 17.3: its library
python3 tweak/ios17/package.py                                   build/ios17/dev.px86.encore-lite17_<version>_iphoneos-arm64.deb
```

`package.py --roothide` makes the package for RootHide (`iphoneos-arm64e`). It ran on iOS 17.2.1.
`package.py 17.0` makes a test package for one system only. The version is in `tweak/ios17/package/control`.

`build_compat.py` compiles the shims this repository has for iOS 16 together with [tweak/ios17/compat](../tweak/ios17/compat), and exports
what the SDK or iOS 18.6 has and the system lacks. `salvage.py` and `without_dups.py` leave out declarations the system has.

## Finding what is missing

```
encore-patch needs > needs.tsv                      on the phone: every name the installed apps for a newer iOS count on
python3 tweak/ios17/needs.py needs.tsv 17.0 17.1    those that neither the system nor the library has, most wanted first
python3 tweak/ios17/coverage.py 17.0                how much of shims/missing/wanted.txt is covered
```
