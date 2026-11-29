# Browser dependencies

Dropnet serves these versioned, unmodified browser files from the same origin as the demo.

| Directory | Source | License |
| --- | --- | --- |
| `relate-wasm-1.0.1/` | [`@relate/relate-wasm@1.0.1` npm release](https://registry.npmjs.org/@relate/relate-wasm/-/relate-wasm-1.0.1.tgz) | Apache-2.0. The npm archive does not include the license text, so this directory includes the [license from the matching Relate tag](https://github.com/relatedb/relate/blob/v1.0.1/LICENSE). |
| `cytoscape-3.30.2/` | [`cytoscape@3.30.2` npm release](https://registry.npmjs.org/cytoscape/-/cytoscape-3.30.2.tgz) | MIT. The license and copyright notice are from the npm archive. |

Relate's `relate.js` loads `relate_bg.wasm` and imports the generated `snippets/…/js/opfs.js` module by relative path. Keep that layout when updating the release. The Cytoscape file is `dist/cytoscape.min.js` from its archive.
