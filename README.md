# Naroth

**The Software Factory | Repository layout preview**

Naroth is an experimental local intelligence and autonomous software development system.

This branch is a clean browsing layout of the source snapshot at [`6fc3aff`](https://github.com/Reblebro/Naroth/commit/6fc3affb740b849e1adc4ebc00d7cca4fde69577). It is not a release or a replacement for `main`.

## Repository navigation

| Area | Location |
| --- | --- |
| Complete source and development history documentation | [source/](source/) |
| Project overview and existing runtime entry points | [source/README.md](source/README.md) |
| Development and coordination evidence | [source/collaboration/](source/collaboration/) |
| Deployment | [source/deployment/](source/deployment/) |
| Mobile companion | [source/ios-companion/](source/ios-companion/) |
| Model checkpoints | [source/seed/](source/seed/) |
| Independent self-development checks | [source/selfdev_checks/](source/selfdev_checks/) |
| Original CI definitions (inactive on this preview) | [source/.github/workflows/](source/.github/workflows/) |
| Version history | [CHANGELOG.md](CHANGELOG.md) |
| Downloads | [Releases](https://github.com/Reblebro/Naroth/releases) |

## Status

The entire original Git tree is retained byte-for-byte in `source/`, including every regression test, model, executable mode, installer, and workflow definition. No source or evidence has been deleted. The working `main` branch remains the authoritative development and deployment branch.

This preview must not be merged or made the default branch without migrating CI paths, updater/packaging references, and protected evaluation paths, followed by cumulative validation. It intentionally does not run CI or publish releases.
