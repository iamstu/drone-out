import js from "@eslint/js";
import eslintReact from "@eslint-react/eslint-plugin";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import reactYouMightNotNeedAnEffect from "eslint-plugin-react-you-might-not-need-an-effect";
import tseslint from "typescript-eslint";

const asciiOnlyRule = {
  meta: {
    type: "problem",
    docs: {
      description:
        "Disallow non-ASCII characters in source files; use HTML entities or \\uXXXX escapes for UI glyphs.",
    },
    schema: [],
  },
  create(context) {
    return {
      Program() {
        const text = context.sourceCode.getText();
        for (const match of text.matchAll(/[^\x00-\x7F]/g)) {
          const index = match.index ?? 0;
          const char = match[0];
          const code = char.codePointAt(0)?.toString(16).toUpperCase().padStart(4, "0");
          const loc = context.sourceCode.getLocFromIndex(index);
          context.report({
            loc: { start: loc, end: { line: loc.line, column: loc.column + 1 } },
            message: `Non-ASCII character U+${code} is disallowed; use plain ASCII, an HTML entity, or \\u${code}.`,
          });
        }
      },
    };
  },
};

export default tseslint.config(
  { ignores: ["dist", "coverage", "src/types/spot.ts"] },
  {
    extends: [
      js.configs.recommended,
      ...tseslint.configs.recommendedTypeChecked,
      eslintReact.configs["strict-type-checked"],
      reactYouMightNotNeedAnEffect.configs.strict,
    ],
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
      local: { rules: { "ascii-only": asciiOnlyRule } },
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "local/ascii-only": "error",
      "react-refresh/only-export-components": [
        "warn",
        { allowConstantExport: true },
      ],
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/explicit-function-return-type": [
        "error",
        { allowTypedFunctionExpressions: true },
      ],
      "@typescript-eslint/no-non-null-assertion": "error",
      "@typescript-eslint/no-shadow": "error",
      "@typescript-eslint/no-unnecessary-condition": "error",
      complexity: ["error", 10],
      eqeqeq: ["error", "always"],
      "max-params": ["error", 4],
      "no-console": "error",
      "no-else-return": "error",
      "no-nested-ternary": "error",
      "no-param-reassign": "error",
      "no-var": "error",
      "prefer-const": "error",
      "no-restricted-syntax": [
        "error",
        {
          selector: "SwitchStatement",
          message:
            "Avoid switch statements; use a typed Record/lookup map instead.",
        },
        {
          selector: "IfStatement > BlockStatement IfStatement",
          message:
            "Do not nest if statements more than one level deep; flatten with guard clauses or lookup maps.",
        },
        {
          selector: "TSAsExpression > TSUnknownKeyword",
          message:
            "Avoid double-casting through unknown; use proper generic types or a runtime type guard.",
        },
      ],
    },
  },
  {
    files: ["**/*.test.{ts,tsx}"],
    rules: {
      "@typescript-eslint/no-non-null-assertion": "off",
    },
  },
);
