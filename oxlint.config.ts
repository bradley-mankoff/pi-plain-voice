import cloudflare from '@cloudflare/oxlint-config';
import { defineConfig } from 'oxlint';

export default defineConfig({
  extends: [cloudflare],
  // This package runs only under Node (pi loads extensions/plain-voice.ts into a Node process).
  // Browser globals would let a typo such as `windw` pass the linter, so they are off.
  env: { ...cloudflare.env, browser: false },
  // anti-slop's install guide ignores its vendored plugin from lint; its code is third-party, so
  // its own rules would flag it. Its findings are not this project's to fix; see lint/anti-slop/UPSTREAM.md.
  ignorePatterns: [...cloudflare.ignorePatterns, 'lint/anti-slop/**'],
  jsPlugins: [{ name: 'anti-slop', specifier: './lint/anti-slop/index.ts' }],
  rules: {
    'anti-slop/no-module-mocking': 'error',
    'anti-slop/no-runtime-typeof': 'error',
    'anti-slop/no-shape-in-symbol-names': 'error',
    'anti-slop/no-unknown-parameters': 'error',
    'anti-slop/require-readable-spacing': 'error',
    'anti-slop/require-safety-comment-for-type-assertion': 'error',
  },
});
