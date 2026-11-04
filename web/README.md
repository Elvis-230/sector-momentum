# GCP dashboard hosting

This directory serves a static snapshot of the validated research results. It has
no database or brokerage connection. The container runs as a non-root user and
serves only the dashboard page; requests for source files return 404.

Local preview:

```sh
python server.py
```

Open http://localhost:8080. `PORT` can override the default port.

Cloud Run deployment:

```sh
bash deploy.sh
```

The deployment script enables the required APIs, creates a dedicated build account
and a runtime account, grants the build account `roles/run.builder`, deploys the
container, and grants anonymous read access to the dashboard via `roles/run.invoker`.
It uses the Sector Momentum project in `us-east4`, with zero minimum instances
and a maximum of one instance. Builds, stored images, and usage may incur charges.
The runtime account receives no project roles from this script.

Deployments require project administration permissions. Review and authorize the
permission changes before running the script. Updating market data still requires
running the pipeline and replacing the saved HTML snapshot.
