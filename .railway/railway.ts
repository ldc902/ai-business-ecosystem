import { defineRailway, github, project, service } from "railway/iac";

// Railway must be authorized to access this private GitHub repository.
export default defineRailway(() => {
  const api = service("ai-business-ecosystem-api", {
    source: github("ldc902/ai-business-ecosystem", { branch: "main" }),
    healthcheck: "/health",
    healthcheckTimeout: 60,
    env: { APP_ENV: "production", DEMO_MODE: "true" },
  });
  return project("ai-business-ecosystem", { resources: [api] });
});
