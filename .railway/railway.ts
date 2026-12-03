import { defineRailway, github, project, service, volume } from "railway/iac";

// One service owns the API and its embedded queue worker. SQLite must remain
// single-instance; the volume is attached to this service and is not shared.
export default defineRailway(() => {
  const state = volume("ai-business-ecosystem-state", {
    region: "asia-southeast1-eqsg3a",
    sizeMB: 500,
  });

  const api = service("ai-business-ecosystem-api", {
    source: github("ldc902/ai-business-ecosystem", { branch: "main" }),
    replicas: { "asia-southeast1-eqsg3a": 1 },
    volumeMounts: {
      "/app/data": state,
    },
    healthcheck: "/ready",
    healthcheckTimeout: 60,
    env: {
      APP_ENV: "production",
      DEMO_MODE: "true",
      DATABASE_PATH: "/app/data/ai_company.sqlite3",
      RAILWAY_RUN_UID: "0",
      LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED: "false",
      LIVE_DATA_SHARING_REVIEW_CONFIRMED: "false",
      EMBEDDED_WORKER_ENABLED: "true",
    },
  });

  return project("ai-business-ecosystem", {
    resources: [api, state],
  });
});
