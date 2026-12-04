import { copyFile, mkdir } from "node:fs/promises";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const output = new URL("./dist/api-docs/", import.meta.url);
await mkdir(output, { recursive: true });
for (const file of [
  "swagger-ui-bundle.js",
  "swagger-ui.css",
  "LICENSE",
  "NOTICE",
]) {
  await copyFile(
    require.resolve("swagger-ui-dist/" + file),
    new URL(file, output),
  );
}
