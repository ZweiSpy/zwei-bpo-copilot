# 📐 SDD.md — System Design Document (Zwei BPO Copilot v2.0)

> **Guia técnico enxuto para Agentes de IA.** Leia antes de editar qualquer arquivo.

---

## 1. Arquitetura Dual: Vercel + Supabase (Produção) & Desktop Local (Dev/Testes)

```mermaid
flowchart LR
    UI["web/ (React + Vite + Tailwind + PWA '>Z<')"]
    API["api/index.py -> engine/app/main.py (FastAPI)"]
    AUTH["AuthAdapter\nSupabase JWT + Allowlist workspace_members"]
    DB["DatabaseAdapter\nSupabase Postgres (NullPool) ⇄ SQLite"]
    ST["StorageAdapter\nSupabase Storage ⇄ Pasta Local"]
    ERP["Hub ERP (AES/Fernet)\nOlist OAuth 2.0 + VHSYS API v2"]

    UI --> API --> AUTH & DB & ST & ERP
```

- **Mesmo repositório na Vercel (`vercel.json`):** `web/dist` é servido na CDN estática e `/api/*` é roteado para `api/index.py` (Vercel Python Serverless Function).
- **Modo controlado por `APP_MODE`:**
  - `APP_MODE=saas` (Vercel / Escritório): exige Bearer JWT do Supabase Auth + presença ativa na tabela `workspace_members`, usa PostgreSQL (`psycopg` + `NullPool`) e bucket privado `bpo-documents` no Supabase Storage.
  - `APP_MODE=desktop` (Dev / Pytest): usa SQLite local e pasta `./data/storage` sem depender de rede.

---

## 2. Segurança & Guardrails Inegociáveis

1. **Senhas de Usuários:** Gerenciadas **exclusivamente** no `auth.users` do Supabase Auth (hash `bcrypt`). Proibido criar coluna de senha em tabelas da aplicação.
2. **Allowlist Fechada (`workspace_members`):** Mesmo um JWT válido do Supabase é bloqueado com `403 Forbidden` se o e-mail/UID não estiver ativo em `workspace_members`. O 1º login só faz bootstrap automático se bater com `BOOTSTRAP_ADMIN_EMAIL` (quando configurado).
3. **Tokens de ERPs Criptografados:** Todo `access_token`, `refresh_token` e `secret` em `client_erp_connections` é criptografado com **AES/Fernet** (`engine/app/core/crypto.py` via `ENCRYPTION_MASTER_KEY`).
4. **Envio Seguro ao ERP (`erp_sync_logs`):**
   - Nenhuma escrita no Olist/VHSYS ocorre sem `approved=True` e confirmação explícita do usuário após o modal de prévia (`dry_run=True` → `dry_run=False`);
   - Todo item sincronizado grava log em `erp_sync_logs` e `synced_to_erp=True`, bloqueando reenvio duplicado.
5. **Trava de Competência (`closed_months`):** Quando `is_locked=True`, ingestão, edição de categoria, conciliação e push ao ERP retornam `HTTP 409 Conflict`. Reabertura exige perfil `owner`.
6. **Idempotência de Ingestão:** `sha256_hash` único por `(client_id, sha256_hash)` em `documents` e `fingerprint_hash` único em `bank_transactions` e `erp_entries`.

---

## 3. Mapa de Diretórios

- `api/index.py` & `api/requirements.txt` — Entrypoint e dependências enxutas da Vercel Serverless Function.
- `vercel.json` — Build do `web/` e rewrites `/api/*` + SPA fallback.
- `supabase/migrations/001_bpo_copilot_cloud.sql` — Schema PostgreSQL completo + políticas RLS + bucket privado.
- `engine/app/core/` — `config.py`, `auth.py`, `crypto.py`, `database.py`, `storage.py`.
- `engine/app/services/erp/` — `base.py`, `olist_connector.py`, `vhsys_connector.py`, `sync_orchestrator.py`.
- `engine/app/services/reconciliation/matcher.py` — Semáforo 1:1, agrupamento N:1 e detecção de taxa de maquininha.
- `engine/app/services/governance_service.py` — Trava de mês e trilha `audit_logs`.
- `web/src/features/` — `auth`, `clients`, `inbox`, `transactions`, `reconciliation`, `erp`, `dashboard`, `vault`, `team`.
- `desktop/` — Launcher `PyWebView` opcional para uso local offline.
