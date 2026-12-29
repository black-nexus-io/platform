import nextPlugin from "@next/eslint-plugin-next";
import tsParser from "@typescript-eslint/parser";
import tsPlugin from "@typescript-eslint/eslint-plugin";

export default [
    {
        files: ["**/*.{ts,tsx}"],
        languageOptions: {
            parser: tsParser,
            parserOptions: { ecmaVersion: "latest", sourceType: "module" },
        },
        plugins: {
            "@typescript-eslint": tsPlugin,
            "@next/next": nextPlugin,
        },
        rules: {
            ...tsPlugin.configs.recommended.rules,
            ...nextPlugin.configs.recommended.rules,
            "@typescript-eslint/no-explicit-any": "error",
            "@next/next/no-html-link-for-pages": "off",
        },
    },
    {
        ignores: [
            "**/node_modules/**",
            "**/.next/**",
            "**/next-env.d.ts",
            "**/tsconfig.tsbuildinfo",
            "**/dist/**",
            "**/build/**",
        ],
    },
];
