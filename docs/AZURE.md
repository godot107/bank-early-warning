# Azure deployment (optional, phase 8)

The research runs locally at $0. If it's deployed, Azure hosts a **historical** research report. There is
no live scoring (see SCOPE.md).

```
Container Apps job (manual or quarterly trigger)
   └─ fetch.py + panel.py + train.py
        ├─ Blob/ADLS: raw/ (API pulls), processed/ (panel, scores)   ← lifecycle rule to Cool
        └─ Azure SQL (free offer): research.* tables (aggregates, failed-bank event paths, metrics)
                └─ Power BI report: failure waves, event-time ratio paths, model vs 2008 vs 2023
```

- The data is small (about 700k bank-quarters × 40 columns, under 200 MB). No Spark or Databricks is
  needed, and saying so is part of the design argument.
- Follow the sibling project's patterns: resource group per environment, tags from
  `shared/TAGGING.md`, budgets, Entra-only auth, and person-specific values from the shell.
- Cost: the job runs for minutes, SQL is on the free offer, and storage costs cents. The trial ends early
  December 2026. Keep the spending limit on, don't upgrade to pay-as-you-go without the owner's OK, and
  tear down with the down script.
- Option: reuse the existing dev resource group and SQL server from the sibling project. It saves setup
  but couples the teardowns.
