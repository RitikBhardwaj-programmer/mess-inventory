import js from '@eslint/js';
import reactHooks from 'eslint-plugin-react-hooks';

export default [
  { ignores: ['dist/', 'coverage/'] },
  js.configs.recommended,
  reactHooks.configs.flat.recommended,
  {
    files: ['**/*.{js,jsx}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      parserOptions: { ecmaFeatures: { jsx: true } },
      // Browser globals in use. Add a name here when `no-undef` reports a real browser API.
      globals: {
        document: 'readonly',
        fetch: 'readonly',
        AbortController: 'readonly',
      },
    },
  },
];
