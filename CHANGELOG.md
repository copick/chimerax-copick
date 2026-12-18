# Changelog

## [2.0.0-alpha.8](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v2.0.0-alpha.7...chimerax-copick-v2.0.0-alpha.8) (2026-12-18)


### 🐞 Bug Fixes

* support PySide6 (ChimeraX 1.13) ([#134](https://github.com/copick/chimerax-copick/issues/134)) ([980be47](https://github.com/copick/chimerax-copick/commit/980be471db80e2b44726467d422ec9bd6be9d05a))

## [2.0.0-alpha.7](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v2.0.0-alpha.6...chimerax-copick-v2.0.0-alpha.7) (2026-10-16)


### ✨ Features

* colour filaments by object, and filament transparency (v2.0) ([#126](https://github.com/copick/chimerax-copick/issues/126)) ([2d7821f](https://github.com/copick/chimerax-copick/commit/2d7821f27f624a7d0122f0b543886b0926fc17a5))


### 🐞 Bug Fixes

* duplicate filament sets, meshes and segmentations (v2.0) ([#124](https://github.com/copick/chimerax-copick/issues/124)) ([c323172](https://github.com/copick/chimerax-copick/commit/c32317211fe20d8ae9f7475acf4f09c9a241a0fc))
* require copick-shared-ui 2.0.0a4 ([#132](https://github.com/copick/chimerax-copick/issues/132)) ([e358c24](https://github.com/copick/chimerax-copick/commit/e358c24a6469c29b1177204641eaf4e5f270eef0))


### ⚙ Continuous Integration

* v2.0 release PR titles without the branch scope ([#129](https://github.com/copick/chimerax-copick/issues/129)) ([644c279](https://github.com/copick/chimerax-copick/commit/644c279469d3f7334fd405c3f02dbb313de40e28))

## [2.0.0-alpha.6](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v2.0.0-alpha.5...chimerax-copick-v2.0.0-alpha.6) (2026-10-06)


### 🐞 Bug Fixes

* keep the view's mode and object labels up to date (v2.0) ([#120](https://github.com/copick/chimerax-copick/issues/120)) ([431035b](https://github.com/copick/chimerax-copick/commit/431035b902442afec0e7966880c811f474af245e))

## [2.0.0-alpha.5](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v2.0.0-alpha.4...chimerax-copick-v2.0.0-alpha.5) (2026-10-06)


### ✨ Features

* filaments, instance and panoptic segmentations, Copick Edit toolbar and Annotate window (v2.0) ([#112](https://github.com/copick/chimerax-copick/issues/112)) ([f463801](https://github.com/copick/chimerax-copick/commit/f4638014c7c12bbe21dbad242918d6d81ad9e577))


### 🐞 Bug Fixes

* keep pick shifts, and default score and id for new picks (v2.0) ([#110](https://github.com/copick/chimerax-copick/issues/110)) ([b53ba98](https://github.com/copick/chimerax-copick/commit/b53ba986f73416039714bd00a3d704d9f1b6e7e7))

## [2.0.0-alpha.4](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v2.0.0-alpha.3...chimerax-copick-v2.0.0-alpha.4) (2026-10-06)


### 🐞 Bug Fixes

* bump the version of prereleases in src/version.py ([#113](https://github.com/copick/chimerax-copick/issues/113)) ([31474db](https://github.com/copick/chimerax-copick/commit/31474db8b30b87e978f3b530f1f6e75826ffa8fb))

## [2.0.0-alpha.3](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v2.0.0-alpha.2...chimerax-copick-v2.0.0-alpha.3) (2026-10-02)


### ✨ Features

* keep several tomograms of a run loaded and switch between them (v2.0) ([#106](https://github.com/copick/chimerax-copick/issues/106)) ([e61c45f](https://github.com/copick/chimerax-copick/commit/e61c45fbadcf1e62e7ea55f1f84a2f224e7c4adf))

## [2.0.0-alpha.2](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v2.0.0-alpha.1...chimerax-copick-v2.0.0-alpha.2) (2026-10-02)


### ✨ Features

* Spotlight local context visualization mode (v2.0) ([#101](https://github.com/copick/chimerax-copick/issues/101)) ([58c0770](https://github.com/copick/chimerax-copick/commit/58c07709939a22d06af5f0b6ed319625e466d846))

## [2.0.0-alpha.1](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.12.1...chimerax-copick-v2.0.0-alpha.1) (2026-08-18)


### ⚠ BREAKING CHANGES

* adopt the copick 2.0 alpha stack ([#92](https://github.com/copick/chimerax-copick/issues/92))

### ✨ Features

* adopt the copick 2.0 alpha stack ([#92](https://github.com/copick/chimerax-copick/issues/92)) ([ccb0f84](https://github.com/copick/chimerax-copick/commit/ccb0f842c04b1cd141fd2600bfb85d7a75f356de))


### 🧹 Miscellaneous Chores

* establish ChimeraX migration gate ([#91](https://github.com/copick/chimerax-copick/issues/91)) ([656b2fa](https://github.com/copick/chimerax-copick/commit/656b2fa254f49973bd71ae9937f549074204b304))
* verify Zarr v2 and v3 volume handoff ([#93](https://github.com/copick/chimerax-copick/issues/93)) ([0780d66](https://github.com/copick/chimerax-copick/commit/0780d66ee71e9cfd5971b0d2c1851919dc5fcd3c))


### ⚙ Continuous Integration

* configure v2 alpha releases ([c36ed46](https://github.com/copick/chimerax-copick/commit/c36ed467e96ac8285f27d0b251fad8b16de75ef5))

## [1.12.1](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.12.0...chimerax-copick-v1.12.1) (2026-07-31)


### 🐞 Bug Fixes

* Correctly read scores from copick picks. ([#83](https://github.com/copick/chimerax-copick/issues/83)) ([6cfd584](https://github.com/copick/chimerax-copick/commit/6cfd5847eaa2a43d7271bc6fb3c2bfc8ee00f361))

## [1.12.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.11.0...chimerax-copick-v1.12.0) (2026-07-18)


### ✨ Features

* Add dock command for easy window re-arrangement.  ([#80](https://github.com/copick/chimerax-copick/issues/80)) ([b09f195](https://github.com/copick/chimerax-copick/commit/b09f19551ef92d04ad6db8a6ca5f4dac3c4e81cb))
* Allow switching main viewport contents with commands. ([#79](https://github.com/copick/chimerax-copick/issues/79)) ([07f4852](https://github.com/copick/chimerax-copick/commit/07f48528319a7a5a452c0c810e9d844a2508cae2))


### 🐞 Bug Fixes

* remove debug output. ([#82](https://github.com/copick/chimerax-copick/issues/82)) ([1261bac](https://github.com/copick/chimerax-copick/commit/1261bac01c91d6787f70ffd7d15e0738dad48fa4))

## [1.11.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.10.0...chimerax-copick-v1.11.0) (2026-07-07)


### ✨ Features

* Update copick deps ([#77](https://github.com/copick/chimerax-copick/issues/77)) ([1634cd5](https://github.com/copick/chimerax-copick/commit/1634cd55d9855e372bc551b74177b190e38193ee))

## [1.10.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.9.1...chimerax-copick-v1.10.0) (2026-07-01)


### ✨ Features

* Ship OpenMoji emojis to have emoji support on Linux 🚀 ([#75](https://github.com/copick/chimerax-copick/issues/75)) ([8891894](https://github.com/copick/chimerax-copick/commit/8891894ba9cd8e67d13b12dc540208f886b09dfc))

## [1.9.1](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.9.0...chimerax-copick-v1.9.1) (2026-06-29)


### 🐞 Bug Fixes

* Graceful termination on session close ([#73](https://github.com/copick/chimerax-copick/issues/73)) ([d2ea23a](https://github.com/copick/chimerax-copick/commit/d2ea23ab625fffba4237858f43e5c3e40393ca3c))

## [1.9.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.8.0...chimerax-copick-v1.9.0) (2026-06-27)


### ✨ Features

* Add commands to allow automation via scripts ([#71](https://github.com/copick/chimerax-copick/issues/71)) ([9d19c26](https://github.com/copick/chimerax-copick/commit/9d19c26c80e0804d6903158d63d8fdb0286f4f25))

## [1.8.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.7.1...chimerax-copick-v1.8.0) (2026-06-16)


### ✨ Features

* Bump artiax requirement for perf fixes ([#70](https://github.com/copick/chimerax-copick/issues/70)) ([dc078cb](https://github.com/copick/chimerax-copick/commit/dc078cbf84e1b94b29d519b9951445d30bfe97bb))
* Fix garbage collection of tomograms for performance ([#69](https://github.com/copick/chimerax-copick/issues/69)) ([a0fed89](https://github.com/copick/chimerax-copick/commit/a0fed89ee38a00b4b1e7528573b6bcff060c5677))
* Sort tomograms alphabetically by tomogram type ([#67](https://github.com/copick/chimerax-copick/issues/67)) ([d22cb73](https://github.com/copick/chimerax-copick/commit/d22cb73931adae44330ce1abce7841299012403e))

## [1.7.1](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.7.0...chimerax-copick-v1.7.1) (2026-04-15)


### 🐞 Bug Fixes

* Fix behavior in relation to changing sampling steps for Zarr files. ([#65](https://github.com/copick/chimerax-copick/issues/65)) ([35ad02b](https://github.com/copick/chimerax-copick/commit/35ad02b97ff7109381e7212cc1989e8339f1bd2d))

## [1.7.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.6.0...chimerax-copick-v1.7.0) (2026-03-27)


### ✨ Features

* Update requirements. ([#63](https://github.com/copick/chimerax-copick/issues/63)) ([8439242](https://github.com/copick/chimerax-copick/commit/8439242d4c0019b8b1e57615b0f52dec6884d191))

## [1.6.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.5.0...chimerax-copick-v1.6.0) (2026-02-25)


### ✨ Features

* Allow setting default zarr level to load. ([#61](https://github.com/copick/chimerax-copick/issues/61)) ([7909ba6](https://github.com/copick/chimerax-copick/commit/7909ba6e0d0c922632a9d69295c0e74beba7e5d0))

## [1.5.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.4.3...chimerax-copick-v1.5.0) (2026-02-13)


### ✨ Features

* Update dependencies.  ([#59](https://github.com/copick/chimerax-copick/issues/59)) ([d5bd66b](https://github.com/copick/chimerax-copick/commit/d5bd66b08c203fddaeac40f9c31c59fdd4e2676e))

## [1.4.3](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.4.2...chimerax-copick-v1.4.3) (2025-12-03)


### 🐞 Bug Fixes

* bump version to create zenodo DOI ([#57](https://github.com/copick/chimerax-copick/issues/57)) ([01d1dcd](https://github.com/copick/chimerax-copick/commit/01d1dcd05bb3a698051d23539996ae9daeb4674a))

## [1.4.2](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.4.1...chimerax-copick-v1.4.2) (2025-10-20)


### 🐞 Bug Fixes

* Correct segmentation coloring. ([#55](https://github.com/copick/chimerax-copick/issues/55)) ([25e00f3](https://github.com/copick/chimerax-copick/commit/25e00f341f413605ed1081ee3e77346739d12d36))

## [1.4.1](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.4.0...chimerax-copick-v1.4.1) (2025-07-25)


### 🐞 Bug Fixes

* Don't attempt loading map for object when it doesn't exist. ([#53](https://github.com/copick/chimerax-copick/issues/53)) ([b97cd77](https://github.com/copick/chimerax-copick/commit/b97cd771416d91905b2bcbb868148724f82018af))

## [1.4.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.3.1...chimerax-copick-v1.4.0) (2025-07-25)


### ✨ Features

* Bump copick requirement to 1.11.0 to enable object metadata.  ([#51](https://github.com/copick/chimerax-copick/issues/51)) ([054aaf0](https://github.com/copick/chimerax-copick/commit/054aaf0b3c6278f9821f8acc66960ea9a82146ae))

## [1.3.1](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.3.0...chimerax-copick-v1.3.1) (2025-07-25)


### 🐞 Bug Fixes

* Fix behavior when reading from static source ([#49](https://github.com/copick/chimerax-copick/issues/49)) ([33b8401](https://github.com/copick/chimerax-copick/commit/33b8401fdba1e4b0a03d397398a57f6a5ebe1901))

## [1.3.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.2.0...chimerax-copick-v1.3.0) (2025-07-07)


### ✨ Features

* Fix performance issues with large projects ([#47](https://github.com/copick/chimerax-copick/issues/47)) ([bec70f4](https://github.com/copick/chimerax-copick/commit/bec70f494a0b085ef2a0200407cea9a561982f5a))

## [1.2.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.1.0...chimerax-copick-v1.2.0) (2025-07-06)


### ✨ Features

* Use shared Gallery and Info widgets ([#44](https://github.com/copick/chimerax-copick/issues/44)) ([f54b19d](https://github.com/copick/chimerax-copick/commit/f54b19d8914a1f950664cfc78768436611f4c946))


### 🐞 Bug Fixes

* remove excessive debug messages ([#46](https://github.com/copick/chimerax-copick/issues/46)) ([656db05](https://github.com/copick/chimerax-copick/commit/656db054d116f9f75ae833cfa1ba5498d041489b))

## [1.1.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v1.0.0...chimerax-copick-v1.1.0) (2025-07-05)


### ✨ Features

* Preview and Gallery widgets for main viewport area. ([#42](https://github.com/copick/chimerax-copick/issues/42)) ([21dea5a](https://github.com/copick/chimerax-copick/commit/21dea5ad75ca641a1e958f274bb73f227aa5e76b))

## [1.0.0](https://github.com/copick/chimerax-copick/compare/chimerax-copick-v0.6.0...chimerax-copick-v1.0.0) (2025-07-01)


### ⚠ BREAKING CHANGES

* Total overhaul of the main copick widget ([#36](https://github.com/copick/chimerax-copick/issues/36))

### ✨ Features

* Total overhaul of the main copick widget ([#36](https://github.com/copick/chimerax-copick/issues/36)) ([4a31148](https://github.com/copick/chimerax-copick/commit/4a31148f0b18a6b4693952671aefaf7027f3993c))


### 🐞 Bug Fixes

* Add version file for release-please ([#38](https://github.com/copick/chimerax-copick/issues/38)) ([29d1c9c](https://github.com/copick/chimerax-copick/commit/29d1c9cacdf0b7a25fb30425c928f3d74169b924))
* Ensure lazy loading during search ([#39](https://github.com/copick/chimerax-copick/issues/39)) ([b3827a9](https://github.com/copick/chimerax-copick/commit/b3827a91db2d07c752c39f21253739ddae5bf45a))
* Ensure lazy loading of all tomograms/voxel spacings, not just the first ([#40](https://github.com/copick/chimerax-copick/issues/40)) ([0e87f65](https://github.com/copick/chimerax-copick/commit/0e87f6507e4ea75c50c16b33bf00b7c528172622))
* Fix more bugs post overhaul. ([#41](https://github.com/copick/chimerax-copick/issues/41)) ([41cfcc2](https://github.com/copick/chimerax-copick/commit/41cfcc21744f3a556f9f82d70d775361fd5ee919))
* local config generation in copick new ([#37](https://github.com/copick/chimerax-copick/issues/37)) ([d0cf0b6](https://github.com/copick/chimerax-copick/commit/d0cf0b673a0dc1b190f419cdaf59efc24e119ba3))
* Prevent copick opening multiple times. ([#33](https://github.com/copick/chimerax-copick/issues/33)) ([7a1b7b2](https://github.com/copick/chimerax-copick/commit/7a1b7b282e7f4b8dee56db48ec95763442489def))


### 🧹 Miscellaneous Chores

* Add CI ([#34](https://github.com/copick/chimerax-copick/issues/34)) ([67a2884](https://github.com/copick/chimerax-copick/commit/67a28843d451f4693febe54d2db04011d9926893))
