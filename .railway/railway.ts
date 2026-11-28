import { defineRailway, github, project, service } from "railway/iac";

// This definition owns one API service sourced from the dedicated private repo.
// Railway must be authorized to access the GitHub repository in the target workspace.
export default defineRailway(() => {
  const api = service("ai-business-ecosystem-api", {
    source: github("ldc902/ai-business-ecosystem", { branch: "main" }),
    healthcheck: "/health",
    healthcheckTimeout: 60,
    env: {
      APP_ENV: "production",
      DEMO_MODE: "true",
      LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED: "false",
      LIVE_DATA_SHARING_REVIEW_CONFIRMED: "false",
      EMBEDDED_WORKER_ENABLED: "false",
    },
  });

  return project("ai-business-ecosystem", {
    resources: [api],
  });
});
