import tseslint from "@typescript-eslint/eslint-plugin";

// Flat config using only the direct dev dependencies: the recommended TypeScript rules.
export default [{ ignores: ["dist/**", "node_modules/**", "coverage/**"] }, ...tseslint.configs["flat/recommended"]];
