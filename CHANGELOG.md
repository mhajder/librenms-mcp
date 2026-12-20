# Changelog

## [1.15.2](https://github.com/mhajder/librenms-mcp/compare/v1.15.1...v1.15.2) (2026-12-20)


### 🐛 Bug Fixes

* **server:** stop listing tools in the MCP instructions ([f85b489](https://github.com/mhajder/librenms-mcp/commit/f85b489438bb062d86a14e3b4069b8f671318cdd))


### 📦 Build

* **deps:** bump the docker group across 1 directory with 2 updates ([#262](https://github.com/mhajder/librenms-mcp/issues/262)) ([55698bd](https://github.com/mhajder/librenms-mcp/commit/55698bd028044d5767fa0fd86524c60accadeb63))
* **deps:** update dependencies ([7afee14](https://github.com/mhajder/librenms-mcp/commit/7afee1486e1ba0b29721f5611496ca9af633ece7))
* require Python 3.12 or newer ([d707c32](https://github.com/mhajder/librenms-mcp/commit/d707c3260b45049b823c0eee57d8f33c49e99626))

## [1.15.1](https://github.com/mhajder/librenms-mcp/compare/v1.15.0...v1.15.1) (2026-12-10)


### 🐛 Bug Fixes

* **ports:** count broadcast and multicast as non-unicast in port_counters ([#253](https://github.com/mhajder/librenms-mcp/issues/253)) ([0b18350](https://github.com/mhajder/librenms-mcp/commit/0b183505c1216fa57d7375cece03d59c3482f0af))

## [1.15.0](https://github.com/mhajder/librenms-mcp/compare/v1.14.0...v1.15.0) (2026-12-10)


### 🚀 Features

* **ports:** add port discards via port statistics ([#250](https://github.com/mhajder/librenms-mcp/issues/250)) ([443d469](https://github.com/mhajder/librenms-mcp/commit/443d469ca330a79e1a9289772b9a0fffba1146e9))


### 📦 Build

* **deps:** bump astral-sh/uv ([#245](https://github.com/mhajder/librenms-mcp/issues/245)) ([ca94d09](https://github.com/mhajder/librenms-mcp/commit/ca94d09395bfd4cef2c100a979647dec59b548c2))
* **deps:** bump the uv-dependencies group across 1 directory with 3 updates ([#249](https://github.com/mhajder/librenms-mcp/issues/249)) ([1fde76f](https://github.com/mhajder/librenms-mcp/commit/1fde76fa074ac62eb4fec5917d40e0ad29e2cc26))

## [1.14.0](https://github.com/mhajder/librenms-mcp/compare/v1.13.0...v1.14.0) (2026-11-28)


### 🚀 Features

* **client:** make outbound User-Agent configurable ([55b9f64](https://github.com/mhajder/librenms-mcp/commit/55b9f641d7f813b864955e50789ecbd4a2f2a69c))
* **tools:** add device_port_stack, and VLANs on device_ports and port_get ([#235](https://github.com/mhajder/librenms-mcp/issues/235)) ([817809b](https://github.com/mhajder/librenms-mcp/commit/817809b8ddd1df0b42ebff3184e72dd34f830cce))


### 🐛 Bug Fixes

* **deps:** support sentry-sdk 3 ([47215ef](https://github.com/mhajder/librenms-mcp/commit/47215ef556de5b0eead29b3fb449edf9c4d61cc1))
* **graphs:** reject empty graph image responses ([#241](https://github.com/mhajder/librenms-mcp/issues/241)) ([de7e974](https://github.com/mhajder/librenms-mcp/commit/de7e974ef55f8b3a1ef2b2cea2d3b4fca02f1e89))


### 📦 Build

* **deps:** bump the docker group across 1 directory with 2 updates ([#234](https://github.com/mhajder/librenms-mcp/issues/234)) ([4ba49e1](https://github.com/mhajder/librenms-mcp/commit/4ba49e103dc63d3e221c8739452531bc21326043))
* **deps:** bump the uv-dependencies group across 1 directory with 3 updates ([#242](https://github.com/mhajder/librenms-mcp/issues/242)) ([7fb777b](https://github.com/mhajder/librenms-mcp/commit/7fb777b80ff7f0ca06290704fd63ca443f16d561))
* **deps:** pin sentry-sdk below 3 ([6d62248](https://github.com/mhajder/librenms-mcp/commit/6d62248103d219f215bb99240788d329ef387c8c))
* **docker:** harden runtime image and precompile bytecode ([c008a7e](https://github.com/mhajder/librenms-mcp/commit/c008a7e4e19d62a2b1d118a86a0f271a12941a1a))


### 🧪 Tests

* optimize test suite runtime and scope pre-commit stages ([356ec30](https://github.com/mhajder/librenms-mcp/commit/356ec300e72ea0116d6d616c469925dab084e85c))

## [1.13.0](https://github.com/mhajder/librenms-mcp/compare/v1.12.1...v1.13.0) (2026-11-07)


### 🚀 Features

* **tools:** add device_wireless_sensors, device_parents_set and device_parents_clear ([#210](https://github.com/mhajder/librenms-mcp/issues/210)) ([8a65683](https://github.com/mhajder/librenms-mcp/commit/8a65683f0d2e8f4390681967eba4f85d49c0ba5f))
* **tools:** resolve short device names to their hostname ([#188](https://github.com/mhajder/librenms-mcp/issues/188)) ([1b92efc](https://github.com/mhajder/librenms-mcp/commit/1b92efc801be8c69dd02f77546bbab3965ea2858))


### 🐛 Bug Fixes

* **client:** redact SNMP credentials from API responses ([#189](https://github.com/mhajder/librenms-mcp/issues/189)) ([7eff418](https://github.com/mhajder/librenms-mcp/commit/7eff418b5c97767be232593aa16c714382208286))
* **tools:** tag device_rename admin ([#212](https://github.com/mhajder/librenms-mcp/issues/212)) ([8a74026](https://github.com/mhajder/librenms-mcp/commit/8a74026c698fc9fcc56bd726f707946adf4df88c))


### 🧩 CI

* pin actions to commit SHAs at latest versions ([#215](https://github.com/mhajder/librenms-mcp/issues/215)) ([55290ee](https://github.com/mhajder/librenms-mcp/commit/55290ee79064115db86b910a80d6b9cfd51f4508))
* queue release runs instead of cancelling them ([1dada17](https://github.com/mhajder/librenms-mcp/commit/1dada171604d5fb7041bc0b40c7cb1c38b11e381))
* replace softprops/action-gh-release with the gh CLI ([f8c0781](https://github.com/mhajder/librenms-mcp/commit/f8c078199abc8fc9d75cd5a45705ed28814ae6f6))


### 📦 Build

* **deps:** bump ty to 0.0.98 and type check for all platforms ([6764041](https://github.com/mhajder/librenms-mcp/commit/676404149d20eb352c1b19c1c3377d817240fa37))
* **deps:** raise minimum versions of dev tools and vulnerable dependencies ([0129bc1](https://github.com/mhajder/librenms-mcp/commit/0129bc1a74068b61389912c49b09eacf394b9148))
* **deps:** stop Dependabot proposing Python pre-release and minor bumps ([15a9377](https://github.com/mhajder/librenms-mcp/commit/15a937744edbe45594e3316068fe7f2cf7f36039))
* **docker:** pin base images by version and digest and update them with Dependabot ([2869ef5](https://github.com/mhajder/librenms-mcp/commit/2869ef5b16ee3b9b9a6d37785f50a33a5ab9aace))
* drop redundant path from ty check hook ([884547b](https://github.com/mhajder/librenms-mcp/commit/884547b126b29e2c401cbb881b5594175621b378))
* install optional extras for ty check in pre-commit hook ([92edb92](https://github.com/mhajder/librenms-mcp/commit/92edb92b9ef308692ca82c5a5d47d17fe0b8e905))


### 🧪 Tests

* raise line coverage to 99.9% and fix empty timeout errors ([#218](https://github.com/mhajder/librenms-mcp/issues/218)) ([692f1de](https://github.com/mhajder/librenms-mcp/commit/692f1de6e6e8adce465f39d6b14a765a9665f111))

## [1.12.1](https://github.com/mhajder/librenms-mcp/compare/v1.12.0...v1.12.1) (2026-10-23)


### 🐛 Bug Fixes

* **deps:** update certifi to 2026.10.19 ([#203](https://github.com/mhajder/librenms-mcp/issues/203)) ([b4c2f5c](https://github.com/mhajder/librenms-mcp/commit/b4c2f5c32a33c650f27983a6346ccb893358ac6a))


### 📚 Documentation

* add CITATION.cff ([#199](https://github.com/mhajder/librenms-mcp/issues/199)) ([8bfe279](https://github.com/mhajder/librenms-mcp/commit/8bfe27989262a3d015dc0b5806302eb02233cada))
* add security policy, contributing guide and issue forms, refresh README ([#200](https://github.com/mhajder/librenms-mcp/issues/200)) ([7b72165](https://github.com/mhajder/librenms-mcp/commit/7b7216525c1eda23c5023b8fa267b11ec2c4de72))


### 🧩 CI

* add SBOM and signed build provenance attestations ([#207](https://github.com/mhajder/librenms-mcp/issues/207)) ([2f0fee5](https://github.com/mhajder/librenms-mcp/commit/2f0fee5b457903282c8c3a371c6b1f07e904000d))
* publish to the MCP Registry from the release commit ([#198](https://github.com/mhajder/librenms-mcp/issues/198)) ([82065ef](https://github.com/mhajder/librenms-mcp/commit/82065efa9dd5c25f74c199ae355f89d0a4557347))
* release with the default GITHUB_TOKEN ([#202](https://github.com/mhajder/librenms-mcp/issues/202)) ([5885981](https://github.com/mhajder/librenms-mcp/commit/58859818447c88bde83da7502d239b29dffe8152))
* retry the MCP Registry publish on transient failures ([#195](https://github.com/mhajder/librenms-mcp/issues/195)) ([290ee38](https://github.com/mhajder/librenms-mcp/commit/290ee38170b156d53360016681cb2609422b6c9e))


### 📦 Build

* **docker:** add OCI documentation and authors labels ([#196](https://github.com/mhajder/librenms-mcp/issues/196)) ([2eeb16d](https://github.com/mhajder/librenms-mcp/commit/2eeb16de19e89aff64504a81f8aaed654d84282a))

## [1.12.0](https://github.com/mhajder/librenms-mcp/compare/v1.11.3...v1.12.0) (2026-10-13)


### 🚀 Features

* add Python 3.15 support ([#193](https://github.com/mhajder/librenms-mcp/issues/193)) ([5cfcc00](https://github.com/mhajder/librenms-mcp/commit/5cfcc00718c9847992602cd7a00b91fbb36bbefd))
* **docker:** drop the MCPO image ([#184](https://github.com/mhajder/librenms-mcp/issues/184)) ([e6cf1a4](https://github.com/mhajder/librenms-mcp/commit/e6cf1a45474f44cd5809e8b458f4c2f3fa6c5cf8))
* **tools:** fix port graphs and searches, add log and ARP filters ([#174](https://github.com/mhajder/librenms-mcp/issues/174)) ([b824ebb](https://github.com/mhajder/librenms-mcp/commit/b824ebbcbc079cf6fe0d7718a2a86769086ba410))


### 🐛 Bug Fixes

* **alerts:** refuse alert rule and template edits without an ID ([#181](https://github.com/mhajder/librenms-mcp/issues/181)) ([769c08f](https://github.com/mhajder/librenms-mcp/commit/769c08f8319e262a7fe095d5549e1624d8ced05b))
* **client:** encode every path segment and report errors clearly ([#173](https://github.com/mhajder/librenms-mcp/issues/173)) ([ce84cf0](https://github.com/mhajder/librenms-mcp/commit/ce84cf02b433902ae2410493da7d6c8a30a7d8ce))
* **config:** handle blank env values and unknown transports ([#171](https://github.com/mhajder/librenms-mcp/issues/171)) ([f8acbf8](https://github.com/mhajder/librenms-mcp/commit/f8acbf8d58aab6bb59a0bb73d51d3d371b702f13))
* **config:** reject unrecognized boolean settings ([#182](https://github.com/mhajder/librenms-mcp/issues/182)) ([27bde6f](https://github.com/mhajder/librenms-mcp/commit/27bde6fef78141b8e94b5cdc0d0c5dc1f61dfc7b))
* **config:** validate enabled feature settings and trim env values ([#175](https://github.com/mhajder/librenms-mcp/issues/175)) ([d04041a](https://github.com/mhajder/librenms-mcp/commit/d04041a5fec396778932c8f642af737c8bfaba89))
* **docker:** run as numeric UID 10001 with root-owned app files ([#185](https://github.com/mhajder/librenms-mcp/issues/185)) ([f4167f9](https://github.com/mhajder/librenms-mcp/commit/f4167f919a434d460da1891a179629ae49d59a10))
* **graphs:** request PNG and limit bill graph types to supported ones ([#178](https://github.com/mhajder/librenms-mcp/issues/178)) ([ec51e88](https://github.com/mhajder/librenms-mcp/commit/ec51e884750ed0d325bf4cc9d3ba78f96610e6fb))
* **network:** require a device for arp_search query "all" ([#179](https://github.com/mhajder/librenms-mcp/issues/179)) ([12de841](https://github.com/mhajder/librenms-mcp/commit/12de841f7cbd7164e73e377123a45c95dbafa1f2))
* **ports:** refuse to search a port field for "0" ([#180](https://github.com/mhajder/librenms-mcp/issues/180)) ([40132d1](https://github.com/mhajder/librenms-mcp/commit/40132d17ae9e8539e0758340a3acb9d4952a4d42))
* **tools:** report unknown devices and objects instead of empty results ([#177](https://github.com/mhajder/librenms-mcp/issues/177)) ([c0781cd](https://github.com/mhajder/librenms-mcp/commit/c0781cde7e5b23560c0e580b1ef2e7c4f0650585))
* **tools:** return errors as {status, message} like LibreNMS ([#176](https://github.com/mhajder/librenms-mcp/issues/176)) ([c1fe4b4](https://github.com/mhajder/librenms-mcp/commit/c1fe4b48b067a819eec64be399c9f4d59ccd66fb))


### 🧩 CI

* list only the published Docker image in release notes ([#187](https://github.com/mhajder/librenms-mcp/issues/187)) ([94969ac](https://github.com/mhajder/librenms-mcp/commit/94969ac0ec3633cfa31b2c5818e990c4e50cae42))


### 📦 Build

* **docker:** drop the redundant ca-certificates install ([#190](https://github.com/mhajder/librenms-mcp/issues/190)) ([b934e47](https://github.com/mhajder/librenms-mcp/commit/b934e47822594dfcb7ed858fd1033f894c5db35f))


### 🧪 Tests

* cut the suite from about 64s to 11s ([#186](https://github.com/mhajder/librenms-mcp/issues/186)) ([0272e47](https://github.com/mhajder/librenms-mcp/commit/0272e478e8be534c147b7283557c4623fd0be3ab))

## [1.11.3](https://github.com/mhajder/librenms-mcp/compare/v1.11.2...v1.11.3) (2026-10-07)


### 🐛 Bug Fixes

* **tools:** document display_template for device_update ([#168](https://github.com/mhajder/librenms-mcp/issues/168)) ([eb7cbd8](https://github.com/mhajder/librenms-mcp/commit/eb7cbd8423aa61049726553c46bfdf930731dce0))

## [1.11.2](https://github.com/mhajder/librenms-mcp/compare/v1.11.1...v1.11.2) (2026-09-02)


### 📦 Build

* **deps:** migrate to FastMCP 4 and httpx2 ([#156](https://github.com/mhajder/librenms-mcp/issues/156)) ([6385b38](https://github.com/mhajder/librenms-mcp/commit/6385b3881fa55caa3effc0fc491fb16912e22c06))

## [1.11.1](https://github.com/mhajder/librenms-mcp/compare/v1.11.0...v1.11.1) (2026-08-11)


### 🐛 Bug Fixes

* **alerts:** use the alert_templates API route ([#146](https://github.com/mhajder/librenms-mcp/issues/146)) ([842dcf0](https://github.com/mhajder/librenms-mcp/commit/842dcf0614458afa2d345b296334839f7a0ea1d1))
* **bills:** return bill graphs as images ([#145](https://github.com/mhajder/librenms-mcp/issues/145)) ([70674c0](https://github.com/mhajder/librenms-mcp/commit/70674c0fbdc127b0498b57ffeeeac612e0ec867a))
* **client:** report the status code for non-JSON responses ([#142](https://github.com/mhajder/librenms-mcp/issues/142)) ([4eba912](https://github.com/mhajder/librenms-mcp/commit/4eba912247fc3d17a6f27793f204c9eb9a60e908))
* **config:** treat blank env vars as unset ([#147](https://github.com/mhajder/librenms-mcp/issues/147)) ([589aabf](https://github.com/mhajder/librenms-mcp/commit/589aabf360fde02fad509849afdd2b34e5b770e3))
* **oxidized:** paginate config search on the nodes key ([#144](https://github.com/mhajder/librenms-mcp/issues/144)) ([0b2e0cc](https://github.com/mhajder/librenms-mcp/commit/0b2e0cced1f619340353735005655d759ce51c96))
* **server:** resolve LOG_LEVEL case-insensitively ([#143](https://github.com/mhajder/librenms-mcp/issues/143)) ([e2503c6](https://github.com/mhajder/librenms-mcp/commit/e2503c6b0576ccd29719021eb31214fe25906f76))
* **tools:** stop tagging read-only tools as admin ([#141](https://github.com/mhajder/librenms-mcp/issues/141)) ([663e982](https://github.com/mhajder/librenms-mcp/commit/663e98294dc4656ba7c980334176a1998d9727b2))

## [1.11.0](https://github.com/mhajder/librenms-mcp/compare/v1.10.3...v1.11.0) (2026-07-31)


### 🚀 Features

* add graph, FDB, port security and NAC tools ([#135](https://github.com/mhajder/librenms-mcp/issues/135)) ([183adae](https://github.com/mhajder/librenms-mcp/commit/183adae0588259724a235e20e4db9f9fb0ad1861))

## [1.10.3](https://github.com/mhajder/librenms-mcp/compare/v1.10.2...v1.10.3) (2026-07-06)


### 🧹 Refactoring

* update default HTTP bind address and improve transport validation ([#123](https://github.com/mhajder/librenms-mcp/issues/123)) ([35a7976](https://github.com/mhajder/librenms-mcp/commit/35a79769e257b4cc33b2b6f467c624343e2af724))

## [1.10.2](https://github.com/mhajder/librenms-mcp/compare/v1.10.1...v1.10.2) (2026-07-06)


### 🐛 Bug Fixes

* **server:** configure FastMCP to disable banner and update checks ([#121](https://github.com/mhajder/librenms-mcp/issues/121)) ([61e65ff](https://github.com/mhajder/librenms-mcp/commit/61e65ffa698e8db953e23bd49f9ac66c70bf0623))

## [1.10.1](https://github.com/mhajder/librenms-mcp/compare/v1.10.0...v1.10.1) (2026-07-06)


### 🐛 Bug Fixes

* **docker:** update base image from alpine3.23 to alpine3.24 ([#116](https://github.com/mhajder/librenms-mcp/issues/116)) ([c0be21f](https://github.com/mhajder/librenms-mcp/commit/c0be21f1998178b35e150410b2d321b181cd14ad))

## [1.10.0](https://github.com/mhajder/librenms-mcp/compare/v1.9.0...v1.10.0) (2026-06-05)


### 🚀 Features

* **pagination:** implement limit and offset pagination across list tools ([#101](https://github.com/mhajder/librenms-mcp/issues/101)) ([9d72685](https://github.com/mhajder/librenms-mcp/commit/9d72685f3e1eb77c966cf8489c39137988822637))


### 🐛 Bug Fixes

* **tools:** URL-encode search queries and name parameters in API paths ([#99](https://github.com/mhajder/librenms-mcp/issues/99)) ([9ecf804](https://github.com/mhajder/librenms-mcp/commit/9ecf8046f951c974002b17ddb51f24fe8e1e70cf))
* **types:** allow string integers in optional union parameters ([#102](https://github.com/mhajder/librenms-mcp/issues/102)) ([5d3cdf6](https://github.com/mhajder/librenms-mcp/commit/5d3cdf60d5d4cbdd45e8c6df0aa809a8166d3a1b))

## [1.9.0](https://github.com/mhajder/librenms-mcp/compare/v1.8.0...v1.9.0) (2026-04-15)


### 🚀 Features

* add Oxidized config backup tools ([#79](https://github.com/mhajder/librenms-mcp/issues/79)) ([8911a1f](https://github.com/mhajder/librenms-mcp/commit/8911a1fa786b051a36317ce8e72b88b317788047))

## [1.8.0](https://github.com/mhajder/librenms-mcp/compare/v1.7.0...v1.8.0) (2026-04-09)


### 🚀 Features

* add optional tool search transform support ([#75](https://github.com/mhajder/librenms-mcp/issues/75)) ([1d6be59](https://github.com/mhajder/librenms-mcp/commit/1d6be59185adcc91863b7a266f16b98ac51c763a))


### 🧹 Refactoring

* replace tag middleware with component visibility ([#73](https://github.com/mhajder/librenms-mcp/issues/73)) ([6436f39](https://github.com/mhajder/librenms-mcp/commit/6436f392a70c8aa57626175be5adfdfef58bfe4c))

## [1.7.0](https://github.com/mhajder/librenms-mcp/compare/v1.6.0...v1.7.0) (2026-02-18)


### 🚀 Features

* add 'ty' typechecker and resolve typing issues ([#30](https://github.com/mhajder/librenms-mcp/issues/30)) ([9d894d4](https://github.com/mhajder/librenms-mcp/commit/9d894d495047d63b304b8d22d22504626c35f001))
* add alert template management tools ([#13](https://github.com/mhajder/librenms-mcp/issues/13)) ([0aa6ed2](https://github.com/mhajder/librenms-mcp/commit/0aa6ed2d018e1fc1abf244477650bd2c888d13f7))
* add global-read/admin tags to tools ([#28](https://github.com/mhajder/librenms-mcp/issues/28)) ([47bcf84](https://github.com/mhajder/librenms-mcp/commit/47bcf84c7d7bb9b6d0e1699b1329bd6902462588))
* adds env vars in server.json ([#34](https://github.com/mhajder/librenms-mcp/issues/34)) ([90c0a4f](https://github.com/mhajder/librenms-mcp/commit/90c0a4f723fd2323ac198612a56f6ec5de3e444a))
* improves API request handling and endpoints ([#27](https://github.com/mhajder/librenms-mcp/issues/27)) ([56090d6](https://github.com/mhajder/librenms-mcp/commit/56090d69d0ff4cc24a7b1d589a66ddc67158aa3b))
* refactors CI to isolate MCP Registry publishing ([#16](https://github.com/mhajder/librenms-mcp/issues/16)) ([7e81a63](https://github.com/mhajder/librenms-mcp/commit/7e81a6325912b0e80318031c9f225179f3911a78))


### 🐛 Bug Fixes

* transform device_update payload to LibreNMS API field/data format ([#19](https://github.com/mhajder/librenms-mcp/issues/19)) ([d0a602f](https://github.com/mhajder/librenms-mcp/commit/d0a602f9080681478130168286a419a6fd760508))
* update healthcheck command to use nc for service availability ([#21](https://github.com/mhajder/librenms-mcp/issues/21)) ([0718374](https://github.com/mhajder/librenms-mcp/commit/0718374df1ad8a7c3cff854b495ad309ed8d0ce4))
* use GET instead of POST for device_discover endpoint ([#14](https://github.com/mhajder/librenms-mcp/issues/14)) ([14338b2](https://github.com/mhajder/librenms-mcp/commit/14338b200b619888bc57bc923700d863d835878b))


### 🧹 Refactoring

* **tools:** split monolithic tools into modules ([#32](https://github.com/mhajder/librenms-mcp/issues/32)) ([d108518](https://github.com/mhajder/librenms-mcp/commit/d108518f810232bd038beafa7bec588d2c6243d1))


### 📚 Documentation

* add missing tools ([#18](https://github.com/mhajder/librenms-mcp/issues/18)) ([7bc6ece](https://github.com/mhajder/librenms-mcp/commit/7bc6ece8a800b4836c5199fe88e1f287829aa8c2))
* Updates README dev commands ([#31](https://github.com/mhajder/librenms-mcp/issues/31)) ([8d4b28f](https://github.com/mhajder/librenms-mcp/commit/8d4b28fea68676c7dcf7506f2bac8b797955de9e))

## [1.6.0](https://github.com/mhajder/librenms-mcp/compare/v1.5.0...v1.6.0) (2026-02-04)


### 🚀 Features

* add MCP Registry integration and metadata ([4a04ea7](https://github.com/mhajder/librenms-mcp/commit/4a04ea7252fcfe9f6f418f7373fd553beee56bb0))
* add MCP transport configuration and support for multiple transport types ([81e0cbb](https://github.com/mhajder/librenms-mcp/commit/81e0cbba83e560c2a6a61ce63207e086d49581fc))
* add Python 3.14 support ([2fe5342](https://github.com/mhajder/librenms-mcp/commit/2fe5342dd03a80699ce5efa43597c460af3a34c7))
* add sensor and health management tools ([#7](https://github.com/mhajder/librenms-mcp/issues/7)) ([6c8da99](https://github.com/mhajder/librenms-mcp/commit/6c8da9916b501857e359d30f629c8b77a7df15b8))
* add snmp_disable support to device_update tool ([#8](https://github.com/mhajder/librenms-mcp/issues/8)) ([529d644](https://github.com/mhajder/librenms-mcp/commit/529d644e1a99448512252b3a14d47a151109b76e))
* add support for disabling tools via tags ([4ff53af](https://github.com/mhajder/librenms-mcp/commit/4ff53af4e980fe038d47ea4b3bbcbe3ef8dd3b12))
* **dependencies:** add fastmcp and sentry-sdk to fastmcp.json dependencies ([3bd6f8b](https://github.com/mhajder/librenms-mcp/commit/3bd6f8ba4fcecf3478fab35fcaede19850735296))
* **deps:** add commitizen for conventional commits ([65dfbbb](https://github.com/mhajder/librenms-mcp/commit/65dfbbbae46aef4b42abdfb9c23e5c1c5912012f))
* **docker:** change MCP image to http transport as default ([2c6aae8](https://github.com/mhajder/librenms-mcp/commit/2c6aae8402063a067024f845275f39a144aa7466))
* improve tool descriptions and add missing API endpoints ([#1](https://github.com/mhajder/librenms-mcp/issues/1)) ([d9b143a](https://github.com/mhajder/librenms-mcp/commit/d9b143a6638c9b2bf10df65e3549984ea74a9768))
* **pre-commit:** add commitizen hooks for conventional commits ([f4d5d9b](https://github.com/mhajder/librenms-mcp/commit/f4d5d9b7c83a5ad4cd384cf41267934a3631441f))
* **publish:** add workflow for publishing to PyPI and configuration ([a3e956f](https://github.com/mhajder/librenms-mcp/commit/a3e956f947a0deabf4e45a9df84083d2281933d7))
* **sentry:** add optional Sentry integration for error tracking and performance monitoring ([dfe9c79](https://github.com/mhajder/librenms-mcp/commit/dfe9c79d85f3906fd6d5327469b5d75c4abf6935))


### 🐛 Bug Fixes

* **docker:** improve healthcheck configuration ([e748e0e](https://github.com/mhajder/librenms-mcp/commit/e748e0e6da09d66e57857074272e516a0a050977))
* **docker:** update base image to alpine3.23 and improve uv installation commands ([0d26397](https://github.com/mhajder/librenms-mcp/commit/0d26397e14cd164f6e893a7b43598d232f6f5cca))
* **docker:** update uv sync command to include all extras ([81583d0](https://github.com/mhajder/librenms-mcp/commit/81583d040b7b0b27177585908fa967d2d1f49e42))
* **publish:** change trigger from release types to push tags for PyPI publishing ([3c3e16d](https://github.com/mhajder/librenms-mcp/commit/3c3e16dd31f2370f0888cda0d42d899d46a703a5))
* **publish:** update release types to include 'created' ([f1e649c](https://github.com/mhajder/librenms-mcp/commit/f1e649cf17877277b0541e13dc82885bde4229f2))
* use rule_id instead of id in alert_rule_edit tool ([#6](https://github.com/mhajder/librenms-mcp/issues/6)) ([d6d29f3](https://github.com/mhajder/librenms-mcp/commit/d6d29f3ff1f412847480f65f49c5d97c46146580))


### 📚 Documentation

* update installation instructions ([d0797cc](https://github.com/mhajder/librenms-mcp/commit/d0797ccf203075ef676487e108fdea13617425a7))
* update Python version requirements and add Docker images information ([10cbac4](https://github.com/mhajder/librenms-mcp/commit/10cbac4453e547ca04553674788015602b3ec2dc))


### 🧩 CI

* migrate to release-please and improve workflows ([#10](https://github.com/mhajder/librenms-mcp/issues/10)) ([88f1a90](https://github.com/mhajder/librenms-mcp/commit/88f1a902810561c24d82f1eed646dc17d19dfe0c))

## v1.5.0 (2026-01-25)

### Feat

- add MCP Registry integration and metadata
- improve tool descriptions and add missing API endpoints (#1)
- add Python 3.14 support

### Fix

- **docker**: improve healthcheck configuration

## v1.4.0 (2025-12-22)

### Feat

- add support for disabling tools via tags

## v1.3.0 (2025-12-21)

### Feat

- **dependencies**: add fastmcp and sentry-sdk to fastmcp.json dependencies
- **docker**: change MCP image to http transport as default
- **sentry**: add optional Sentry integration for error tracking and performance monitoring

### Fix

- **docker**: update uv sync command to include all extras

## v1.2.2 (2025-12-18)

### Fix

- **publish**: change trigger from release types to push tags for PyPI publishing

## v1.2.1 (2025-12-18)

### Fix

- **publish**: update release types to include 'created'

## v1.2.0 (2025-12-18)

### Feat

- **publish**: add workflow for publishing to PyPI and configuration
- **pre-commit**: add commitizen hooks for conventional commits
- **deps**: add commitizen for conventional commits

### Fix

- **docker**: update base image to alpine3.23 and improve uv installation commands

## v1.1.0 (2025-10-18)

### Feat

- add MCP transport configuration and support for multiple transport types

## v1.0.1 (2025-10-18)

## v1.0.0 (2025-08-09)
