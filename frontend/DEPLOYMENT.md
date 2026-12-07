# FundScope deployment

FundScope is built as a Vite static site and is deployed to GitHub Pages.

- Project URL: https://dineshgupta-cloud.github.io/FundScope/
- Build base path: `/FundScope/`
- Public holdings, registry, manifest and reverse-index JSON files are served from `frontend/public/data/`.
- The Pages workflow deploys after frontend changes and after a successful monthly data refresh.
- The deployment workflow can enable the repository Pages site when it has not yet been configured.

The production data refresh is separate from the static-site deployment. A data refresh publishes only datasets that pass the ingestion and publication validators, then the Pages workflow rebuilds the static frontend from the updated `main` branch.
