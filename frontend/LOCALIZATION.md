# Desktop localization

The UI reads the first WebView language at startup. The preference saved under `gam:locale` is either a supported locale or `auto`. Existing preferences win. On first migration the presence of a known auth, favorites or stacking key preserves Simplified Chinese. An installation with no recognizable history follows the system. An unavailable store makes manual selections session-only. Changing the UI never selects an account region.

## Update messages

From `frontend/`, use Node 24 and the locked npm dependencies.

1. Edit `src/locales/zh-CN.ts`. Run `npm run i18n:check` for added, changed and deleted paths. A nonzero result means invalid messages or pending source changes. The default command never writes files.
2. Use English as a context reference. Update only affected paths in each pack, including English. Delete obsolete keys in all packs. Preserve interpolation names, line breaks, shortcuts, model identifiers, dimensions and prices. Do not send projects, keys, prompts or accounts to translation services. The initial packs used local Argos translation models, OpenCC and AI corrections. No translation service is required at runtime.
3. Run `npm run i18n:check -- --review`. Review suspected untranslated text separately. Identical product names and loanwords may be appropriate. Check destructive actions, negation, credit deductions and refunds in context. Structural checks cannot validate meaning.
4. After review, run `npm run i18n:check -- --snapshot auth.login common.save` with the actual reviewed paths. This updates only those source entries after structural validation. Reserve `--snapshot --all` for a fully reviewed baseline. Rerun the read-only command. A fixture in `tests/locale-preferences.test.mjs` exercises changed, added and removed messages and verifies invalid inputs fail without rewriting the fixture.
5. Run `npm test`, `npm run lint`, `npm run typecheck` and `npm run build`. With Chrome and optional playwright-core available to Node, run `node scripts/locale-browser.mjs`. The browser test uses local preview, blocks external requests and switches languages with networking disabled.

## Terminology

Keep Game Assets Maker, ForFuner AI, Seedance, Seedream and model suffixes intact. Preserve Alpha, FPS, PNG, WebP and API key meaning. Sprite Sheet refers to an animation atlas. Seed is a random seed. Prompt is generation input. Credits are spendable account points. Region labels describe independent accounts and balances.

## Hardcoded text inventory

Run `node scripts/scan-ui.mjs` for a grouped file and line report. The initial heuristic found 62 candidates including logs, comments and stored values. It does not detect every English literal.

| Area | Candidates | Review |
| --- | ---: | --- |
| components/player | 6 | AudioTimeline labels, range tooltip and generated clip names. Do not rename saved clips. |
| components/layout | 5 | DebugLogPanel labels and comments |
| composables | 11 | Web Audio errors, layer splitting estimates, subscription errors |
| stores | 17 | Audio, credit and billing fallback errors mixed with diagnostics |
| views/Editor | 8 | Legacy Step3Pixelize labels, excluded from the current typecheck |
| views | 6 | Logs and the stored legacy role sentinel 未迁移. Preserve data comparisons. |
| api | 9 | Credential vault and HTTP diagnostics |

## Verification on Windows

- 12 packs of 1,143 keys, including seven region strings. Translation checks passed. Production main JS measured 1,166.22 kB, 408.36 kB gzip. Vite warned about chunk size. All languages are included locally.
- 755 frontend tests passed. Lint reported 60 warnings and no errors. Typecheck and production build passed.
- Headless Chrome, Japanese preferred locale, login draft, 13 menu choices, arrow navigation, Enter, Escape, focus restoration, manual restart and return to auto passed. Network access outside loopback was blocked from startup. After loading, switching through all languages worked offline.
- At 1200×700 and 800×467 CSS pixels (150% equivalent), login, project library, editor, generation and settings had no document-level horizontal overflow in any locale. The mock Knight project used no real media. Role deletion dialog buttons stayed in bounds without horizontal text overflow. These checks do not establish font coverage or exclude every internal overlap.
- Isolated overlay of feature/client-multi-region passed 19 account and subscription tests. The US identity, credits, membership and purchase block stayed unchanged through all languages. Use subscriptionLanguage in the combined subscription composable and retain region validation. No branches were merged.
- Still required before release on both Windows WebView2 and macOS WKWebView: clean install, upgrade with old profile and cached UI, manual preference restart, auto after changing OS language, comparison of WebView and OS preferred languages, real media editing and native zoom/font review. Record OS, WebView version, preference and actual rendered locale. Do not infer account region from language.
