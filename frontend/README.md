# ContextIQ AI: Frontend

Next.js (App Router) + TypeScript + Tailwind CSS. See the [root README](../README.md) for the full project.

```bash
cp .env.example .env.local
npm install
npm run dev      # http://localhost:3000
npm run lint
npm run build
```

| Folder | Purpose |
|---|---|
| `src/app/(auth)` | Public auth pages: login, register |
| `src/app/(app)` | Signed-in pages: dashboard, workspaces, documents, chat |
| `src/components` | UI building blocks, grouped by feature (`ui/` holds shadcn/ui primitives) |
| `src/services` | Typed API client functions; the only place that calls the backend |
| `src/hooks` | Reusable React hooks |
| `src/types` | Shared TypeScript types mirroring API schemas |
| `src/lib` | Small utilities |
