import js from "@eslint/js";
import globals from "globals";

export default [
  { ignores: [".venv/**"] },
  js.configs.recommended,
  {
    files: ["site/*.js"],
    languageOptions: {
      ecmaVersion: 2023,
      sourceType: "script",
      globals: globals.browser,
    },
    rules: {
      eqeqeq: ["error", "always", { null: "ignore" }],
      "no-var": "error",
      "prefer-const": "error",
    },
  },
  {
    // replay.js defines ICON and index.html loads it first
    files: ["site/app.js"],
    languageOptions: { globals: { ICON: "readonly" } },
  },
];
